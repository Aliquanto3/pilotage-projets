# Revue — P1.7

## Passe 1 (Opus, 94c98af → eb8b027)
- Important (corrigé) : description de `cible` de `memoire_flag` en `records/<scope>/<slug>` alors que l'API attend `<scope>/<slug>` ; le test d'erreur passait pour une mauvaise raison. Description corrigée, test du message exact, test d'acceptation sur fiche réelle.
- Second avis 1 (low, corrigé dans `outils.py`) : masquage des valeurs reçues dans les messages de refus (`<valeur reçue>`).
- Second avis 2 (Nit, corrigé) : test de la redirection de stdout pendant le service et de sa restauration.
- Second avis 3 (docstring corrigée) : notification invalide → `-32600` à `id: null`, conforme aux exemples JSON-RPC 2.0.
- Second avis 4 (low, corrigé) : `OSError`/`ValueError` à l'écriture → arrêt propre, code 0.
- Second avis 5 : rejeté (D-P1-6).
- Nit reporté à P1.8 : `inclus` de `context_pack` rend `records/<scope>/<slug>`, `cible` attend `<scope>/<slug>` ; à documenter.

## Passe 2 (Opus, eb8b027 → e049cbc)
- Aucun Important ; masquage sans fuite ni exception, `_ecrire` ne cache pas d'erreur de sérialisation (`-32603`), schémas cohérents avec l'API, tests déterministes.
- Nit (corrigé) : le masquage touchait des morceaux de mots ; motif borné par `(?<!\w)…(?!\w)`, test ajouté.
