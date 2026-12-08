# Revue P1.5

## Passe 1 (2026-12-08, SHA revu 48e7fd6, CI absente)
- Important · medium · verrou tenu pendant tout le `git pull` réseau (jusqu'à 120 s) · corrigé (bd8e7d4) : `ls-remote` + `fetch origin main` hors verrou après `controler` ; sous verrou seulement vérification du clone, commit, `rebase --autostash refs/remotes/origin/main` ; idem en reprise après non-fast-forward ; test `test_verrou_libre_pendant_le_reseau_tenu_pendant_le_rebase`.
- Important · low-medium · `rebase --abort` au démarrage jamais exécuté (HEAD détaché, `verifier_clone` échouait avant) · corrigé : `ConflitSync` explicite, rien n'est abandonné ; test `test_rebase_en_cours_signale_sans_etre_abandonne`.
- Nit · `:(exclude)*.tmp` sensible à la casse · corrigé (`:(exclude,icase)*.tmp`).
- Nit · doublures internes (`depot_de_url` dans un test, `sync_git.tirer`) · corrigé (espion de la frontière `git`).
- Rejetés : doublure de `depot_de_url` dans la fixture `nu` (le dépôt nu tient lieu de github.com) ; commit avant pull (plus sûr) ; durée des tests ; import d'aides depuis `test_memoire_stockage`.
- Pre-existing · `gh repo view` suit `GH_HOST` (D-P1-12) ; même motif dans `sync/depot.py`.
- Pre-existing · `test_memoire_stockage.py::test_concurrence_ids_distincts_rien_perdu_ni_entrelace` instable (1 échec sur 3).
- Complexité : 0 constat.

## Passe 2 (2026-12-08, SHA revu 27d4dc1, CI non attendue)
- Correctifs de la passe 1 tenus : `ls-remote`, `fetch`, `push` hors verrou ; sous verrou seulement `verifier_clone`, commit, `rebase --autostash refs/remotes/origin/main` ; plus aucun `git pull` ; deux syncs concurrentes : push refusé puis reprise, correct. `ConflitSync` sans sortie git brute.
- Nit · rebase en cours détecté après `isPrivate` et fetch · corrigé (bdff113 : `verifier_clone` en lecture seule avant `controler`).
- Nits rejetés : message trompeur si fetch et push concurrents se disputent une ref (sans perte) ; pas de test dédié du refus `isPrivate` avant le fetch de reprise (même fonction) ; vocabulaire « pull » périmé.
- Complexité : 0 constat.
