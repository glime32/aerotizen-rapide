#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
USERSCRIPT_URL = "https://cdn.jsdelivr.net/npm/@foxreis/tizentube/dist/userScript.js"
def check_js(code: str, label: str) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(code)
        tmp = f.name
    try:
        subprocess.run(["node", "--check", tmp], check=True)
    finally:
        os.unlink(tmp)
    print(f"  node --check OK : {label}")


def strip_js_comments(code: str) -> str:
    """Retire commentaires JS et lignes vides sans casser chaînes ni regex."""
    out: list[str] = []
    i = 0
    n = len(code)
    prev_sig = ""
    prev_word = ""
    regex_prev = set("=(:,[!&|?{};+~^-*%<>")
    regex_words = {
        "return", "case", "typeof", "void", "delete", "throw",
        "in", "instanceof", "of", "new", "yield", "await", "else", "do",
    }
    while i < n:
        ch = code[i]
        # Chaînes / template literals
        if ch in ('"', "'", "`"):
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = code[i]
                out.append(c)
                if c == "\\" and i + 1 < n:
                    out.append(code[i + 1])
                    i += 2
                    continue
                i += 1
                if c == quote:
                    break
            prev_sig = quote
            prev_word = ""
            continue
        # Commentaire ligne //
        if ch == "/" and i + 1 < n and code[i + 1] == "/":
            i += 2
            while i < n and code[i] != "\n":
                i += 1
            continue
        # Commentaire bloc /* ... */
        if ch == "/" and i + 1 < n and code[i + 1] == "*":
            i += 2
            while i + 1 < n and not (code[i] == "*" and code[i + 1] == "/"):
                i += 1
            i += 2
            out.append(" ")
            continue
        # Littéral regex /.../
        if ch == "/" and (not prev_sig or prev_sig in regex_prev or prev_word in regex_words):
            out.append(ch)
            i += 1
            in_class = False
            while i < n:
                c = code[i]
                out.append(c)
                if c == "\\" and i + 1 < n:
                    out.append(code[i + 1])
                    i += 2
                    continue
                if c == "[":
                    in_class = True
                elif c == "]":
                    in_class = False
                elif c == "/" and not in_class:
                    i += 1
                    break
                elif c == "\n":
                    i += 1
                    break
                i += 1
            prev_sig = "/"
            prev_word = ""
            continue
        # Identifiant / mot-clé
        if ch.isalpha() or ch in ("_", "$"):
            j = i + 1
            while j < n and (code[j].isalnum() or code[j] in ("_", "$")):
                j += 1
            word = code[i:j]
            out.append(word)
            prev_word = word
            prev_sig = word[-1]
            i = j
            continue
        out.append(ch)
        if not ch.isspace():
            prev_sig = ch
            prev_word = ""
        i += 1
    lines = [ln.strip() for ln in "".join(out).split("\n")]
    return "\n".join(ln for ln in lines if ln) + "\n"


def strip_css_comments(css: str) -> str:
    css = re.sub(r"/\*[\s\S]*?\*/", "", css)
    lines = [ln.strip() for ln in css.split("\n")]
    return "\n".join(ln for ln in lines if ln) + "\n"


def require_replace(text: str, old: str, new: str, label: str) -> str:
    if old not in text:
        raise RuntimeError(f"Ancre introuvable ({label}) : {old[:80]!r}")
    return text.replace(old, new, 1)


def extract_balanced_object(s: str, open_brace_idx: int) -> tuple[str, int]:
    if s[open_brace_idx] != "{":
        raise RuntimeError("Index d'ouverture invalide pour objet JS")
    depth = 0
    in_str: str | None = None
    esc = False
    for idx in range(open_brace_idx, len(s)):
        ch = s[idx]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
        else:
            if ch in ('"', "'", "`"):
                in_str = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return s[open_brace_idx : idx + 1], idx + 1
    raise RuntimeError("Accolades déséquilibrées dans le script JS")


def strip_aerotizen_locales(js: str) -> str:
    anchor = "o={ar:{name:"
    i0 = js.find(anchor)
    if i0 == -1:
        raise RuntimeError("Table de langues AeroTizen introuvable")
    obj, end = extract_balanced_object(js, i0 + 2)

    entries: dict[str, str] = {}
    depth = 0
    in_str: str | None = None
    esc = False
    start = 1
    for idx in range(1, len(obj) - 1):
        ch = obj[idx]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
        else:
            if ch in ('"', "'", "`"):
                in_str = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            elif ch == "," and depth == 0:
                piece = obj[start:idx]
                key = piece.split(":", 1)[0].strip().strip("\"'")
                entries[key] = piece
                start = idx + 1
    last_piece = obj[start : len(obj) - 1]
    entries[last_piece.split(":", 1)[0].strip().strip("\"'")] = last_piece

    if "fr" not in entries or "en" not in entries:
        raise RuntimeError("Langues fr/en introuvables dans AeroTizen")

    lean = "o={" + entries["en"] + "," + entries["fr"] + "}"
    print(f"  AeroTizen langues : {len(entries)} -> 2 (en, fr) (-{len(obj) - len(lean) + 2:,} o)")
    return js[:i0] + lean + js[end:]


