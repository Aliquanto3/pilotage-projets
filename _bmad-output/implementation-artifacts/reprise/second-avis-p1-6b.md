# Second avis — P1.6b (2964e95)

Base à jour. Tests chemins + stockage : 106 verts, 2 sautés.

1. medium (probable) · `pilotage/chemins.py:366` · `sans_prefixe_etendu` retire `\?\` sans vérifier ; `ntpath.realpath` (3.14) ne le retire que si le retrait ne change pas le sens (noms finissant par point ou espace). Sonde : `\?\C:\base\.. \x.jsonl` accepté après correctif, refusé avant. Contournement possible si un dossier ou lien `.. ` existe sous la racine (appelants E/S : `sync/copie.py`, `serveur/appli.py:151`, hooks).
2. medium (probable) · `pilotage/memoire/records.py:39, 76` · même asymétrie non corrigée : racine `resolve()` non normalisée face à un `resolu` normalisé → `chemin_sur` rend `None`, fiches ignorées en silence.
3. low · `memoire/sync_git.py:269`, `sync/depot.py:197` · comparaisons `resolve()` non normalisées : faux refus possible (préexistant).
4. low · `chemins.py:366` · base UNC non retirée face à `\?\UNC\` : faux refus (fail-closed).
5. low · `tests/test_chemins.py` · pas de tests de refus pour `\?\GLOBALROOT`, `\?\Volume{…}`, `\?\UNC\`, autre lecteur (la sonde les refuse).
6. low · `stockage.py:111` · `ErreurVerrou` → `Indisponible` dans l'API : correct ; `sync_git` le rend en « verrou occupé ».
