# Second avis — P1.6 (3379aa1)

Base : merge-base 5756940, à jour avec origin/main. Lecture seule, tests non exécutés.

1. medium (probable) · `pilotage/memoire/api.py:75-84` (`_lire`), `pilotage/memoire/cli.py:143-164` · `sqlite3.OperationalError` (« database is locked » au-delà de 5 s, erreur E/S) non traduite : trace Python en CLI, exception non typée pour P1.7. Aucun test.
2. low · `tests/test_memoire_cli.py:357, 367, 378, 501` · mocks de modules internes (`api._identifiant`, `stockage.verrou`, `sync_git.synchroniser`), contraires à REVIEW.md §5 ; verrou occupé jamais testé avec un vrai verrou.
3. low · `tests/test_memoire_cli.py:37` · aucun test d'expiration (TTL) au niveau API/CLI : la date du jour passée à `empaqueter_contexte` et `chercher` n'est pas vérifiée.
4. low (probable) · `pilotage/memoire/cli.py:86` · `print` avec `ensure_ascii=False` sur un stdout cp1252 redirigé : `UnicodeEncodeError` possible.

Vérifié sans défaut : rejet fail-closed avant tout disque, refus de `..`/`C:`/`\` sans écho, pas de verrou imbriqué, packing délégué, `omis` résumé, `max_tokens` borné, nonce par appel, graphe d'imports, `--json`, conflit de sync → code 1.
