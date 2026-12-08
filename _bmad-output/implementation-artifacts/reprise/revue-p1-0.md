# Revue P1.0

## Passe 1 (2026-12-08, SHA revu 27a23bc, CI absente)
- Important · medium (second avis) · `memoire` égal à la racine locale ou à un parent (y compris par `..`) : index et verrou dans le clone · corrigé (92ea265) : `chemins.memoire()` résout et lève `ErreurConfiguration` ; 4 tests + dossier voisin accepté. Les appelants (P1.3 à P1.7) laissent passer ou affichent `ErreurConfiguration`.
- Nit · low · garde de `conftest.py` sur `racine/"memoire"` · rejeté : sous `PILOTAGE_RACINE_LOCALE`, `_sous_racine` ignore `config.json`, chemins identiques.
- Pre-existing · low · `hooks/_commun.py:213` `nom_pc` par `os.uname()` sans `COMPUTERNAME` (Windows : `ErreurId`) ; 3 copies de `nom_pc` · reporté (faire déléguer `scan.lecture` à `chemins.nom_pc` plus tard).
- Pre-existing · low · imports dynamiques non vus par `test_imports.py` · reporté.
- Pre-existing · low (reviewer) · la clé `donnees` a le même trou que `memoire` · noté, non corrigé.
- Complexité : 0 constat.

## Passe 2 (2026-12-08, SHA revu 92ea265, CI en cours)
- Correctif de la passe 1 : tient. Vérifié sous Windows : casse du lecteur, `..` sur un chemin inexistant, `\?\`, jonction NTFS, voisin `locale-memoire` accepté, surcharge `PILOTAGE_RACINE_LOCALE` intacte ; les tests ajoutés échouent sans le correctif (4 échecs).
- Nit · low · alias UNC du disque local (`\localhost\C$\…`) non refusé · reporté (configuration improbable, parade coûteuse).
- Nit · low · Pyright « object not assignable to str » `chemins.py` l.251, 262 (préexistant), 273 (`depot_memoire`, même motif) · reporté, à corriger d'un coup hors story.
- Complexité : 0 constat.
