# Run autonome : pilotage-projets, Palier 1 « socle mémoire MCP » (`v0.7.0` puis `v0.8.0`)

Fichier d'état de l'orchestrateur, à relire en premier après chaque `/clear`. Lu par `/agent-cost-kit:avancement-run`. Run précédent (epics 8 et 9) : historique Git de ce fichier. Ce dépôt est **public** : ce fichier ne porte ni chemin absolu, ni prénom, ni coût, ni détail du dépôt de données ou du dépôt mémoire (`tests/test_publication.py` en garde une partie).

- **Spec** : `specs/p1-memoire-mcp-socle.md` (source de vérité du palier ; P2 et P3 hors run). Sa section « Précisions après relecture » prime et se découpe par story : la recopier dans le prompt de dev-story. Relecture V0 : `reprise/relecture-spec-p1.md` ; décisions D-P1-1 à D-P1-7 validées.
- **Suivi** : `sprint-status.yaml`, à côté de ce fichier. Second avis : `reprise/second-avis-<id>.md`. Décisions à confirmer : `decisions-a-confirmer.md`. Revue : `REVIEW.md` à la racine.
- **Worktrees** : `../_worktrees/pilotage-<id>`, branches `story/<id>` (`<id>` : `p1-0` … `p1-8`).

## Périmètre

| Périmètre | Epics | Note |
|---|---|---|
| Dans le run | Palier 1 (P1.0 à P1.8) | socle `memoire-agents` : noyau, stockage, index FTS5, sync Git, CLI, serveur MCP `stdio`, 2 skills, docs |
| Hors run | Palier 2, Palier 3, Epic 6 | P1.9 recette réelle multi-agents (humaine) ; 6.x dépendent de l'utilisateur |

Au plus 2 stories en développement à la fois, chacune dans son worktree.

## Règles

