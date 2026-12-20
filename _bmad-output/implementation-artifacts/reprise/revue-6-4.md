# Revue — story 6.4 partie A

## Passe 1 (Opus, SHA 9c5b6e3 → 1ba1299)
- **medium, corrigé** : `serveur/enfants.lire_cycle()` lisait le vrai mutex de synchro en démo (cycle réel affiché « en cours » dans l'appli de démo ; 4 tests de `test_jeu_demo.py` échouaient sur un poste où le mutex était tenu). Cycle neutre en démo, `PILOTAGE_NOM_MUTEX` propre à chaque test, test `test_demo_cycle_neutre_meme_si_le_mutex_est_pris`.
- **nit, corrigé** : docstring de `chemins.mode_demo()` (la garde contre la vraie racine est dans `jeu_demo.py`).
- Écartés : second avis n° 2 à 7 (n° 5 vérifié à l'exécution ; n° 6 : heure injectable, `test_jeu_demo.py` joué sous 24 fuseaux, vert).
- Écarts spec/code du développeur acceptés : attentes sur `pc-a`, rapport en 503 en démo, `COMPUTERNAME`/port/`--group outils` dans la commande, `projets.yaml` sans PyYAML puis validé, `projet-m` à `projet-q` dans `echecs`.
- Nits non corrigés : `corrige.md` par `write_text`, appel de `chemins._racine_locale_par_defaut()` privé.
- Tests : ruff OK ; `test_jeu_demo.py` 34 ; serveur, sessions, publication, imports, sans-fenêtre 233.
