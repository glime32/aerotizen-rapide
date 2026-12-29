# aerotizen-rapide

Patches an [AeroTizen](https://github.com/helalaou/AeroTizen) (v3.9.0) `.wgt` package to make it snappier on a Samsung Tizen 9 TV (tested on a 2024 Q72D with 1,832 MB RAM): `3.50 MB → 269 KB`. [Version française](README.md)

## What `tools/fabriquer.py` changes

- **Zero-wait app launches:** caches the Native Home check in RAM (60 s, prewarmed at startup) inside `prepareAppLaunch()` instead of doing an async flash read of `home-mode.json` before every click, and skips the unused `/home` HTTP call on resume in native mode.
- **Upstream perf backports (`#481`, `#550`, `#554`):** cached `getAppMetaData` (`1,111 ms → 3 ms`), filtered Settings slider subscription (`68 ms → 6 ms`), and sets `transform: translate3d(...)` directly on `.rows` instead of updating the inherited `--home-offset` CSS variable across every card.
- **Zero flash diagnostics:** replaces `js/launcher-diagnostics.js` (16.6 KB of IndexedDB + XHR POSTs on every Home press) with [scripts/aerotizen-diag-stub.js](scripts/aerotizen-diag-stub.js) (350 B).
- **Direct CSS cleanup (no override layer stacked on top):** strips blurred shadows, `transition`, `will-change`, and `filter: blur()` directly in `css/theme-classic.css` and `js/launcher-ui.css`, adds `contain: layout style` to tiles, and lazy-loads the 7 other themes.
- **92% smaller package:** keeps only `en` + `fr` (`-204 KB` in `launcher-ui.js`), keeps only Latin Google Sans font subsets (`-606 KB`), drops dead weather wallpapers (`-2.4 MB`) and `service/*.js` comments, and slows HDMI polling from 5 s to 60 s.

If a newer AeroTizen release changes an expected anchor, the script stops instead of guessing.

## Usage

**Download:** [latest release](https://github.com/glime32/aerotizen-rapide/releases/latest), ready to use.

```sh
python3 tools/fabriquer.py aerotizen-launcher-3.9.0.wgt -o construit/aerotizen-opti.wgt
python3 tools/essais.py construit/aerotizen-opti.wgt
aerotizen --tv 192.168.1.X install construit/aerotizen-opti.wgt
```

The full set of TV optimization scripts and system settings (HbbTV, Samsung-only DNS) lives in [tele-samsung-opti](https://github.com/glime32/tele-samsung-opti). MIT for these scripts; AeroTizen is not redistributed here.
