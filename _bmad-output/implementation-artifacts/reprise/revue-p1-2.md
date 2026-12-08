# Revue P1.2

## Passe 1 (2026-12-08, SHA revu 7301660, CI absente)
- Important · medium · `verifie + timedelta(ttl_days)` lève `OverflowError` pour un `verified_at` proche de 9999-12-31 (accepté par le schéma) : une fiche `_global` faisait tomber `context_pack` pour tous les projets · corrigé (2779453) : `(jour - verifie).days > ttl_days` ; test `test_record_verifie_en_9999_ne_plante_pas`.
- Nit · low (complexité) · `omis` grossissait avec tout l'historique · corrigé : parcours arrêté à la 5e entrée retenue.
- Nit · low (second avis) · sosies de R manquants (`ʀ` U+0280, `Ꮢ` U+13D2) · corrigé ; `test_cadrage.py` inchangé et vert.
- Nit · low (second avis) · `parser_frontmatter` gardait `\r` · corrigé (fins de ligne ramenées à `\n`).
- Rejetés : taille du préambule (conforme à la borne basse) ; history au-delà de 5 absente d'`omis` (spec) ; `KeyError` sur entrée incomplète (entrées validées par contrat) ; `neutraliser` des messages inchangé (voulu).
- Reporté à P1.4 et P1.6 : nonce frais à chaque appel ; `omis` ne doit pas gonfler la réponse MCP (records `stale`/`deprecated`/`expire` tous listés).
- Décision signalée : D-P1-10 (State maximal omis à 400 tokens).

## Passe 2 (2026-12-08, SHA revu 2779453, CI non attendue)
- Correctifs de la passe 1 : tiennent (bornes d'expiration et dates extrêmes sans `OverflowError` ; choix des 5 History inchangé par l'arrêt anticipé, `annulees` calculé sur tout le journal ; sosies de R sans effet sur les messages ; `\r---\r` dans le corps ne ferme pas le frontmatter).
- Nit · low · docstring d'`omis` disait « borné quelle que soit la taille du journal » · corrigé (3f003a5), formulation exacte, sans plafond ajouté.
- Complexité : 0 constat.
