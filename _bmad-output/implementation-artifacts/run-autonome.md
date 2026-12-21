# Run autonome : pilotage-projets, Palier 1 « socle mémoire MCP » (`v0.7.0` puis `v0.8.0`)

Fichier d'état de l'orchestrateur, à relire en premier après chaque `/clear`. Lu par `/agent-cost-kit:avancement-run`. Run précédent (epics 8 et 9) : historique Git de ce fichier. Ce dépôt est **public** : ce fichier ne porte ni chemin absolu, ni prénom, ni coût, ni détail du dépôt de données ou du dépôt mémoire (`tests/test_publication.py` en garde une partie).

- **Spec** : `specs/p1-memoire-mcp-socle.md` (source de vérité du palier ; P2 et P3 hors run). Sa section « Précisions après relecture » prime et se découpe par story : la recopier dans le prompt de dev-story. Relecture V0 : `reprise/relecture-spec-p1.md` ; décisions D-P1-1 à D-P1-7 validées.
- **Suivi** : `sprint-status.yaml`, à côté de ce fichier. Second avis : `reprise/second-avis-<id>.md`. Décisions à confirmer : `decisions-a-confirmer.md`. Revue : `REVIEW.md` à la racine.
- **Worktrees** : `../_worktrees/pilotage-<id>`, branches `story/<id>` (`<id>` : `p1-0` … `p1-8`).

## Périmètre

| Périmètre | Epics | Note |
|---|---|---|
| Dans le run | Palier 1 (P1.0 à P1.8) | socle `memoire-agents` : noyau, stockage, index FTS5, sync Git, CLI, serveur MCP `stdio`, 2 skills, docs |
| Dans le run (sprint 11) | Epic 6 (6.4 partie A) | jeu de démo et mode démo du serveur ; relecture de la spec P2 en lecture seule |
| Hors run | Palier 2, Palier 3, Epic 6 (sauf 6.4 A) | P1.9 recette réelle multi-agents (humaine) ; 6.x dépendent de l'utilisateur |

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
- 2026-12-20 : lancer en autonomie tout ce qui ne dépend pas de l'utilisateur (sprint 11).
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
- `cadrer_memoire(blocs, nonce)`, `estimer_tokens`, `parser_frontmatter`, `empaqueter_contexte` : posés par P1.2, consommés par P1.4 et P1.6. `empaqueter_contexte(..., aujourd_hui=)` reçoit des entrées déjà validées : records = frontmatter (`verified_at` en chaîne) + clé `corps`, déjà filtrés par l appelant au projet et à `_global` ; `max_tokens` hors [400, 4000] → `ValueError` ; `parser_frontmatter` lève `ErreurFrontmatter`. Appelants (P1.4, P1.6) : nonce frais `os.urandom(16).hex()` à chaque appel ; `omis` à résumer (compte par raison) avant de le renvoyer au client MCP.
- `texte.est_secret_probable` (D-P1-1) : posé par P1.1, seul filtre de secrets de la mémoire.
- Verrou `chemins.verrou_memoire()` : posé par P1.0, pris par P1.3 et P1.5.
- Stockage `memoire/stockage.py` (P1.3) : `verrou()` non réentrant, pris par `sync` (P1.5) ; `sync` ignore les `*.tmp` de `state/` et `flags/` (écrits par `ecrire_atomique` et `creer_flag` hors verrou) ; lectures rendues en `Lecture(valeurs, omis)` ; erreurs `ErreurStockage`, `ErreurVerrou`, `ErreurCollision`, `ErreurLien` (lien ou jonction refusé même interne au clone).
- Index (P1.4) : `index.chercher(requete, *, projet, toutes_cles, couche, inclure_flags, max_tokens)` → `{texte, tokens_estimes, resultats, omis: {raison: n}}`, `index.reindexer()` ; `records.lire_records(cle) -> Lecture` (appelé pour le projet puis `_global` par P1.6). P1.6 passe la même date du jour (`date.today()`) à `empaqueter_contexte` et à `chercher(aujourd_hui=…)`.
- API `memoire/api.py` (P1.6, fusionnée) : `context_pack(projet, *, max_tokens=1500)` → `{texte, tokens_estimes, inclus, omis: {raison: n}, flags_ouverts, tronque}` ; `search(requete, *, projet=None, toutes_cles=False, couche=None, max_tokens=1200)` → `{texte, tokens_estimes, resultats, omis}` ; `state_update(projet, *, tache, prochaine_action, agent="autre", branche, blocages, fichiers_touches, sources_explorees, refs)` → `{projet, ecrit}` ; `history_append(projet, *, type, titre, resume, evidence, agent="autre", raison, annule)` → `{projet, id}` ; `flag(projet, *, kind, detail, evidence, agent="autre", cible)` → `{projet, id}` ; preuve `{type, ref}` ; erreurs `ErreurMemoire` (`ArgumentInvalide`, `MutationRefusee`, `Indisponible`), `sqlite3.Error` déjà traduite en `Indisponible`. P1.7 traduit toute `ErreurMemoire` en `isError: true` (D-P1-3).

