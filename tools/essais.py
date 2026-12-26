#!/usr/bin/env python3
from __future__ import annotations
import subprocess, sys, tempfile, xml.etree.ElementTree as ET, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
subprocess.run(["node", "--check", str(ROOT / "scripts/aerotizen-diag-stub.js")], check=True)
print("OK stub JS")

if len(sys.argv) > 1:
    p = Path(sys.argv[1])
    with zipfile.ZipFile(p, "r") as z:
        assert z.testzip() is None
        ET.fromstring(z.read("config.xml").decode("utf-8"))
        js = z.read("js/launcher-ui.js").decode("utf-8")
        assert "__atNC" in js and "Mm=6e4" in js and "translate3d(0,`+-c+`px,0)" in js
        assert "__cwC" in js and "c!==w&&(w=c,l())" in js
        assert "fonts/googlesans/googlesans-arabic-1.woff2" not in z.namelist()
        with tempfile.TemporaryDirectory() as td:
            for name in z.namelist():
                if name.endswith(".js"):
                    f = Path(td) / Path(name).name
                    f.write_bytes(z.read(name))
                    subprocess.run(["node", "--check", str(f)], check=True)
    print(f"OK .wgt AeroTizen ({p.stat().st_size:,} o)")
