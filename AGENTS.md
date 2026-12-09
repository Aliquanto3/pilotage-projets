# pilotage-projets

Calcule et affiche l'action à mener sur chaque projet de `Documents\GitHub` (stable, à stabiliser,
en pause, à relancer, à classer), à partir des faits déposés par les hooks Claude Code et le scan
de chaque PC. Code sur `main` ; l'état partagé vit sur la branche `donnees` d'un dépôt privé
séparé, désigné par `depot_donnees` (`config.json`). Source unique des consignes d'agent ;
`CLAUDE.md` y renvoie.

## Couches
- `pilotage/noyau/` : pur, bibliothèque standard sans E/S ni `subprocess`.
- `pilotage/chemins.py` : seule source des chemins, et `ecrire_atomique` (`.tmp` puis `os.replace`).
- `pilotage/hooks/` : un point d'entrée par événement, stdlib seule.
- `pilotage/scan/`, `sync/`, `serveur/` : outils, avec `memoire`, seuls à pouvoir importer PyYAML.
- `pilotage/installation/` : fusion de `settings.json`.
- `pilotage/rapport/` : rapport de la semaine ; `semaine.py` et `page.py` (HTML) purs, `lecture.py`
  seul à lire des fichiers et à lancer `git` (lecture de `donnees/`), `cli.py` écrit la page sous
  `chemins.rapports()` (racine locale, jamais copiée par `sync`).
- `pilotage/memoire/` : mémoire (clone Git, index SQLite) ; stdlib (`sqlite3`, `subprocess`) et
  PyYAML.
- `pilotage/mcp/` : serveur MCP ; stdlib seule, sans PyYAML ni réseau (`socket`, `http`, `urllib`).
- `pilotage/web/` : HTML, JS, CSS statiques, charte locale (`charte.css`, `polices.css`), aucun CDN.
- `lancer.py` : sous-commandes, importe toutes les couches sauf hooks.

Graphe des imports (vérifié par `tests/test_imports.py`) : tout importe `noyau` ; tout sauf `noyau`
importe `chemins` ; `sync → scan`, `sync → rapport`, `serveur → sync`, `serveur → rapport`,
`rapport → scan` ; rien d'autre entre couches (`rapport` n'est importé que par `sync`, `serveur`
et `lancer.py`) ; `memoire → noyau, chemins` ; `mcp → memoire` (jamais `hooks`, `sync`, `serveur`,
`scan`, `rapport`) ; `lancer.py` importe `memoire` et `mcp`.

## Commandes
- Installation des dépendances : `uv sync --all-groups`
- Lint : `uv run ruff check .`
- Tests : `uv run --all-groups pytest -q --tb=short` (PyYAML est dans le groupe `outils`, absent de
  l'environnement si `uv sync` a été lancé sans lui ; `--all-groups` garantit sa présence)
- Sous Windows : `uv run python`, jamais `python` nu.
- Mémoire : `uv run python lancer.py memoire init|context|search|state|history|flag|sync …`
  (doc : `docs/memoire-mcp.md`).
- Serveur MCP stdio : `uv run --directory <dépôt> --group outils --no-dev python lancer.py mcp`.

## Règle des tests
`PILOTAGE_RACINE_LOCALE` redirige `attente/`, `donnees/`, `memoire/`, `memoire-index.sqlite`, `table-dossiers.json` et
l'installation.
La fixture autouse de `tests/conftest.py` la pose sous `tmp_path` : aucun test n'écrit dans
`~/.claude/` ni dans `%LOCALAPPDATA%`.

`tests/test_sync_ps1.py` est propre à l'installation de l'auteur (dépôt de configuration privé qui
contient `sync.ps1`) : sauté en CI. Porte locale de l'auteur : avant toute fusion qui touche
`pilotage/installation/`, le jouer avec `PILOTAGE_SYNC_PS1=<claude-config>/sync.ps1` et
`PILOTAGE_EXIGER_SYNC_PS1=1` (script introuvable : échec au lieu du saut).

Dépôt public : aucune donnée personnelle ni chemin utilisateur dans l'arbre suivi
(`tests/test_publication.py`).

## Contrats partagés
- **C1** `lancer.py` : `scan`, `sync`, `appli`, `installer-reglages`, `rapport`, `memoire`, `mcp` délèguent, par
  import tardif, à `main(argv) -> int` de `pilotage/{scan,sync,serveur,installation,rapport,memoire,mcp}/cli.py`.
  Une story ne modifie que son `cli.py`.
- **C2** `pilotage/noyau/schemas/` : un module par validateur, qui expose `valider(objet) -> None`
  et lève `ErreurValidation` ; une ligne par validateur dans `REGISTRE` (`__init__.py`).
  `schemas.valider(nom, objet)` lève `SchemaInconnu` pour un nom absent.
- **C5** clés de `table-dossiers.json` : `pilotage.noyau.ids.cle_dossier(relatif: str) -> str`
  (`/`, sans `/` final, `casefold()`), appliquée par le scan, exigée par le validateur, et par les
  hooks au relatif de leur `cwd` ; doublon de casse : alerte `dossier-doublon-casse`.

## Charte graphique
Aucune couleur en dur : on les prend dans les fichiers de `pilotage/web/` (`charte.css`,
`polices.css`).
