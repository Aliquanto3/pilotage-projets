# Second avis — P1.1 (commit 41c48a0, base 8b07836)

Aucun constat high. 928 tests ciblés verts. Tous les champs libres des 4 schémas passent par `texte_libre`, `liste`, `preuve` ou `chemin_relatif`. Noyau pur. `REGISTRE` et C2 cohérents.

- medium · `pilotage/noyau/texte.py` (`_JETONS`, `(?:key|token|secret|password)=`) · pas de frontière de mot : `primary_key=id`, `sort_key=name`, `monkey=banana` refusés en mutation ; faux positifs probables sur des titres et résumés de décisions de code.
- low · `texte.py`, lookbehind `(?<![A-Za-z0-9])` · jeton collé à une lettre non détecté (`tokenghp_…`, `xsk-…`) ; compromis pour éviter `task-list`.
- low · `texte_libre(lignes=True)` via `valider_corps` · jeton coupé par un saut de ligne accepté.
- low · `texte.py` · forme `password: x` / `api-key: x` non détectée (la spec ne demande que `NOM=valeur`).
- low/medium · `pilotage/noyau/ids.py:47-56` (`valider_projet`, repris par `valider_cle_projet`) · `-p`, `-rf` acceptés, donc `x---p` valide ; exploitable seulement si une story future passe le projet à `git` sans `--`.
- low · `_preuve.py` `chemin_relatif` · `%2e%2e/x` accepté (littéral, jamais ouvert) ; noms réservés Windows non refusés dans les chemins.
- low · tests · rien sur `-p`/`x---p`, `tokenghp_`, saut de ligne dans un jeton, `primary_key=`.
