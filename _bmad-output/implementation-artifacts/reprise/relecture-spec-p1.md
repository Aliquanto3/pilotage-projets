# Relecture de la spec P1 avant code (2026-12-08)

Sous-agent Opus indépendant, lecture seule, contre le code et MCP `2025-03-26`. Vérifié : FTS5
`unicode61 remove_diacritics 2` disponible dans `.venv` (Python 3.14, SQLite 3.53), `memoire`
trouve « mémoire ». Corrections reportées dans la spec (§ « Précisions après relecture ») ;
décisions dans `decisions-a-confirmer.md` (D-P1-1 à D-P1-7, validées le 2026-12-08).

## Corrections de spec (numéros repris dans la spec, R1 à R25)

- R1 `cadrer_message` passe l'id par `ids.valider_id` (cadrage.py:162) : grammaire d'id par couche, `trust` fermé, `preambule_memoire` dédié.
- R2 `neutraliser` ne vise que `PILOTAGE-MESSAGE` (cadrage.py:117-156) : le XML reste du texte sous nonce.
- R3 clé `<org>--<projet>` ambiguë (`valider_projet` accepte `--`, ids.py:12) : découpe au premier `--`, propriétaire par `est_login_github` (chemins.py:43).
- R4 `proprietaire_defaut` = `chemins.proprietaire_github()` (lève `ConfigurationGithubAbsente`, chemins.py:238-246).
- R5 pas de `nom_pc` accessible à `memoire` (hooks/_commun.py:213, scan/lecture.py:30) : `chemins.nom_pc()`.
- R6 `id`, `date`, `maj`, `pc`, `schema` générés serveur ; horloge et aléa injectables ; format `AAAA-MM-JJTHH:MM:SSZ`.
- R7 `annule` : existence et antériorité vérifiées en `stockage` ; cible et annulation écartées au packing.
- R8 `cible` d'un flag : existence en `stockage`/`api`, scope `_global` ou celui du flag.
- R9 `ttl_days` obligatoire et « défaut 90 » ; expiration non spécifiée.
- R10 `yaml.safe_load` rend `datetime.date` ; clés YAML dupliquées silencieuses.
- R11 Obsidian Properties ne gère pas les objets imbriqués (`evidence`).
- R12 `fichiers_touches` sans borne de longueur ; `ref` jamais ouvertes.
- R13 `MAX_PATH` Windows : clé ≤ 100.
- R14 `chemins` : `CLES_CONFIG`, `CLES_TEXTE`, `journal_mcp`, chemin du verrou.
- R15 `creer_exclusif` sans `fsync`, écrit après création (chemins.py:443-460) : flag vide irremplaçable.
- R16 `os.replace` lève `PermissionError` sous Windows si le fichier est ouvert (chemins.py:318-334).
- R17 verrou : `msvcrt.locking`, hors clone, partagé avec `sync` ; CI Windows seule (ci.yml:14).
- R18 WAL : `BEGIN IMMEDIATE` ; base corrompue verrouillée : repli `:memory:`.
- R19 `MATCH` brut lève `fts5 syntax error` ; forme du résultat et ordre `bm25` ; `--inclure-flags` absent.
- R20 parcours sans liens ni jonctions, `chemins.joindre_sous` (chemins.py:304-315) partout.
- R21 clone initial absent ; `.gitattributes` `history/*.jsonl merge=union`, `* text eol=lf`.
- R22 `uv run python` retire PyYAML : `--group outils`.
- R23 noms d'outils incohérents (`memory_search`, `context_pack`) ; critère « écrire dans `records/` » sans objet.
- R24 détails du protocole MCP (voir spec).
- R25 packing : budget, pertinence, saut sans troncature, State trop gros, forme du résultat.

## Découpage

- P1.0 touche aussi `tests/conftest.py` (`PILOTAGE_DEPOT_MEMOIRE`, garde « jamais github.com ») et crée `nom_pc`, `journal_mcp`, `verrou_memoire`.
- P1.5 ← P1.3 (même verrou, clone initial, `.gitattributes`).
- P1.8 après P1.7 (V6).
- P1.6 touche `README.md` et la docstring C1 de `lancer.py`.
- Contrôles d'existence (`cible`, `annule`) en P1.3, jamais dans les schémas de P1.1.
