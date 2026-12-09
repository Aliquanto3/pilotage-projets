# Revue P1.6c

## Passe 1 (18b730a → cffb921)
- medium réel, corrigé : garde de `chemins.memoire()` sur `resolve()` bruts ; passe par `resolu_normalise` ; test `test_memoire_contenant_la_racine_locale_refusee_racine_en_forme_etendue`.
- medium réel, corrigé : tests de forme étendue sur un seul côté (l'ancien `!=` échoue désormais, vérifié).
- medium écarté : `BEGIN IMMEDIATE` attend déjà via `busy_timeout` ; seul `journal_mode=WAL` rend « locked » sans attendre (8 passages verts).
- low reportés ou acceptés : `_passer_en_wal` sans test unitaire ; noms 8.3 déjà dépliés par `resolve()` ; `"locked" in str(exc)` borné à 10 s.
- Pre-existing hors périmètre : `pilotage/serveur/reprise.py` l. 299-312 et 495, `resolve()` non normalisés (story de suivi).

## Passe 2 (rebasée : 2b99e3f, 6aeb31d)
- Aucun Important. Garde, `meme_chemin`, retry WAL et skips Windows vérifiés ; 556 tests ciblés verts, test concurrent 5/5.
- Nits : aide `_etendre_resolve_si` recopiée dans 3 fichiers de tests ; clone UNC refusé (voulu).
- Pre-existing : `meme_chemin` ne replie pas la casse sous macOS (faux refus possible, jamais de contournement) ; `serveur/reprise.py`.
