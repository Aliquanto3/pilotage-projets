# Second avis — P1.0 (commit 27a23bc, base 8b07836)

Aucun constat high. 59 tests ciblés verts.

- medium · `pilotage/chemins.py:320-332` · `memoire` configuré égal à la racine locale ou à un parent (ou contenant `..`, non normalisé) : `index_memoire()` et `verrou_memoire()` tombent dans le clone ; aucun test.
- low · `tests/conftest.py:~152-160` · la garde contrôle `racine/"memoire"` et non `chemins.memoire()` (même écart que `donnees`).
- low · `hooks/_commun.py:216-218` vs `chemins.py:460`, `scan/lecture.py:37` · `nom_pc` diverge seulement sans `COMPUTERNAME` (hooks : `os.uname()`, absent sous Windows) ; identique sinon.
- low · `tests/test_imports.py` · imports dynamiques (`importlib.import_module`, `__import__`) non vus.
- RAS : parité `depot_memoire`/`depot_donnees`, validation de `journal_mcp`, graphe d'`AGENTS.md`, publication.
