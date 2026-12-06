---
palier: "P0"
titre: Mise au propre post-Epic 9 et correctifs préalables
status: ready-for-dev
date: 2026-12-05
---

# Palier 0 : mise au propre post-Epic 9 et correctifs préalables

Base : `main` (`b5b5f80`, Stories 9.1 à 9.4 fusionnées `#12`, `#14`, `#15`, `#17`).
Origine : réorientation vers le socle mémoire multi-agents (usage séquentiel sur 2 PC Windows 11,
plusieurs agents de code en parallèle sur un même PC).

**Risque :** faible (hygiène dépôt, correctif isolé dans `scan/cli.py`, aucune modification de
protocole ni de hook).

## Constats sur `main` (`b5b5f80`)

1. **Bug `sessions_vivantes` dans `pilotage/scan/cli.py`** (`lignes 87–93`) :
   - `sessions.lire_etats(pc, claude=claude)` calcule correctement `objet["vivante"]` pour chaque
     session (via `~/.claude/sessions/` puis repli sur `processus.vivante(pid, pid_cree)`).
   - Mais `scan/cli.py` ignore `s["vivante"]` et écrit dans l'instantané
     `{s["session"] for s in etats.get(nom, [])} & set(claude.values())`.
   - Conséquence : toute session active hors `~/.claude/sessions/` (`claude -p`, et futurs agents
     non-Claude) est omise de `sessions_vivantes`.
2. **Dérive documentaire `AGENTS.md` / `CLAUDE.md`** :
   - `AGENTS.md` (non suivi) contient un remplacer-tout erroné (`hooks Codex`, `~/.Codex/`,
     `<Codex-config>/sync.ps1`) qui contredit le code réel et omet la couche `rapport` ajoutée en
     9.1–9.4.
   - `tests/test_regle_marqueur.py:245` impose que `CLAUDE.md` existe à la racine du dépôt.
3. **Bruit `ruff` et hygiène `.gitignore`** :
   - Les dossiers locaux non suivis `.agents/` et `.codex/` ne sont pas ignorés ; `uv run ruff
     check .` analyse les scripts tiers sous `.agents/skills/` (140 erreurs hors périmètre).
   - `uv run pytest` sans `--all-groups` retire `pyyaml` (groupe `outils`) du `.venv` local :
     l'usage exact (`uv run --all-groups pytest`) doit être clarifié dans `AGENTS.md`.
4. **PR, branches et fichiers locaux obsolètes** :
   - PR `#16` (`story/8-3`, 2 027 lignes couplées aux hooks Claude Code et à `sync/copie.py`) et
     PR `#18` (`chore/etat-run-v2`) sont rendues caduques par la réorientation.
   - Branches locales `story/9-2`, `story/9-3`, `story/9-4` déjà fusionnées ; fichiers locaux non
     suivis `_bmad-output/implementation-artifacts/reprise/revue-9.{3,4}.md` à retirer (`revue-9.4`
     contient un chemin personnel).
   - `_bmad-output/implementation-artifacts/sprint-status.yaml` n'est pas à jour (8.2 et 9.1–9.4
     toujours en `backlog`).

## À livrer

1. **Correctif `pilotage/scan/cli.py`** :
   - Remplacer le calcul de `sessions_vivantes` par :
     `projet["sessions_vivantes"] = sorted({s["session"] for s in etats.get(nom, []) if s.get("vivante")})`.
   - Supprimer la variable intermédiaire `vivantes = set(claude.values())` devenue inutile.
2. **Source d'instructions unique `AGENTS.md` + pointeur `CLAUDE.md`** :
   - Écrire `AGENTS.md` (suivi dans Git, ≤ 60 lignes) reflétant exactement l'état de `main`
     (`b5b5f80`) : couches dont `rapport`, graphe d'imports, contrats C1/C2/C5, commandes exactes
     (`uv run ruff check .`, `uv run --all-groups pytest -q --tb=short`, `uv sync --all-groups`),
     règle des tests (`PILOTAGE_RACINE_LOCALE`, `~/.claude/`, `test_sync_ps1.py`), charte locale.
   - Réduire `CLAUDE.md` à un pointeur court (≤ 10 lignes) renvoyant vers `AGENTS.md` (sans
     dupliquer les règles ni violer `tests/test_regle_marqueur.py`).