- Types : `dev` (dev-story → second-avis → reviewer → intégration), `humaine` (jamais confiée à un agent). ★ = story pivot ou à risque, dev-story sur Opus.
- Chaîne par story : `agent-cost-kit:dev-story` (Sonnet ; Opus pour ★) → `agent-cost-kit:second-avis` → `agent-cost-kit:reviewer` (Opus, rebasé d'abord, avec la liste du second avis, `REVIEW.md` et l'état de la CI de la branche) → PR, CI verte, fusion. Appels bloquants, jamais en arrière-plan.
- Prompt de dev-story : la section de la spec qui concerne la story, recopiée (pas toute la spec), les contrats partagés ci-dessous, les fichiers interdits (ceux de l'autre story de la vague), les tests à créer nommés par la spec.
- **Palier à risque élevé** (injection mémoire, protocole MCP) : V0 relit la spec avant tout code (sous-agent Opus indépendant, lecture seule, contre le code et contre la spécification MCP `2025-03-26`). Les points de sécurité ou de protocole vont dans `decisions-a-confirmer.md` ; une story dont la fusion dépend d'un tel point se développe, mais sa fusion attend l'utilisateur (`attente humaine`) et le run avance sur le reste.
- Deux stories d'une même vague ne touchent jamais le même fichier (colonne « Fichiers » ci-dessous). `tests/test_imports.py` et `tests/conftest.py` ne sont touchés que par P1.0 ; `lancer.py` par P1.6 puis P1.7.
- Fichiers d'état du run (ce fichier, sprint status, décisions, relecture) : jamais dans une PR de story, seulement par une PR `chore/etat-run-*`. Fusion par `scripts/file_prs.py` du kit ; journaliser `fusion` seulement après `MERGED` vérifié. Avant de fusionner, vérifier que les contrôles existent.
- Suite complète : par la CI de branche (Windows) ; en local, ruff et tests ciblés. Attente : `gh run watch <id> --interval 60 --exit-status`. Toute CI rouge va au journal, même corrigée dans la foulée.
- **Avant chaque push** : `uv run --all-groups pytest -q tests/test_publication.py tests/test_imports.py` vert.
- Tests par `PILOTAGE_RACINE_LOCALE` et `PILOTAGE_DEPOT_MEMOIRE`, jamais dans les vrais dossiers. Dans chaque prompt d'agent : jamais de vrai `sync` (ni `pilotage`, ni `memoire`), jamais de `gh repo create`, de planificateur, de `claude` ni de `~/.claude` ; `git` seulement sur des dépôts nus créés sous `tmp_path`.
- SQLite : vérifier en tête de P1.4 que le `sqlite3` de la CI a FTS5 (`pragma compile_options`) ; sinon `blocked` et décision.
- Versions : `v0.7.0` en préalable (epics 8 et 9, fusionnés sans release) ; `v0.8.0` après la fusion de P1.8 et une CI verte de `main`. Manifeste `VERSION`, tag annoté, release avec notes, puis runtime publié dans le dépôt de configuration (`outils/publier_config.py`).
- `git worktree prune` avant chaque lancement ; worktrees supprimés en fin de run seulement (`scripts/menage_run.py` en simulation, puis `--appliquer`).
- Heure du journal prise par `date`. `uv run python` sous Windows.

## Autorisations de l'utilisateur

- 2026-12-08 : découpage, plafond de 2, `REVIEW.md`, release `v0.7.0` en préalable, `v0.8.0` en fin de palier.
- Héritées du 2026-11-14 : pousser `story/*` et `chore/etat-run-*`, ouvrir les PR, fusionner après CI verte et revue ; publication du runtime dans le dépôt de configuration.
- **Interdit** : `sync.ps1 restaurer` ou `installer-reglages` sur ce PC, toucher `~/.claude/settings.json`, la config MCP des agents installés, `portfolio.json` ou le topic `ai-portfolio` ; créer le dépôt privé `memoire-agents` (fait par l'utilisateur en P1.9).
- Une décision qui touche la sécurité, le protocole MCP ou un AD [ADOPTED] attend son accord (`attente humaine`).

## Sessions autorisées à modifier le périmètre

- (aucune)

## Contrats partagés en cours

- Noms des 5 outils MCP et des sous-commandes CLI : ceux de la spec (`memoire_context_pack`, `memoire_search`, `memoire_state_update`, `memoire_history_append`, `memoire_flag`) ; « `memory_search` » des critères = `memoire_search`.
- Accesseurs `chemins.memoire()`, `chemins.index_memoire()`, `chemins.depot_memoire()` et variable `PILOTAGE_DEPOT_MEMOIRE` : posés par P1.0, signatures de la spec.
- Couches `memoire` (`{noyau, chemins, memoire}` + `yaml`) et `mcp` (`{noyau, chemins, memoire, mcp}`, stdlib seule) : déclarées par P1.0 dans `tests/test_imports.py` et `AGENTS.md`.
- Validateurs `memoire_state`, `memoire_history`, `memoire_record`, `memoire_flag` et preuve `{type, ref}` : posés par P1.1, consommés par P1.3 et suivantes.
- `cadrer_memoire(blocs, nonce)`, `estimer_tokens`, `parser_frontmatter`, `empaqueter_contexte` : posés par P1.2, consommés par P1.4 et P1.6.
- `texte.est_secret_probable` (D-P1-1) : posé par P1.1, seul filtre de secrets de la mémoire.
- Verrou `chemins.verrou_memoire()` : posé par P1.0, pris par P1.3 et P1.5.
- Signature de `memoire/api.py` (5 opérations, erreurs typées) : posée par P1.6, consommée par P1.7 et les skills.

## Brief

- **Tâche du run** : livrer le Palier 1 de la spec, `v0.8.0`.
- **Intention courante** : V0, relecture faite et intégrée ; reste la PR `chore/etat-run-p1` et la release `v0.7.0`.
- **Plan des vagues restantes** : V0 à V6 ci-dessous.
- **Artefacts utiles** : `noyau/ids.py`, `noyau/cadrage.py` (`neutraliser`, `preambule`), `noyau/texte.py` (`est_suspect`), `noyau/schemas/` (modèle d'un validateur), `sync/depot.py` (discipline `isPrivate`), `chemins.py` (`ecrire_atomique`, `options_sans_fenetre`), `lancer.py`, `tests/test_imports.py`.
- **Pièges rencontrés** : (aucun pour l'instant)

## Préalable — V0

1. Relecture de la spec par un sous-agent Opus indépendant, en lecture seule : cohérence avec le code (`ids`, `cadrage`, `texte`, `chemins`, `test_imports`), conformité MCP `2025-03-26` (`initialize`, capacités, `tools/call` avec `isError`, notifications sans réponse), cas que les schémas ne savent pas exprimer, ambiguïtés de packing. Rendu dans `reprise/relecture-spec-p1.md` ; corrections de la spec par l'orchestrateur, points de sécurité ou de protocole dans `decisions-a-confirmer.md`.
2. PR `chore/etat-run-p1` : ce fichier, `REVIEW.md`, la spec P1 relue (`status: ready`), le sprint status (entrées P1), `decisions-a-confirmer.md`. `tests/test_publication.py` vert avant le push.
3. Release `v0.7.0` (epics 8 et 9) : `VERSION`, tag annoté, release avec notes, après CI verte de `main`.

## Sprint 10 — Palier 1, socle mémoire MCP, `v0.8.0`

| Vague | Stories en parallèle | Après | Fichiers ou écrans touchés |
|---|---|---|---|
| V1 | P1.1 ★ · P1.0 | P1.1 ← V0 ; P1.0 ← V0 | P1.1 `noyau/ids.py`, `noyau/schemas/memoire_{state,history,record,flag}.py`, `noyau/schemas/__init__.py`, `noyau/texte.py`, `tests/test_schemas_memoire.py`, `tests/test_ids.py`, `tests/test_texte*.py` ; P1.0 `chemins.py`, `memoire/__init__.py`, `mcp/__init__.py`, `tests/test_imports.py`, `tests/conftest.py`, `tests/test_chemins*.py`, `AGENTS.md` (couches) |
| V2 | P1.2 ★ · P1.3 | P1.2 ← P1.1 ; P1.3 ← P1.1 ; P1.3 ← P1.0 | P1.2 `noyau/cadrage.py`, `noyau/memoire.py`, `tests/test_noyau_memoire.py`, `tests/test_cadrage*.py` ; P1.3 `memoire/stockage.py`, `tests/test_memoire_stockage.py` |
| V3 | P1.4 · P1.5 ★ | P1.4 ← P1.2 ; P1.4 ← P1.3 ; P1.5 ← P1.3 | P1.4 `memoire/index.py`, `tests/test_memoire_index.py` ; P1.5 `memoire/sync_git.py`, `tests/test_memoire_sync.py` |
| V4 | P1.6 | P1.6 ← P1.4 ; P1.6 ← P1.5 | `memoire/api.py`, `memoire/cli.py`, `lancer.py` (`memoire`, docstring C1), `README.md` (sous-commande), `tests/test_memoire_cli.py` |
| V5 | P1.7 ★ | P1.7 ← P1.6 | `mcp/protocole.py`, `mcp/outils.py`, `mcp/cli.py`, `lancer.py` (`mcp`), `tests/test_mcp_stdio.py` |
| V6 | P1.8 | P1.8 ← P1.7 | `skills/resume-context/SKILL.md`, `skills/handoff/SKILL.md`, `docs/memoire-mcp.md`, `README.md`, `AGENTS.md` (commandes) |
| après run | P1.9 (humaine) | P1.9 ← P1.8 | création du dépôt privé `memoire-agents`, `depot_memoire` dans `config.json`, recette sur 2 agents ou plus |

Stories :
- **P1.0** squelette : accesseurs `chemins` (`memoire`, `index_memoire`, `depot_memoire`, `journal_mcp`, `verrou_memoire`, `nom_pc`), garde de `conftest.py` ; paquets vides `memoire`, `mcp` ; graphe des imports (positifs et négatifs : `mcp` sans `yaml`/`socket`/`http`/`urllib`, `memoire` sans `hooks`/`sync`/`serveur`).
- **P1.1 ★** `texte.est_secret_probable`, identifiants (`valider_cle_projet`, `normaliser_cle_projet`, `valider_slug`) et 4 schémas fermés avec la preuve `{type, ref}` ; refus secrets, wikilinks, noms réservés Windows.
- **P1.2 ★** `cadrer_memoire` (nonce 128 bits, neutralisation délimiteurs, homoglyphes, balises XML) et `noyau/memoire.py` (tokens, frontmatter, packing borné State > Records > History, flags en compte seul).
- **P1.3** stockage : `state` atomique, `history` en ajout seul sous verrou local, `flags` en création exclusive, refus *fail-closed* avant écriture, re-filtrage à la lecture, garde de chemin.
- **P1.4** index SQLite FTS5 `WAL`, réindexation incrémentale, diacritiques, reconstruction après corruption, accès concurrent.
- **P1.5 ★** sync Git séquentielle : clone initial, `.gitattributes` (`merge=union`), `isPrivate` double *fail-closed*, `pull --rebase --autostash`, `rebase --abort` sur conflit, `add` limité, 3 essais sur `non-fast-forward` (dépôts nus sous `tmp_path`, `gh` doublé).
- **P1.6** `api.py` (5 opérations) et CLI `lancer.py memoire init|context|search|state|history|flag|sync`.
- **P1.7 ★** serveur MCP `stdio` stdlib : handshake, `tools/list`, `tools/call`, erreurs JSON-RPC, borne 256 Kio, journal d'erreurs, sous-processus réel dans les tests.
- **P1.8** 2 skills portables (≤ 60 lignes, MCP puis repli CLI), `docs/memoire-mcp.md` (config des 5 agents, `records.base` Obsidian), README.

`v0.8.0` est tagué après la fusion de P1.8 (V6).

## Journal

Une ligne par étape : `- AAAA-MM-JJ HH:MM · story · étape · résultat · commit`. Étapes : `dev` (« lancé », puis « fini »), `second-avis`, `review`, `PR`, `fusion` (MERGED vérifié), `CI` (« rouge » si échec), `blocked`, `attente humaine`, `décision`, `report`, `clôture`, `ménage`.

- 2026-12-08 07:39 · run · décision · cadrage du Palier 1 (9 stories, 6 vagues, plafond 2, REVIEW.md, v0.7.0 en préalable) · —
- 2026-12-08 07:58 · run · décision · relecture de la spec intégrée (R1 à R25 en précisions, D-P1-1 à D-P1-7 validées) ; P1.8 en V6, P1.5 ← P1.3 · —