## Brief

- **Tâche du run** : livrer le Palier 1 de la spec, `v0.8.0`.
- **Intention courante** : run Palier 1 terminé, `v0.8.0` publiée. Reste hors run : P1.9 (humaine : dépôt privé `memoire-agents`, `depot_memoire`, recette multi-agents). Suivis : `serveur/reprise.py` (resolve non normalisés), suppression des branches distantes fusionnées (accord).
- **Intention courante** : sprint 11 (2026-12-20) : 6.4 partie A, puis relecture de la spec P2 ; le reste de l'epic 6, 2.1, 3.5 et P1.9 attend l'utilisateur. Avant : run Palier 1 terminé, `v0.8.0` publiée. Reste hors run : P1.9 (humaine : dépôt privé `memoire-agents`, `depot_memoire`, recette multi-agents). Suivis : `serveur/reprise.py` (resolve non normalisés), phrase d AGENTS.md sur `uv run` sans `--all-groups` (inexacte), suppression des branches distantes fusionnées (accord).
- **Plan des vagues restantes** : V0 à V6 ci-dessous.
- **Artefacts utiles** : `noyau/ids.py`, `noyau/cadrage.py` (`neutraliser`, `preambule`), `noyau/texte.py` (`est_suspect`), `noyau/schemas/` (modèle d'un validateur), `sync/depot.py` (discipline `isPrivate`), `chemins.py` (`ecrire_atomique`, `options_sans_fenetre`), `lancer.py`, `tests/test_imports.py`.
- **Pièges rencontrés** : le reviewer consigne sa revue dans la spec, sur la branche de story : la lui interdire dans le prompt (revue rendue dans le rapport, consignée par l orchestrateur dans `reprise/revue-<id>.md`). Pour P1.2 : `texte_libre` laisse passer les caractères Cf (U+202E, U+200B), `cadrer_memoire` doit les neutraliser. Suite complète en local pendant la vague (demandée à tort à P1.0) : > 30 min et un faux échec de concurrence ; ne plus la demander aux agents, la CI la joue. Test instable : `test_memoire_stockage.py::test_concurrence_ids_distincts_rien_perdu_ni_entrelace` (1 échec sur 3 en local). `file_prs.py` lancé juste après un push saute la PR (« aucun contrôle ») : attendre que le run de CI soit créé avant de le lancer.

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
| V5 | P1.7 ★ · P1.6b | P1.7 ← P1.6 ; P1.6b ← P1.6 | P1.6b `memoire/stockage.py`, `tests/test_memoire_stockage.py` ; P1.7 `mcp/protocole.py`, `mcp/outils.py`, `mcp/cli.py`, `lancer.py` (`mcp`), `tests/test_mcp_stdio.py` |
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
- **P1.8** 2 skills portables (≤ 60 lignes, MCP puis repli CLI), `docs/memoire-mcp.md` (config des 5 agents, `records.base` Obsidian), README. Documenter que `inclus` rend `records/<scope>/<slug>` alors que `cible` de `memoire_flag` attend `<scope>/<slug>` (revue P1.7).
- **P1.6b** (suivi, hors vague) stabilité du stockage sous Windows : `test_memoire_stockage.py::test_concurrence_ids_distincts_rien_perdu_ni_entrelace` instable (`ErreurLien` « chemin hors de sa racine », piste `Path.resolve()` et noms courts 8.3, à vérifier), et `OSError` à l ouverture du verrou à rendre en `ErreurVerrou` (code 1). Fichiers : `memoire/stockage.py`, `tests/test_memoire_stockage.py` (et `chemins.joindre_sous` si la cause y est). Se range en V5 à côté de P1.7 (fichiers disjoints).

`v0.8.0` est tagué après la fusion de P1.8 (V6).

## Sprint 11 — epic 6, partie automatisable (`v0.8.x`)

| Vague | Stories en parallèle | Après | Fichiers ou écrans touchés |
|---|---|---|---|
| V1 | 6.4 | 6.4 ← 4.11 | `outils/jeu_demo.py`, `outils/LISEZMOI.md`, `pilotage/chemins.py` (`mode_demo`), modules du serveur qui lancent la synchro d'ouverture, Scan et Sync, `tests/test_jeu_demo.py` ; aucun fichier de `pilotage/web/` |

- **6.4** partie A seulement (spec `specs/6-4-recette-appli.md`, base `v0.5.0` : réaligner sur le code `v0.8.1`, écarts rendus dans le rapport). Partie B humaine, après fusion.
- En parallèle, sans code : relecture de `specs/p2-migration-curation-pr.md` contre le code (sous-agent Opus, lecture seule), rendue dans `reprise/relecture-spec-p2.md` ; questions dans `decisions-a-confirmer.md`.
- Hors run, à l'utilisateur : 2.1 (gestes à confirmer), 3.5 (tâche planifiée sur chaque PC), 6.1 (300 cas à étiqueter, jeu déjà extrait), 6.2 (banc sur le portable cible), 6.3, 6.4 B, 6.5, P1.9.

## Sprint 12 — attentes durables (`v0.10.0`)

| Périmètre | Epics | Note |
|---|---|---|
| Dans le run | Epics 10 à 10 | 10.1 attentes durables lues dans le journal et le sprint status ; 10.2 clôture manuelle « C'est fait » |
| Hors run | Epics 6 à 6 | stories humaines ; à l'utilisateur aussi : recette du bouton « C'est fait » et accord de release |

Au plus 1 story en développement à la fois.

| Vague | Stories en parallèle | Après | Fichiers ou écrans touchés |
|---|---|---|---|
| V0 | 10.1 | — | `noyau/faits.py`, `noyau/etat.py`, `noyau/schemas/instantane.py`, `scan/faits_gh.py`, `web/accueil.js`, tiroir, tests associés |
| V1 | 10.2 | 10.2 ← 10.1 | `noyau/schemas/operation.py`, `noyau/schemas/cloture_attente.py`, `serveur/mutations.py`, `serveur/routes.py`, `sync/operations.py`, `scan/donnees.py`, `noyau/alertes.py`, tiroir, `operations.js`, docs |

- Fiches : `specs/10-1-attentes-durables.md`, `specs/10-2-cloture-manuelle.md` (décisions produit validées le 2026-12-21).
- Worktree unique réutilisé : `pilotage-projets-10-1` ; branche `story/10-1-attentes-durables`, puis `story/10-2-cloture-manuelle` depuis `origin/main` après la fusion de la 10.1.
- `v0.10.0` : PR de version à part après la 10.2 ; tag et release après accord de l'utilisateur.

## Journal

Une ligne par étape : `- AAAA-MM-JJ HH:MM · story · étape · résultat · commit`. Étapes : `dev` (« lancé », puis « fini »), `second-avis`, `review`, `PR`, `fusion` (MERGED vérifié), `CI` (« rouge » si échec), `blocked`, `attente humaine`, `décision`, `report`, `clôture`, `ménage`.

- 2026-12-08 07:39 · run · décision · cadrage du Palier 1 (9 stories, 6 vagues, plafond 2, REVIEW.md, v0.7.0 en préalable) · —
- 2026-12-08 07:58 · run · décision · relecture de la spec intégrée (R1 à R25 en précisions, D-P1-1 à D-P1-7 validées) ; P1.8 en V6, P1.5 ← P1.3 · —
- 2026-12-08 08:13 · run · PR · chore/etat-run-p1 (#20), CI verte · —
- 2026-12-08 08:13 · run · fusion · #20 MERGED · 8b07836
- 2026-12-08 08:24 · run · CI · main verte sur 8b07836 · 8b07836
- 2026-12-08 08:24 · run · décision · release v0.7.0 publiée (tag annoté), runtime publié dans le dépôt de configuration (PR fusionnée) ; V0 terminée · 8b07836
- 2026-12-08 08:34 · P1.1 · dev · lancé (Opus, worktree pilotage-p1-1) · 8b07836
- 2026-12-08 08:34 · P1.0 · dev · lancé (Sonnet, worktree pilotage-p1-0) · 8b07836
- 2026-12-08 08:42 · P1.1 · dev · fini (932 tests ciblés verts ; tests/test_schemas.py touché hors liste, registre figé) · 41c48a0
- 2026-12-08 08:42 · P1.1 · second-avis · lancé · 41c48a0
- 2026-12-08 08:44 · P1.1 · second-avis · 0 high, 1 medium, 6 low (reprise/second-avis-p1-1.md) · 41c48a0
- 2026-12-08 08:44 · P1.1 · review · lancée (Opus) · 41c48a0
- 2026-12-08 08:47 · P1.1 · review · passe 1 : aucun Important, test d'alignement ajouté ; revue déplacée hors PR (reprise/revue-p1-1.md) · fb5155c
- 2026-12-08 08:47 · P1.1 · PR · #21 ouverte, CI en attente · 5d749b5
- 2026-12-08 08:54 · P1.0 · dev · fini (155 tests ciblés verts ; suite locale : 1 échec de concurrence test_scan_cli sous charge, vert seul) · 27a23bc
- 2026-12-08 08:54 · P1.0 · second-avis · lancé · 27a23bc
- 2026-12-08 08:55 · P1.0 · second-avis · 0 high, 1 medium, 3 low (reprise/second-avis-p1-0.md) · 27a23bc
- 2026-12-08 08:55 · P1.0 · review · lancée (Opus) · 27a23bc
- 2026-12-08 08:57 · P1.0 · review · passe 1 : 1 Important corrigé (memoire contenant la racine locale) ; passe 2 lancée · 92ea265
- 2026-12-08 08:59 · P1.0 · review · passe 2 : aucun Important, prête après CI · 92ea265
- 2026-12-08 08:59 · P1.0 · PR · #22 ouverte, CI en attente · 92ea265
- 2026-12-08 09:11 · P1.1 · fusion · #21 MERGED · 2f4b3cf
- 2026-12-08 09:11 · P1.0 · fusion · #22 MERGED · e46b8a7
- 2026-12-08 09:11 · P1.2 · dev · lancé (Opus, worktree pilotage-p1-2) · e46b8a7
- 2026-12-08 09:11 · P1.3 · dev · lancé (Sonnet, worktree pilotage-p1-3) · e46b8a7
- 2026-12-08 09:15 · P1.3 · dev · fini (81 tests ciblés verts, 2 sautés : liens symboliques) · 3e19b6b
- 2026-12-08 09:15 · P1.3 · second-avis · lancé · 3e19b6b
- 2026-12-08 09:17 · P1.3 · second-avis · 0 high, 1 medium, 5 low (reprise/second-avis-p1-3.md) · 3e19b6b
- 2026-12-08 09:17 · P1.3 · review · lancée (Opus) · 3e19b6b
- 2026-12-08 09:19 · P1.2 · dev · fini (218 tests ciblés verts) · 7301660
- 2026-12-08 09:19 · P1.2 · second-avis · lancé · 7301660
- 2026-12-08 09:21 · P1.3 · review · passe 1 : 3 Important corrigés (jonction interne, annule, complexité O(n²)) ; passe 2 lancée · fe3d069
- 2026-12-08 09:21 · run · CI · main verte après V1 (suite complète) · e46b8a7
- 2026-12-08 09:22 · P1.2 · second-avis · 0 high, 0 medium, 2 low (reprise/second-avis-p1-2.md) · 7301660
- 2026-12-08 09:22 · P1.2 · review · lancée (Opus) · 7301660
- 2026-12-08 09:24 · P1.3 · review · passe 2 : aucun Important, 1 Nit corrigé · e052e92
- 2026-12-08 09:25 · P1.2 · review · passe 1 : 1 Important corrigé (OverflowError sur verified_at extrême), 3 Nit corrigés ; passe 2 lancée · 2779453
- 2026-12-08 09:27 · P1.2 · review · passe 2 : aucun Important, 1 Nit (docstring) · 3f003a5
- 2026-12-08 09:37 · P1.2 · fusion · #24 MERGED · 0d751e8
- 2026-12-08 09:38 · P1.3 · fusion · #23 MERGED · 134c395
- 2026-12-08 09:38 · P1.4 · décision · FTS5 présent dans le sqlite3 local (3.53.1, ENABLE_FTS5) ; CI vérifiée par le test de P1.4 · 134c395
- 2026-12-08 09:38 · P1.4 · dev · lancé (Sonnet, worktree pilotage-p1-4) · 134c395
- 2026-12-08 09:38 · P1.5 · dev · lancé (Opus, worktree pilotage-p1-5) · 134c395
- 2026-12-08 09:44 · P1.4 · dev · fini (85 tests ciblés verts, 1 sauté : lien symbolique) · 56fc096
- 2026-12-08 09:44 · P1.4 · second-avis · lancé · 56fc096
- 2026-12-08 09:46 · P1.4 · second-avis · 0 high, 1 medium, 4 low (reprise/second-avis-p1-4.md) · 56fc096
- 2026-12-08 09:46 · P1.4 · review · lancée (Opus) · 56fc096
- 2026-12-08 09:50 · P1.4 · review · passe 1 : 1 Important corrigé (correspondances au-delà de 50 sans trace), 2 Nit corrigés ; passe 2 lancée · 2d1b55d
- 2026-12-08 09:50 · P1.5 · dev · fini (56 tests ciblés verts ; commit avant pull, contrairement à l'ordre de la spec) · 48e7fd6
- 2026-12-08 09:50 · P1.5 · second-avis · lancé · 48e7fd6
- 2026-12-08 09:51 · P1.4 · review · passe 2 : 1 Important corrigé (base ancienne non reconstruite) ; passe 3 lancée · 9011e9a
- 2026-12-08 09:52 · P1.4 · review · passe 3 : aucun Important, prête · 9011e9a
- 2026-12-08 09:54 · P1.5 · second-avis · 0 high, 0 medium, 7 low (reprise/second-avis-p1-5.md) · 48e7fd6
- 2026-12-08 09:54 · P1.5 · review · lancée (Opus) · 48e7fd6
- 2026-12-08 10:03 · P1.4 · fusion · #25 MERGED · 8241587
- 2026-12-08 10:04 · P1.5 · review · passe 1 : 2 Important corrigés (verrou pendant le réseau, rebase en cours) ; passe 2 lancée · bd8e7d4
- 2026-12-08 10:10 · P1.5 · review · passe 2 : aucun Important, 1 Nit corrigé · bdff113
- 2026-12-08 19:22 · P1.5 · fusion · #26 MERGED · 170c045
- 2026-12-08 19:48 · P1.6 · dev · lancé (Sonnet, worktree pilotage-p1-6) · 5756940
- 2026-12-08 19:55 · P1.6 · dev · fini (299 tests ciblés verts ; test_lancer.py::test_cinq_sous_commandes à réaligner, hors liste autorisée) · 3379aa1
- 2026-12-08 19:55 · P1.6 · second-avis · lancé · 3379aa1
- 2026-12-08 19:59 · P1.6 · second-avis · 0 high, 1 medium, 3 low (reprise/second-avis-p1-6.md) · 3379aa1
- 2026-12-08 19:59 · P1.6 · review · lancée (Opus) · 3379aa1
- 2026-12-08 20:04 · P1.6 · review · passe 1 : 1 Important corrigé (erreur SQLite non typée), 3 Nit corrigés ; passe 2 lancée · 672deca
- 2026-12-08 20:08 · P1.6 · review · passe 2 : aucun Important, prête ; PR attend l'accord sur tests/test_lancer.py · 672deca
- 2026-12-08 20:08 · P1.6 · attente humaine · réalignement de test_lancer.py::test_cinq_sous_commandes (hors liste autorisée) · 672deca
- 2026-12-08 20:22 · P1.6 · décision · accord de l'utilisateur : test_lancer réaligné ; story de suivi P1.6b ajoutée · 56d6de0
- 2026-12-08 20:22 · P1.6 · PR · #28 ouverte, CI en attente · 56d6de0
- 2026-12-08 20:40 · P1.6 · CI · verte (PR #28) · 56d6de0
- 2026-12-08 20:40 · P1.6 · fusion · #28 MERGED · 31ee274
- 2026-12-08 20:41 · P1.7 · dev · lancé (Opus, worktree pilotage-p1-7) · 31ee274
- 2026-12-08 20:41 · P1.6b · dev · lancé (Sonnet, worktree pilotage-p1-6b) · 31ee274
- 2026-12-08 20:46 · P1.6b · dev · fini (cause : resolve() en forme étendue \?\ sur fichier tenu ; 20 passages verts ; chemins.joindre_sous touché) · 2964e95
- 2026-12-08 20:46 · P1.6b · second-avis · lancé · 2964e95
- 2026-12-08 20:49 · P1.6b · second-avis · 0 high, 2 medium, 4 low (reprise/second-avis-p1-6b.md) · 2964e95
- 2026-12-08 20:49 · P1.6b · review · lancée (Opus) · 2964e95
- 2026-12-08 20:49 · P1.7 · dev · fini (169 tests ciblés verts, 3 sous-processus réels ; params non objet → -32600) · 94c98af
- 2026-12-08 20:49 · P1.7 · second-avis · lancé · 94c98af
- 2026-12-08 20:52 · P1.7 · second-avis · 0 high, 2 medium, 3 low (reprise/second-avis-p1-7.md) · 94c98af
- 2026-12-08 20:52 · P1.7 · review · lancée (Opus) · 94c98af
- 2026-12-08 20:57 · P1.7 · review · passe 1 : 1 Important corrigé (format de cible du flag), 4 Nit corrigés ; passe 2 lancée · eb8b027
- 2026-12-08 20:57 · P1.6b · review · passe 1 : 2 Important corrigés (retrait du préfixe conditionnel, asymétrie de records) ; passe 2 lancée · 287d4bd
- 2026-12-08 20:57 · P1.6c · report · instabilité de test_memoire_index (database is locked sur PRAGMA WAL) et resolve() non normalisés dans index, sync_git, sync/depot : story de suivi après V5 · 287d4bd
- 2026-12-08 21:02 · P1.7 · review · passe 2 : aucun Important, 1 Nit corrigé ; prête · e049cbc
- 2026-12-08 21:02 · P1.7 · PR · #29 ouverte, CI en attente · e049cbc
- 2026-12-08 21:03 · P1.6b · review · passe 2 : aucun Important, prête · 287d4bd
- 2026-12-08 21:04 · P1.6b · PR · #30 ouverte, CI en attente · 287d4bd
- 2026-12-08 · P1.7 · CI · rouge (PR #29) : 1 échec, test_memoire_stockage::test_concurrence_ids_distincts_rien_perdu_ni_entrelace, l instabilité corrigée par P1.6b · e049cbc
- 2026-12-08 · P1.6b · CI · verte (PR #30) · 287d4bd
- 2026-12-09 · run · blocked · arrêt du PC dans la nuit après 21:04 ; reprise · 31ee274
- 2026-12-09 05:30 · P1.6b · fusion · #30 MERGED · 7181dc4
- 2026-12-09 05:31 · P1.7 · PR · rebasée sur main (179 tests ciblés verts), CI relancée · c722834
- 2026-12-09 05:31 · P1.6c · dev · lancé (Sonnet, worktree pilotage-p1-6c) · 7181dc4
- 2026-12-09 05:38 · P1.6c · dev · fini (20 passages concurrents verts, 309 tests ciblés ; chemins.resolu_normalise et meme_chemin ajoutés) · 18b730a
- 2026-12-09 05:38 · P1.6c · second-avis · lancé · 18b730a
- 2026-12-09 05:39 · P1.6c · second-avis · 0 high, 3 medium, 3 low (reprise/second-avis-p1-6c.md) · 18b730a
- 2026-12-09 05:39 · P1.6c · review · lancée (Opus) · 18b730a
- 2026-12-09 05:42 · P1.7 · CI · verte (PR #29) · c722834
- 2026-12-09 05:42 · P1.7 · fusion · #29 MERGED · f139485
- 2026-12-09 05:43 · P1.8 · dev · lancé (Sonnet, worktree pilotage-p1-8) · f139485
- 2026-12-09 05:44 · P1.8 · dev · fini (skills 41 et 36 lignes, 39 tests ciblés ; syntaxes de config des clients marquées à vérifier) · 5898383
- 2026-12-09 05:44 · P1.8 · second-avis · lancé · 5898383
- 2026-12-09 05:46 · P1.8 · second-avis · 1 high, 1 medium, 1 low (reprise/second-avis-p1-8.md) · 5898383
- 2026-12-09 05:46 · P1.8 · review · lancée (Opus) · 5898383
- 2026-12-09 05:48 · P1.8 · review · passe 1 : 2 Important corrigés (commande --project inopérante hors dépôt → --directory, tests de cohérence doc/code) ; passe 2 lancée · e000ae4
- 2026-12-09 05:48 · P1.8 · décision · D-P1-6 corrigée : `uv run --directory <dépôt>` au lieu de `--project` (échec vérifié hors dépôt) ; spec alignée par l orchestrateur · e000ae4
- 2026-12-09 05:49 · P1.6c · review · passe 1 : 2 Important corrigés (garde chemins.memoire, tests à un seul côté étendu) ; passe 2 lancée · cffb921
- 2026-12-09 05:50 · P1.8 · review · passe 2 : 1 Important corrigé (test de commande renforcé), docstring mcp/cli alignée ; passe 3 lancée · 42458c3
- 2026-12-09 05:50 · P1.8 · PR · #32 ouverte, CI en attente · 42458c3
- 2026-12-09 05:50 · P1.8 · review · passe 3 : aucun Important, prête · 42458c3
- 2026-12-09 05:55 · P1.6c · review · passe 2 : aucun Important, prête (rebasée sur f139485) · 6aeb31d
- 2026-12-09 05:55 · P1.6c · PR · #33 ouverte, CI en attente · 6aeb31d
- 2026-12-09 06:06 · P1.8 · CI · verte (PR #32) · 42458c3
- 2026-12-09 06:06 · P1.8 · fusion · #32 MERGED · 13e1ba8
- 2026-12-09 06:12 · P1.6c · CI · verte (PR #33) · 6aeb31d
- 2026-12-09 06:12 · P1.6c · fusion · #33 MERGED · e8b2844
- 2026-12-09 06:13 · run · décision · VERSION 0.8.0 dans la PR d état #31 · e8b2844
- 2026-12-09 06:30 · run · CI · rouge (PR #31) : test_mcp_stdio attendait serverInfo.version 0.7.0 en dur ; lu par cli.version() · e8b2844
- 2026-12-09 · run · CI · main verte après V6 (suite complète) · e8b2844
- 2026-12-09 07:06 · run · fusion · #31 MERGED (état du run, VERSION 0.8.0) ; CI de main verte · ac03221
- 2026-12-09 07:06 · run · release · tag v0.8.0 et release GitHub publiés · ac03221
- 2026-12-09 07:06 · run · publication · runtime v0.8.0 publié dans le dépôt de configuration (PR #10 MERGED) · ac03221
- 2026-12-09 07:06 · run · ménage · 11 worktrees retirés, 13 branches locales, 0 distantes supprimées (en attente d accord) · ac03221
- 2026-12-09 · audit · fusion · #36 MERGED (stabilisation P1 après audit externe) · c6069a1
- 2026-12-09 10:25 · suivi audit · fusion · #37 MERGED (squelette d init toléré par sync, flags vides, chemins de reprise, inclure_flags MCP) · 7579c95
- 2026-12-09 10:25 · run · décision · version corrective 0.8.1 (PR #36 et #37) · 7579c95
- 2026-12-20 09:59 · run · décision · sprint 11 ouvert : 6.4 partie A et relecture de la spec P2 · 3400533
- 2026-12-20 10:00 · 6.4 · dev · lancé (Sonnet, worktree pilotage-6-4, partie A) · 3400533
- 2026-12-20 10:07 · P2 · décision · relecture de la spec rendue (reprise/relecture-spec-p2.md), D-P2-1 à D-P2-16 proposées · 3400533
- 2026-12-20 10:09 · 6.4 · dev · fini (33 tests ciblés verts ; 6 écarts spec/code au rapport) · 9c5b6e3
- 2026-12-20 10:11 · 6.4 · second-avis · 0 high, 0 medium, 7 low (reprise/second-avis-6-4.md) · 9c5b6e3
- 2026-12-20 10:22 · 6.4 · review · passe 1 : 1 medium corrigé (mutex réel lu en démo), 1 nit · 1ba1299
- 2026-12-20 10:22 · 6.4 · PR · #39 ouverte, CI en attente · 1ba1299
- 2026-12-20 10:22 · 6.4 · review · passe 2 lancée (correctif seul) · 1ba1299
- 2026-12-20 11:00 · 6.4 · review · passe 2 : 1 medium corrigé (test : os.environ.pop interdit par test_isolement, CI rouge run 50607036765) · 9ae49b5
- 2026-12-20 11:00 · 6.4 · CI · rouge sur 1ba1299 (test_isolement), verte sur 9ae49b5 · 9ae49b5
- 2026-12-20 11:00 · 6.4 · fusion · #39 MERGED (partie A) ; partie B humaine · 42f53db
- 2026-12-20 11:19 · run · décision · version 0.9.0 (6.4 partie A, PR #39), demandée par l'utilisateur · f78d921
- 2026-12-20 11:41 · run · fusion · #42 MERGED (VERSION 0.9.0) ; CI verte · 61f024a
- 2026-12-20 11:41 · run · release · tag v0.9.0 et release GitHub publiés · 61f024a
- 2026-12-20 11:41 · run · publication · runtime v0.9.0 publié dans le dépôt de configuration (PR #12 MERGED) · 61f024a
- 2026-12-21 09:56 · run · décision · sprint 12 ouvert : 10.1 puis 10.2 (attentes durables), v0.10.0 · 76c5d03
- 2026-12-21 09:56 · 10.1 · dev · lancé (Sonnet, worktree pilotage-projets-10-1) · 76c5d03
- 2026-12-21 10:03 · 10.1 · dev · fini (1627 tests ciblés verts ; attentes_closes par projet dans assembler_faits, valider_cle_attente partagée) · fcdd46a
- 2026-12-21 10:03 · 10.1 · second-avis · lancé · fcdd46a
- 2026-12-21 10:06 · 10.1 · second-avis · 0 high, 3 medium, 2 low (reprise/second-avis-10-1.md) · fcdd46a
- 2026-12-21 10:06 · 10.1 · review · lancée (Opus) · fcdd46a
- 2026-12-21 10:22 · 10.1 · review · passe 1 : 2 medium et 1 low corrigés (test figé de detail, dates extrêmes du journal), 1 rejeté (story humaine citée par le journal) ; passe 2 lancée · c956f58
- 2026-12-21 10:39 · 10.1 · CI · verte (PR #50, run 50769162814) · c956f58
- 2026-12-21 10:41 · 10.1 · review · passe 2 : aucun Important, 2 nits (clé à comparer par instant UTC : reporté à la 10.2) ; prête · b7c8154
- 2026-12-21 11:00 · 10.1 · CI · verte (PR #50, run 50772478198) · b7c8154
- 2026-12-21 11:00 · 10.1 · fusion · #50 MERGED · 28c5cb5
- 2026-12-21 11:00 · 10.2 · dev · lancé (Sonnet, worktree pilotage-projets-10-1, branche depuis main) · 28c5cb5
- 2026-12-21 11:14 · run · décision · accord de l'utilisateur pour le tag annoté v0.10.0 et la release GitHub, après fusion de la PR de version et CI de main verte · 28c5cb5
- 2026-12-21 11:25 · 10.2 · dev · fini (tests ciblés verts ; clés comparées par instant UTC) · 5b7e0a1
- 2026-12-21 11:25 · 10.2 · PR · ouverte, CI lancée en parallèle de la relecture · 5b7e0a1
- 2026-12-21 11:25 · 10.2 · second-avis · lancé · 5b7e0a1
- 2026-12-21 11:39 · 10.2 · CI · verte (PR #52, run 50779998672) · 5b7e0a1
- 2026-12-21 11:39 · 10.2 · second-avis · 0 high, 0 medium, 6 low (reprise/second-avis-10-2.md) · 5b7e0a1
- 2026-12-21 11:39 · 10.2 · review · lancée (Opus, rebase sur 72f7384) · 5b7e0a1
- 2026-12-21 11:48 · 10.2 · review · passe 1 : aucun Important, 8 nits (4 reportés : tiroir ouvert, double calcul de l'état), oracle de test rendu exact ; rebasée sur 72f7384, prête · e5333f1
- 2026-12-21 12:06 · 10.2 · CI · verte (PR #52, run 50783891118) · e5333f1
- 2026-12-21 12:06 · 10.2 · fusion · #52 MERGED · 8c41d25
- 2026-12-21 12:07 · run · décision · PR de version 0.10.0 ouverte (notes de release dans la PR) · 63156bb
- 2026-12-21 12:24 · run · fusion · #53 MERGED (VERSION 0.10.0) · 2e992d0
- 2026-12-21 12:42 · run · CI · main verte après la PR de version (run 50789833068) · 2e992d0
- 2026-12-21 12:42 · run · release · tag v0.10.0 et release GitHub publiés · 2e992d0
