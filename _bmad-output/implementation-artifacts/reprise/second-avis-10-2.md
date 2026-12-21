# Second avis : story 10.2 (5b7e0a1)

Relecture adversariale en lecture seule (Haiku). Base en retard d'un commit (72f7384, cahier de recette HTML, sans code). 663 tests ciblés verts.

1. **low** · `pilotage/scan/donnees.py:133` : le dossier projet des clôtures n'est pas vérifié contre les liens (lecture seule, schéma validé par fichier).
2. **low** · `pilotage/sync/operations.py:149-158` : `exists()` puis `ecrire_atomique` au lieu d'une création exclusive (fenêtre couverte par le mutex du cycle).
3. **low** · `pilotage/sync/operations.py:145` : un lien donne la raison `cloture-differente`, trompeuse, sans écrasement.
4. **low** · `pilotage/serveur/mutations.py:199-212` : deux POST avant synchro déposent deux opérations de même clé, deux fichiers, deux places du plafond de 200.
5. **low** · `pilotage/scan/donnees.py:116-140` : au-delà de 200 clôtures, une ancienne attente close encore dans l'instantané réapparaît (conforme à la fiche).
6. **low** · tests : oracles `erreur in {…}` à deux messages ; `contenu_cloture` recalcule l'attendu avec le même constructeur.

Vérifié sans défaut : corps fermé, `verifier_projet` et attente avant écriture, aucun chemin construit depuis `story`/`depuis`, origine et jeton, trace et rejeu, clé UTC, assemblage branché, `REGISTRE`, `RAISONS`, `DEPOTS`, CSS en variables.
