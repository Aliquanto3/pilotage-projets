# Revue — P1.6b

## Passe 1 (Opus, 2964e95 → 287d4bd)
- Important (corrigé) : `sans_prefixe_etendu` retirait `\?\` sans condition (`.. `, `a.`, `GLOBALROOT`, `Volume{…}` passaient ou changeaient de sens). Retrait seulement si forme `X:\…`, aucun composant finissant par point ou espace, et `abspath(reste) == reste` ; sinon refus.
- Important (corrigé) : asymétrie dans `records.chemin_sur` et `lire_records` (racine non normalisée) ; test qui échoue sans correctif.
- Nit (fait) : tests de refus `.. `, `a.`, `a `, `GLOBALROOT`, `Volume{…}`, UNC, autre lecteur.
- Pre-existing low (non corrigé) : `sync_git.py:269`, `sync/depot.py:197`, `index.py:214/252` comparent des `resolve()` non normalisés (faux refus).
- Pre-existing medium (report) : `test_memoire_index.py::test_acces_concurrent_sans_database_is_locked` instable (~1 sur 10), `database is locked` sur `PRAGMA journal_mode=WAL` (`index._ouvrir`, l. 124).
- Boucle de 20 passages du test de concurrence du stockage : 20/20.

## Passe 2 (Opus, 287d4bd)
- Aucun Important : une vingtaine de formes sondées (casse, `/`, `..`, point ou espace final, GLOBALROOT, Volume, UNC, noms réservés, flux, liens, jonctions) sans sortie de la racine ; pas de faux refus sur 8.3 ou espaces ; normalisation symétrique ; tests en échec sur l'ancien code ; boucle de 20 : 20/20.
- Nit (non corrigé, préexistant) : racine sur partage réseau refusée à tort si `resolve()` rend `\?\UNC\…` (hors usage réel).
