# Revue — P1.6

## Passe 1 (Opus, 3379aa1 → 672deca)
- Important (corrigé) : `sqlite3.OperationalError` non typée hors de `api.search` ; `api._lire` traduit `sqlite3.Error` en `Indisponible` (code 1), test avec `BEGIN EXCLUSIVE` réel.
- Nit (corrigé en partie) : mock de `stockage.verrou` remplacé par un vrai verrou ; doubles gardés pour `api._identifiant` (aléa, REVIEW §5) et `sync_git.synchroniser` (message ; conflit réel déjà testé).
- Nit (corrigé) : test d'expiration via l'API (`omis == {"expire": 1}`).
- Nit (corrigé) : stdout reconfiguré en UTF-8 dans `cli.main`, test en sous-processus sous cp1252.
- Nit (reporté, hors périmètre) : `OSError` à l'ouverture du verrou → `ErreurStockage` → `ArgumentInvalide` (code 2 au lieu de 1) ; correctif dans `stockage.py`.
- Échec connu : `tests/test_lancer.py::test_cinq_sous_commandes` (liste des sous-commandes), en attente de l'accord de l'utilisateur.

## Passe 2 (Opus, 672deca)
- Aucun Important : correctif juste et complet (seul `search` touche SQLite ; `context_pack`, `initialiser` et les écritures déjà couverts) ; reconfiguration de stdout sûre ; tests de verrou déterministes et isolés.
- Nit (non corrigé) : les deux tests de verrou prennent ~10 s chacun (délai de 5 s attendu deux fois, non paramétrable depuis le périmètre).
- Nit (accepté) : `subprocess.run` sans `options_sans_fenetre()` dans un test.
- Pre-existing (medium, reporté) : `test_memoire_stockage.py::test_concurrence_ids_distincts_rien_perdu_ni_entrelace` instable (1 sur 4) sur `ErreurLien` « chemin hors de sa racine » ; piste non vérifiée : `Path.resolve()` sous Windows sur fichier tenu (nom court 8.3). Story de suivi sur `stockage.py`.
