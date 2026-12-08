# Revue P1.3

## Passe 1 (2026-12-08, SHA revu 3e19b6b, CI absente)
- Important · medium · lien ou jonction interne au clone suivi (`_chemin` résolu, `is_symlink()` toujours faux) ; prouvé : jonction `state -> records/_global` fait écrire dans `records/` · corrigé (fe3d069) : chemin résolu comparé au chemin lexical, `ErreurLien` à l'écriture, entrée omise et comptée à la lecture, `record_existe` faux ; tests de jonction.
- Important · medium · `annule >= id` sur l'id entier · corrigé : antérieur = déjà écrit dans le fichier (ajout seul sous verrou), cible revalidée et du même projet.
- Important · medium (Complexité) · `ajouter_history` revalidait tout le fichier à chaque ajout (1,2 s à 5000 entrées) · corrigé : lecture JSON des ids, seule la cible d'`annule` revalidée (0,04 s) ; un id d'une ligne omise reste une collision.
- Nit · low · test du verrou fragile · corrigé (enfant tient 60 s, tué en fin de test).
- Nit · low · exceptions hors `ErreurStockage` · corrigé (`from exc`).
- Nit · low · `_essayer_verrou` avalait tout `OSError` · corrigé (seuls EACCES, EAGAIN, EWOULDBLOCK, EDEADLOCK réessayés).
- Nit · low · liens symboliques non testables sur ce poste · corrigé en partie (jonctions testées sous Windows).
- Décisions signalées : « antérieur » = ordre du fichier (D-P1-9) ; lien ou jonction refusé même interne au clone (conforme à la précision P1.3, `ErreurLien` à connaître de P1.5 et P1.6).

## Passe 2 (2026-12-08, SHA revu fe3d069, CI en cours)
- Vérifié : comparaison résolu/lexical sous Windows (8.3 `UTILIS~1`, lecteur `c:`, `\?\`, `..`, racine `memoire()` jonction) sans faux `ErreurLien` ; jonction pendante → `ErreurLien` / `(None, 1)`.
- Vérifié : `_ids_existants` sans revalidation, pas de contournement (cible revalidée, projet vérifié ; doublons : refus possible, jamais d'acceptation à tort).
- Vérifié : `msvcrt.locking` donne EACCES (13) ici, EDEADLOCK couvert ; aucun processus enfant laissé ; erreurs chaînées.
- Nit · low · `lister_flags` ne comptait pas un flag lien dans `omis` · corrigé (e052e92), test `test_flag_lien_omis_et_compte`.
- Nit · low · fenêtre TOCTOU entre contrôle de lien et ouverture · rejeté (attaquant local déjà en écriture dans le clone, hors modèle de menace).
- Complexité : 0 nouveau constat.