def patch_aerotizen(src: Path, dst: Path) -> None:
    print(f"[AeroTizen] {src.name} -> {dst.name}")
    diag_stub = (SCRIPTS_DIR / "aerotizen-diag-stub.js").read_text(encoding="utf-8")
    check_js(diag_stub, "AeroTizen/js/launcher-diagnostics.js")

    keep_fonts = {
        "fonts/googlesans/googlesans-latin-5.woff2",
        "fonts/googlesans/googlesans-latin-ext-4.woff2",
        "fonts/googlesans/OFL.txt",
    }

    old_links = """    <link rel="stylesheet" href="css/theme-classic.css" />
    <link rel="stylesheet" href="css/theme-glass.css" />
    <link rel="stylesheet" href="css/fonts.css" />
    <link rel="stylesheet" href="css/theme-pop.css" />
    <link rel="stylesheet" href="css/theme-frost.css" />
    <link rel="stylesheet" href="css/theme-gloss.css" />
    <link rel="stylesheet" href="css/theme-amethyst.css" />
    <link rel="stylesheet" href="css/theme-mint.css" />
    <link rel="stylesheet" href="css/theme-halo.css" />
    <link rel="stylesheet" href="css/motion.css" />
    <link rel="stylesheet" href="css/base.css" />
    <link rel="stylesheet" href="js/launcher-ui.css" />"""

    lazy_links = """    <link rel="stylesheet" href="css/theme-classic.css" />
    <link rel="stylesheet" href="css/fonts.css" />
    <link rel="stylesheet" href="css/motion.css" />
    <link rel="stylesheet" href="css/base.css" />
    <link rel="stylesheet" href="js/launcher-ui.css" />
    <script>
      (function () {
        var loaded = { classic: true };
        function ensureTheme(name) {
          if (!name || loaded[name]) return;
          loaded[name] = true;
          var link = document.createElement('link');
          link.rel = 'stylesheet';
          link.href = 'css/theme-' + name + '.css';
          document.head.appendChild(link);
        }
        document.addEventListener('DOMContentLoaded', function () {
          ensureTheme(document.body.getAttribute('data-theme'));
          new MutationObserver(function () {
            ensureTheme(document.body.getAttribute('data-theme'));
          }).observe(document.body, { attributes: true, attributeFilter: ['data-theme'] });
        });
      })();
    </script>"""

    with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            name = item.filename
            if name in ("signature1.xml", "author-signature.xml"):
                continue
            if name.startswith("assets/weather/") and name.endswith(".jpg"):
                continue
            if name.startswith("fonts/") and name not in keep_fonts:
                continue
            data = zin.read(name)

            if name == "index.html":
                html = require_replace(data.decode("utf-8"), old_links, lazy_links, "AeroTizen index.html")
                data = html.encode("utf-8")

            elif name == "css/fonts.css":
                blocks = [
                    "@font-face" + blk.strip()
                    for blk in data.decode("utf-8").split("@font-face")
                    if "googlesans-latin" in blk
                ]
                assert len(blocks) == 2, f"Attendu 2 blocs Google Sans latin, trouvé {len(blocks)}"
                data = strip_css_comments("\n".join(blocks)).encode("utf-8")

            elif name == "css/theme-classic.css":
                css = data.decode("utf-8")
                css = require_replace(
                    css,
                    "--home-card-focus-shadow: 0 0 0 4px var(--bg), 0 0 0 9px var(--focus), 0 18px 40px rgba(0, 0, 0, 0.6);",
                    "--home-card-focus-shadow: 0 0 0 3px var(--bg), 0 0 0 8px var(--focus);",
                    "AeroTizen focus-shadow",
                )
                css = require_replace(
                    css,
                    "--home-card-move-shadow: 0 0 0 4px var(--bg), 0 0 0 9px var(--focus), 0 28px 50px rgba(0, 0, 0, 0.7);",
                    "--home-card-move-shadow: 0 0 0 3px var(--bg), 0 0 0 8px #ffd34f;",
                    "AeroTizen move-shadow",
                )
                for tok in (
                    "--app-label-shadow",
                    "--settings-slider-thumb-shadow",
                    "--wallpaper-label-shadow",
                    "--clock-shadow",
                    "--clock-minimal-shadow",
                    "--clock-bold-shadow",
                    "--home-section-heading-shadow",
                    "--reorder-shadow",
                    "--settings-shadow",
                    "--toast-shadow",
                    "--continue-badge-shadow",
                    "--continue-artwork-mark-shadow",
                ):
                    css = re.sub(rf"({re.escape(tok)}\s*:\s*)[^;]+;", r"\1none;", css)
                data = strip_css_comments(css).encode("utf-8")

            elif name == "js/launcher-ui.css":
                css = data.decode("utf-8")
                # Backport PR #554 : ne plus hériter --home-offset sur toutes les cartes
                css = require_replace(
                    css,
                    "transform:translate3d(0, var(--home-offset), 0);",
                    "",
                    "AeroTizen PR #554 css",
                )
                css = re.sub(r"transition\s*:[^;}]+;?", "", css)
                css = re.sub(r"will-change\s*:[^;}]+;?", "", css)
                css = re.sub(r"filter\s*:\s*blur\([^)]+\)[^;}]*;?", "", css)
                css = css.replace("transform:translateZ(0) var(--home-card-focus-transform,scale(1.035))", "transform:none")
                css = css.replace("transform:translateY(-4px)scale(1.035)", "transform:none")
                css = require_replace(css, ".-ZNFrG_home{", ".-ZNFrG_home{contain:layout style;", "AeroTizen home tile")
                css = require_replace(css, ".-ZNFrG_choice{", ".-ZNFrG_choice{contain:layout style;", "AeroTizen choice tile")
                data = strip_css_comments(css).encode("utf-8")

            elif name == "js/launcher-diagnostics.js":
                data = diag_stub.encode("utf-8")

            elif name == "js/launcher-ui.js":
                js = data.decode("utf-8")
                js = strip_aerotizen_locales(js)
                # Backport commit #481 : cacher getAppMetaData et ignorer les paquets cachés (1111 ms -> 3 ms)
                old_cw = (
                    "Lf=({catalog:e,runtime:t,createRequest:n,now:r})=>{let i=new Map,a=0,o=!1,"
                    "s=()=>{let e=[...i];i.clear(),e.forEach(([e,t])=>{t();try{e.abort()}catch(e){}})};"
                    "return{discover(n){if(o)return[];let r=Object.create(null);n.forEach(e=>{"
                    "let n=e.packageId||e.id,i=r[n]||(r[n]={apps:[],supported:!1});i.apps.push(e);"
                    "try{var a,o;let n=(a=t.tizen)==null||(a=a.application)==null||(o=a.getAppMetaData)==null?void 0:o.call(a,e.id);"
                    "Array.isArray(n)&&(i.supported=i.supported||n.some(Ff))}catch(e){}});"
                )
                new_cw = (
                    "Lf=({catalog:e,runtime:t,createRequest:n,now:r})=>{let i=new Map,__cwC=new Map,a=0,o=!1,"
                    "s=()=>{let e=[...i];i.clear(),e.forEach(([e,t])=>{t();try{e.abort()}catch(e){}})};"
                    "return{discover(n){if(o)return[];let r=Object.create(null),__vis=new Set;"
                    "n.forEach(e=>{let p=e.packageId||e.id,g=r[p]||(r[p]={apps:[],supported:!1});g.apps.push(e);"
                    "if(e.show!==!1&&e.name&&!t.config.HIDDEN_APPS.test(e.id))__vis.add(p);});"
                    "__vis.forEach(p=>{let g=r[p];for(let e of g.apps){if(g.supported)break;"
                    "if(__cwC.has(e.id)){if(__cwC.get(e.id))g.supported=!0;continue}"
                    "try{var a,b;let m=(a=t.tizen)==null||(a=a.application)==null||(b=a.getAppMetaData)==null?void 0:b.call(a,e.id);"
                    "if(Array.isArray(m)){let ok=m.some(Ff);__cwC.set(e.id,ok);if(ok)g.supported=!0}}catch(e){}}});"
                )
                js = require_replace(js, old_cw, new_cw, "AeroTizen #481 getAppMetaData cache")
                # Backport PR #550 : ne notifier le slider Réglages que quand il gagne/perd le focus (68 ms -> 6 ms)
                js = require_replace(
                    js,
                    "return yc({isActive:()=>t&&i.getSnapshot()===n,subscribe:i.subscribe,onCancel:o.reset,",
                    "return yc({isActive:()=>t&&i.getSnapshot()===n,subscribe:l=>{let w=i.getSnapshot()===n;return i.subscribe(()=>{let c=i.getSnapshot()===n;c!==w&&(w=c,l())})},onCancel:o.reset,",
                    "AeroTizen PR #550 slider subscribe",
                )
                # Backport PR #554 : poser transform directement sur .rows au lieu de --home-offset hérité
                js = require_replace(
                    js,
                    'style:{"--home-offset":-c+`px`,"--apps-end-offset":o+`px`}',
                    'style:y===`offset`?{transform:`translate3d(0,`+-c+`px,0)`}:void 0',
                    "AeroTizen PR #554 rows transform",
                )
                js = require_replace(
                    js,
                    'controlKey:`back-to-top`,className:au.backToTop,',
                    'controlKey:`back-to-top`,className:au.backToTop,style:{"--apps-end-offset":o+`px`},',
                    "AeroTizen PR #554 back-to-top",
                )
                # Espacer le sondage HDMI matériel de 5 s à 60 s (rafraîchit toujours au retour)
                js = require_replace(js, "jm=8e3,Mm=5e3,Nm=4", "jm=8e3,Mm=6e4,Nm=4", "AeroTizen HDMI poll")
                # Mettre en cache RAM le mode Native Home (60 s) pour lancer les applis en 0 ms
                old_m = (
                    "m=t=>{let r=n==null?void 0:n.filesystem;if(!r){t(!1);return}"
                    "let i=u(()=>e.clearTimeout(o)),a=e=>i.finish(()=>t(e)),o=e.setTimeout(()=>a(!1),pf);"
                    "try{r.resolve(df,e=>{if(i.active())try{if(!(e.fileSize>0&&e.fileSize<=ff)){a(!1);return}"
                    "e.readAsText(e=>{if(!i.active())return;let t=!1;try{t=Of(JSON.parse(e))}catch(e){}a(t)},"
                    "()=>a(!1),`UTF-8`)}catch(e){a(!1)}},()=>a(!1),`r`)}catch(e){a(!1)}}"
                )
                new_m = (
                    "__atNC=null,__atNAt=0,m=t=>{if(__atNC!==null&&Date.now()-__atNAt<6e4){t(__atNC);return}"
                    "let r=n==null?void 0:n.filesystem;if(!r){t(!1);return}"
                    "let i=u(()=>e.clearTimeout(o)),a=e=>{__atNC=!!e;__atNAt=Date.now();i.finish(()=>t(e))},o=e.setTimeout(()=>a(!1),pf);"
                    "try{r.resolve(df,e=>{if(i.active())try{if(!(e.fileSize>0&&e.fileSize<=ff)){a(!1);return}"
                    "e.readAsText(e=>{if(!i.active())return;let t=!1;try{t=Of(JSON.parse(e))}catch(e){}a(t)},"
                    "()=>a(!1),`UTF-8`)}catch(e){a(!1)}},()=>a(!1),`r`)}catch(e){a(!1)}}"
                )
                js = require_replace(js, old_m, new_m, "AeroTizen prepareAppLaunch cache")
                js = require_replace(
                    js,
                    "!a&&n&&(t.homewatch.request?t.homewatch.request(of.home):f(of.home))",
                    "!a&&n&&__atNC!==!0&&(t.homewatch.request?t.homewatch.request(of.home):f(of.home))",
                    "AeroTizen skip native resume HTTP",
                )
                js = require_replace(
                    js,
                    "return{commands:{resume:p,suspendForExternal:_,prepareAppLaunch(",
                    "e.setTimeout(()=>m(()=>{}),0);return{commands:{resume:p,suspendForExternal:_,prepareAppLaunch(",
                    "AeroTizen prewarm native cache",
                )
                # Retirer le grand bandeau « Bonjour. / Bonsoir. » en mode Cinéma pour garder les applis et la TNT à l'écran
                js = require_replace(
                    js,
                    "children:[F(lc,{env:t}),a.map(o)]",
                    "children:a.map(o)",
                    "AeroTizen remove greeting banner",
                )
                check_js(js, "AeroTizen/js/launcher-ui.js")
                data = js.encode("utf-8")

            elif name.startswith("service/") and name.endswith(".js"):
                cleaned = strip_js_comments(data.decode("utf-8"))
                check_js(cleaned, f"AeroTizen/{name}")
                data = cleaned.encode("utf-8")

            elif name == "config.xml":
                ET.fromstring(data.decode("utf-8"))

            zout.writestr(item, data)

    print(f"  OK : {src.stat().st_size:,} -> {dst.stat().st_size:,} o")


def main() -> int:
    ap = argparse.ArgumentParser(description="Alléger et accélérer un paquet AeroTizen .wgt sur Tizen 9.")
    ap.add_argument("entree", type=Path, help="Paquet AeroTizen .wgt d'origine")
    ap.add_argument("-o", "--sortie", type=Path, default=ROOT / "construit/aerotizen-opti.wgt", help="Paquet .wgt de sortie")
    args = ap.parse_args()
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    patch_aerotizen(args.entree, args.sortie)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
