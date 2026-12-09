# Second avis P1.6c (commit 18b730a)

Base à jour (merge-base 7181dc4 = main). Lecture seule.

- medium · `pilotage/chemins.py:327-328` (`memoire()`) : garde « clone = racine locale ou ancêtre » encore sur `Path.resolve()` brut ; un seul côté en `\\?\` et la garde ne se déclenche pas. Même classe de bug, non traitée.
- medium · tests de forme étendue (`test_memoire_sync.py`, `test_sync_operations.py`, `test_chemins.py`) : monkeypatch appliqué aux deux côtés, l'ancien `!=` passe aussi (vérifié par exécution). Il faut un test à un seul côté étendu.
- medium · `pilotage/memoire/index.py:120-134` : retry borné sur `journal_mode=WAL` seulement ; `BEGIN IMMEDIATE` et la création du schéma sans retry ; aucune preuve de stabilité sur les trois OS.
- low · `_passer_en_wal` sans test (retry, borne, autre erreur relevée).
- low · point « 8.3 » non testé (`resolve()` déplie déjà les noms courts).
- low · `"locked" in str(exc)` retente aussi SQLITE_LOCKED ; borné à 10 s.
- Aucun contournement de garde trouvé ; pas de dépendance nouvelle ; graphe des imports respecté.
