# aerotizen-rapide

Patche un paquet `.wgt` d'[AeroTizen](https://github.com/helalaou/AeroTizen) (v3.9.0) pour le rendre plus vif sur une télé Samsung sous Tizen 9 (testé sur Q72D 2024 à 1 832 Mo de RAM) : `3,50 Mo → 269 Ko`. [English version](README.en.md)

## Ce que change `tools/fabriquer.py`

- **Lancement d'applis sans attente flash :** met en cache RAM (60 s, préchauffé au démarrage) le test *Native Home* dans `prepareAppLaunch()` au lieu de lire `home-mode.json` en flash à chaque clic, et coupe l'appel HTTP `/home` inutile au retour sur l'accueil.
- **Correctifs perf amont intégrés (`#481`, `#550`, `#554`) :** cache `getAppMetaData` (`1 111 ms → 3 ms`), abonnement filtré du slider Réglages (`68 ms → 6 ms`), et applique `transform: translate3d(...)` directement sur `.rows` au lieu de mettre à jour la variable CSS `--home-offset` héritée par chaque tuile.
- **Zéro journalisation flash :** remplace `js/launcher-diagnostics.js` (16,6 Ko d'IndexedDB + POST XHR à chaque appui sur Home) par [scripts/aerotizen-diag-stub.js](scripts/aerotizen-diag-stub.js) (350 o).
- **CSS nettoyé à la source (pas de feuille empilée par-dessus) :** retire ombres floues, `transition`, `will-change` et `filter: blur()` directement dans `css/theme-classic.css` et `js/launcher-ui.css`, ajoute `contain: layout style` sur les tuiles, et charge les 7 autres thèmes à la demande.
- **Poids réduit de 92 % :** ne garde que `en` + `fr` (`-204 Ko` dans `launcher-ui.js`), les deux fontes latines de Google Sans (`-606 Ko`), retire les photos météo mortes (`-2,4 Mo`) et les commentaires dans `service/*.js`, et passe le sondage HDMI matériel de 5 s à 60 s.

Si une version plus récente d'AeroTizen a changé une ancre, le script s'arrête au lieu de deviner.

## Utilisation

**Télécharger :** [dernière version](https://github.com/glime32/aerotizen-rapide/releases/latest), prêt à servir.

```sh
python3 tools/fabriquer.py aerotizen-launcher-3.9.0.wgt -o construit/aerotizen-opti.wgt
python3 tools/essais.py construit/aerotizen-opti.wgt
aerotizen --tv 192.168.1.X install construit/aerotizen-opti.wgt
```

L'ensemble des scripts pour toute la télé et les réglages système (HbbTV, DNS Samsung) est regroupé dans [tele-samsung-opti](https://github.com/glime32/tele-samsung-opti). MIT pour ces scripts ; AeroTizen n'est pas redistribué ici.
