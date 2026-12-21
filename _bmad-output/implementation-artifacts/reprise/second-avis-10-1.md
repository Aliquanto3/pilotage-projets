# Second avis : story 10.1 (fcdd46a)

Relecture adversariale en lecture seule (Haiku), base à jour (merge-base = origin/main 76c5d03).

1. **medium** · `tests/test_serveur_etat.py:136` : liste des clés de `detail` figée sans `attentes_durables` (ajoutée par `etat.detail`) ; test rouge, CI rouge assurée.
2. **medium** · `pilotage/noyau/faits.py:173` : `naif.astimezone()` hors du `try` de `_instant_local` ; une date `0001-01-01` ou `9999-12-31` lève `OSError`/`OverflowError`, avalée par `faits_gh.py:213` : le projet perd tous ses faits de dépôt.
3. **medium** · `pilotage/noyau/faits.py:251` : une story `(humaine)` active disparaît dès qu'une ligne quelconque du journal la cite, même non-attente (fiche : « dès ready-for-dev, même sans ligne de journal »).
4. **low** · `pilotage/noyau/etat.py:401` : attente durable placée avant le test `run-bloque` (l.411) ; à vérifier contre l'intention (dev-story dit l'inverse).
5. **low** · `pilotage/noyau/etat.py:221-228` : un `depuis` extrême accepté par le schéma peut lever `OverflowError` au tri dans `_attentes_durables`.

Vérifié sans constat : ruff, 512 tests ciblés, publication, charte, schéma fermé et facultatif, compatibilité sans `attentes`, règles de clôture et classement.
