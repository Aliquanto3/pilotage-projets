---
story: "r-gh-telemetrie"
titre: Aucune fenêtre ouverte par la télémétrie de gh
status: review
date: 2026-12-22
---

# Correctif r-gh-telemetrie : aucune fenêtre ouverte par la télémétrie de gh

Source : des terminaux s'ouvrent pendant la synchro (constat du 2026-12-22). `gh` 2.91.0, lancé
avec `CREATE_NO_WINDOW`, se relance parfois détaché (très probablement pour envoyer sa
télémétrie), et le `tzutil.exe` de cette copie ouvre une fenêtre.

## Règle
- Tout appel à `gh` reçoit `chemins.environnement_gh()` : `os.environ` copié à l'appel, avec
  `GH_TELEMETRY="false"`, quel que soit le réglage du poste.

## Critères d'acceptation
1. `executeur_gh` et `sync_git._executeur` passent cet `env`, même si l'environnement portait
   une autre valeur ; les autres variables sont conservées.
2. `os.environ` n'est pas modifié ; `creationflags`, `stdin`, `timeout` inchangés.
