# Revue P1.4

## Passe 1 (2026-12-08, SHA revu 56fc096, CI absente)
- Important · medium · `LIMIT 50` perdait sans trace les correspondances au-delà · corrigé (2d1b55d) : `count(*)` sur la même clause, `omis["limite"]` ; test `test_correspondances_au_dela_de_la_limite_comptees`.
- Nit · low · `ttl_days` non appliqué par `search` · corrigé : expirée = `aujourd_hui > verified_at + ttl_days`, omise sous `expire` ; `aujourd_hui` injectable (défaut `date.today()`) ; colonne `expire_apres`.
- Nit · low · dossier `state/` etc. en lien non compté en portée par défaut · corrigé (`lien`).
- Nit · low · réécriture à taille égale et mtime restauré non réindexée · rejeté (contrat R18, index jetable).
- Nit · low · mots reliés par `OR` · rejeté, documenté (rappel, `bm25`, guillemets : aucune syntaxe injectable).
- Complexité : 0 constat.
- À transmettre : P1.6 passe la même date du jour à `empaqueter_contexte` et à `index.chercher(aujourd_hui=…)` ; raisons d'`omis` de `chercher` : `secret`, `invalide`, `lien`, `stale`, `deprecated`, `expire`, `annulee`, `annulation`, `budget`, `limite`.

## Passe 2 (2026-12-08, SHA revu 2d1b55d, CI non vérifiée)
- Important · medium · colonne `expire_apres` ajoutée sans changer `user_version` : une base v1 à 10 colonnes donnait une `OperationalError` au lieu d'une reconstruction · corrigé (9011e9a) : `_ouvrir` compare les colonnes à `_COLONNES` et reconstruit (verrous non rattrapés) ; test `test_colonnes_anciennes_a_version_egale_reconstruites`.
- Vérifié : `count(*)` de `limite` et résultats sur le même fragment SQL, pas de double compte ; expiration équivalente à `empaqueter_contexte` ; expiration recalculée à la réindexation ; `sans_scope` limité aux dossiers en lien.
- Complexité : 0 constat.

## Passe 3 (2026-12-08, SHA revu 9011e9a, CI non attendue)
- Aucun Important : contrôle des colonnes tient ; verrou d'un autre processus → `OperationalError` relevée sans reconstruction (vérifié par script) ; écriture concurrente WAL, base neuve, ordre des colonnes sans effet.
- Nit · low · `documents_fts` absente ou de schéma différent avec `user_version=1` → `OperationalError` permanente · reporté (altération manuelle seulement).
- Complexité : 0 constat.
