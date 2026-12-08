# Second avis — P1.5 (commit 48e7fd6, base 134c395)

Aucun high ni medium. Aucun chemin de push vers un autre dépôt (URL et pushurl relues avec `insteadOf`/`pushInsteadOf`, contrôle rejoué avant chaque push, `git push origin main` explicite, `est_prive` fail-closed). 56 tests verts en 98 s.

- low · `tests/test_memoire_sync.py:296` · `depot_de_url` (module testé) doublé, contraire à REVIEW §5.
- low · `tests/test_memoire_sync.py:539` · `sync_git.tirer` doublé (mock interne).
- low · `sync_git.py:409, 475` · `rebase --abort` au démarrage jette une résolution manuelle en cours.
- low · `sync_git.py:324` · verrou tenu pendant le `git pull` réseau (jusqu'à 120 s) : écritures d'agent en `ErreurVerrou` pendant tout le pull.
- low · `sync_git.py:345` · `:(exclude)*.tmp` sensible à la casse (`flags/B.TMP` ajouté).
- low · tests · ~98 s, sous-processus git réels : risque sous CI chargée.
- low · `tests/test_memoire_sync.py:9` · helpers importés de `tests.test_memoire_stockage`.
