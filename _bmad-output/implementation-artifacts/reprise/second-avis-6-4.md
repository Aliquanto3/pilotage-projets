# Second avis — story 6.4 partie A (commit 9c5b6e3)

Relecture adversariale (Haiku, lecture seule) du diff `origin/main..story/6-4`, base à jour.
Tests ciblés : `test_jeu_demo`, `test_imports`, `test_publication` verts (70). Aucun high, aucun medium certain.

1. low · `pilotage/chemins.py` `mode_demo()` : ne refuse pas une racine surchargée égale à la vraie racine locale ; la docstring « ne peut pas toucher les vraies données » est alors fausse (écritures de reprise, message, projets dans la vraie racine, scan et sync désactivés sans avertissement).
2. low · environnement : `PILOTAGE_DEMO=1` persistant avec `PILOTAGE_RACINE_LOCALE` posée désactive silencieusement scan, sync et rapport en usage réel.
3. low · `pilotage/scan/processus.py` : `pid_cree == "1"` vivant seulement en démo ; un vrai `pid_cree` est un FILETIME, jamais `"1"` ; test des deux cas présent. Pas de fuite.
4. low · `enfants.lancer`, `routes.py`, `relance.py`, `rapport.py`, `serveur/cli.py` : tous gardés par `mode_demo()` avant tout lancement ; tests `test_demo_*` avec le double `aucun_processus`. Aucun trou.
5. low · `outils/jeu_demo.py` `verifier_dossier` : tests sans variante de casse, sans `..`, sans jonction.
6. low · `outils/jeu_demo.py` : veille = jour local − 1, `pc-b` sans nouvelles depuis la veille 23:10 ; jeu construit tôt le matin ou vers minuit → colonnes différentes ; les tests de colonnes utilisent l'heure réelle.
7. low · `outils/jeu_demo.py` : écriture non transactionnelle ; une erreur de validation en cours laisse un dossier non vide, refusé ensuite.
