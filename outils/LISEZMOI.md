# Outils

Scripts hors runtime (`bench_hooks.py`, `publier_config.py`, `jeu_demo.py`), ajoutés par leurs stories.

- `bench_hooks.py` (story 2.2) : `uv run python outils/bench_hooks.py [--python CHEMIN] [--appels 50] [--messages 3] [--etats 20]`,
  p50 et p95 de chaque hook hors premier appel, sous une racine temporaire ; code 2 si un p95
  dépasse 100 ms. `--messages N` (story 5.3) : N messages en attente remis à chaque
  `SessionStart` ; `--operations-autres N` : N opérations d'un autre projet en attente (écartées) ;
  `--etats N` (story 8.1, défaut 20) : N états d'autres PC avec note de reprise dans
  `donnees/etat/bench/`, dont `SessionStart` relit au plus 20 et injecte la plus récente.
- `publier_config.py` (story 2.8) : `uv run python outils/publier_config.py <tag> --vers <claude-config>`,
  copie en miroir le runtime du tag vers `claude-config/claude/pilotage/` (voir `docs/installation.md`).

## Jeu de démo

`jeu_demo.py` (story 6.4) : `uv run python outils/jeu_demo.py <dossier> [--variante accueil|echecs]`
construit un état fictif et reproductible pour la recette de l'appli, sous `<dossier>` (absent ou
vide ; refusé sous `%LOCALAPPDATA%\pilotage-projets` ou `~/.claude`). À construire juste avant la
recette : les horodatages partent de l'heure de construction.

- `accueil` : 12 projets `projet-a` à `projet-l` (Attend 3, À relancer 3, Tourne 1, Rien à faire 5),
  PC `pc-a` (ce PC) et `pc-b`, trois messages (en attente de synchro, déposé, lu), aucun bandeau.
- `echecs` : `accueil` plus deux alertes, un dépôt « à classer », un chantier sans projet et des
  textes piégés (balisage, `javascript:`, chaînes de 200 et 300 caractères sans espace).
- `corrige.md`, à la racine du jeu : les réponses attendues du chronomètre.

La commande PowerShell de lancement est affichée à la fin (`PILOTAGE_RACINE_LOCALE`,
`PILOTAGE_DEMO=1`, `COMPUTERNAME=pc-a`, propriétaire et dépôt fictifs, port 47616). Sous
`PILOTAGE_DEMO=1` **et** une racine surchargée (`chemins.mode_demo()`), l'appli ne lance aucun
processus : pas de synchro d'ouverture, `Scan`, `Sync` et `Rapport` rendent « Désactivé en démo. » ;
les messages et réglages s'écrivent sous le jeu et restent « en attente de synchro ». Sans racine
surchargée, `PILOTAGE_DEMO` est ignorée. Les sessions « vivantes » du jeu portent l'heure de
création `1` (`scan.processus.VIVANTE_DEMO`), lue comme vivante en démo seulement.
