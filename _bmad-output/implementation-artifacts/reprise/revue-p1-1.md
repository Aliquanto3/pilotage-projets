# Revue P1.1 — passe 1 (extraite de la branche story/p1-1, fb5155c)


## Revue

### P1.1 — Passe 1 (2026-12-08, SHA revu 41c48a0, CI absente : branche non poussée)
- Nit · medium (second avis) · `texte._JETONS`, `(?:key|token|secret|password)=` sans frontière de mot (`primary_key=id` refusé) · rejeté : conforme à D-P1-1 (« clés `NOM_CLE=valeur` détectées par `est_suspect` », qui détecte ces mêmes sous-chaînes, et sans exiger de valeur) ; fail-closed assumé, test d'alignement ajouté. Décision possible de l'utilisateur si les refus gênent en usage.
- Nit · low (second avis) · lookbehind `(?<![A-Za-z0-9])` : `tokenghp_…` non détecté · rejeté : compromis voulu contre `task-list` ; `est_suspect` couvre l'affichage hors mémoire.
- Nit · low (second avis) · jeton coupé par un saut de ligne dans le corps d'une fiche · rejeté : un jeton coupé n'est plus utilisable tel quel ; les fiches sont curées (pas d'écriture d'agent dans `records/`).
- Nit · low (second avis) · `password: x`, `api-key: x` non détectés · reporté : hors D-P1-1, à rouvrir si la spec élargit les formes.
- Nit · low/medium (second avis) · `valider_cle_projet("x---p")` accepté (projet `-p`) · rejeté : la clé commence toujours par le propriétaire (`[a-z0-9]`), donc ni nom de fichier ni argument `git` ne commence par `-` ; découpe au premier `--` non ambiguë ; `valider_projet` inchangé.
- Nit · low (second avis) · `chemin_relatif` accepte `%2e%2e/x` et les noms réservés Windows · rejeté : `ref` et `fichiers_touches` ne sont jamais ouverts (R12).
- Nit · low (second avis) · tests manquants · corrigé pour `primary_key=` ; les autres cas sont des choix documentés ci-dessus.
- Nit · low (revue) · `texte_libre` refuse Cc mais pas Cf (U+202E, U+200B) dans le texte stocké · reporté à P1.2 : `cadrer_memoire` encadre tout texte rendu ; la détection de secrets voit déjà à travers Cf.
- Complexité : 0 constat (`est_secret_probable` sur 8 Kio adverses < 4 ms).
