# Second avis — P1.3 (commit 3e19b6b, base e46b8a7)

Aucun high. 44 tests ciblés verts, 2 sautés.

- medium · `stockage.py:246` · `annule >= id` compare l'id entier (suffixe hexa aléatoire) : annulation légitime dans la même seconde refusée selon le hasard.
- low · `stockage.py:156` (171, 202, 221) · `_chemin` résolu, donc `is_symlink()` toujours faux pour state/history : lien interne au clone suivi.
- low · `tests:365-380` · marge d'environ 1 s dans le test du verrou (flaky sous charge).
- low · `stockage.py:133-138, 193-194, 310` · `ErreurConfiguration`, `PermissionError` après essais, `OSError` de `os.link` hors `ErreurStockage`.
- low · `stockage.py:76` · `_essayer_verrou` avale tout `OSError` (EBADF → `ErreurVerrou` après 5 s).
- low · tests de lien sautés sur ce poste ; jonctions non testées.