3. **Configuration `.gitignore` et `pyproject.toml`** :
   - Ajouter `/.agents/` et `/.codex/` dans `.gitignore` (dossiers d'outillage local multi-agents).
   - Ajouter `extend-exclude = [".agents", ".codex", "_bmad", "_bmad-output"]` sous `[tool.ruff]`
     dans `pyproject.toml` afin que `uv run ruff check .` reste vert en local comme en CI.
4. **Clôture propre de l'ancien cycle** :
   - Mettre à jour `_bmad-output/implementation-artifacts/sprint-status.yaml` : `8-2` `done`,
     `epic-9` et `9-1`..`9-4` `done`, `8-3` marquée `reoriented` (remplacée par P1).
   - Supprimer les fichiers locaux non suivis `reprise/revue-9.3.md` et `reprise/revue-9.4.md`.
   - Fermer sur GitHub les PR `#16` (`story/8-3`) et `#18` (`chore/etat-run-v2`) avec un motif court
     de réorientation ; supprimer les branches locales fusionnées `story/9-2`, `story/9-3`,
     `story/9-4` (et les branches distantes fusionnées si encore présentes).

## Critères d'acceptation

- **Given** une session locale vivante par son PID (`processus.vivante == True`) mais absente de
  `~/.claude/sessions/`, **When** `lancer.py scan` construit l'instantané, **Then** son identifiant
  figure dans `instantane["projets"][projet]["sessions_vivantes"]`.
- **Given** un poste contenant `.agents/` et `.codex/`, **When** `uv run ruff check .` tourne,
  **Then** la sortie est `All checks passed!` (code 0).
- **Given** le dépôt après nettoyage, **When** `uv run --all-groups pytest -q --tb=short` tourne,
  **Then** toute la suite (dont `tests/test_imports.py`, `tests/test_regle_marqueur.py`,
  `tests/test_publication.py`, `tests/test_scan_cli.py`) passe sans échec.
- `AGENTS.md` ne contient aucune référence erronée à `Codex` pour les hooks existants ; `CLAUDE.md`
  existe à la racine et renvoie vers `AGENTS.md`.
- Aucune donnée personnelle ni chemin utilisateur dans l'arbre suivi (`tests/test_publication.py`).

## Tests

- `tests/test_scan_cli.py` : ajouter un test dédiant une session active hors `vivantes_claude`
  (cas `-p` / agent tiers) et vérifiant sa présence dans `sessions_vivantes`, plus le cas non
  vivante (`vivante=False` ou `fin` posée) absente de `sessions_vivantes`.
- `tests/test_regle_marqueur.py`, `tests/test_imports.py`, `tests/test_publication.py` : verts sans
  modification.

## Fichiers touchés

`pilotage/scan/cli.py`, `AGENTS.md` (nouveau suivi), `CLAUDE.md`, `.gitignore`, `pyproject.toml`,
`_bmad-output/implementation-artifacts/sprint-status.yaml`, `tests/test_scan_cli.py`.

## Décisions

- **Pas de versionnement de `.agents/`** pour l'instant : les skills portables du projet seront
  publiées dans un dossier dédié `skills/` au Palier 1 (indépendant des packs locaux BMAD).
- **Conservation de `CLAUDE.md`** comme pointeur minimal : évite de casser Claude Code et le test
  existant `test_regle_marqueur.py`, tout en faisant d'`AGENTS.md` la source unique de vérité.
- **Clôture de `story/8-3` sans fusion** : ses 2 027 lignes renforçaient le couplage aux hooks
  Claude Code et à `sync/copie.py` ; seuls ses invariants de sécurité sont repris dans P1.
