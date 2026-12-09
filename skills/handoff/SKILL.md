---
name: handoff
description: Passer le relais en fin de session ou avant de changer d'agent ou de PC, en déposant l'état, les décisions et les règles durables dans la mémoire partagée. À utiliser sur `/handoff`.
---

# Passer le relais

Écrivez des faits vérifiables, sans secret, jeton ni chemin personnel : une mutation qui en
contient est refusée et rien n'est écrit.

## 1. Mettre à jour l'état (toujours)
- Outil MCP `memoire_state_update` : `projet`, `tache`, `prochaine_action` (obligatoires),
  puis `branche`, `blocages`, `fichiers_touches`, `sources_explorees`, `refs` si utiles.
- Il remplace l'état précédent du projet : reprenez ce qui reste vrai.
- Repli CLI (`<dépôt>` = clone de pilotage-projets) :
  `uv run --directory <dépôt> --group outils --no-dev python lancer.py memoire state <projet> --agent <agent> --tache "…" --prochaine-action "…" [--branche …] [--blocage …] [--fichier …]`

## 2. Consigner une décision ou un piège (si acté)
- `memoire_history_append` : `projet`, `type` (`decision`, `jalon`, `piege`, `abandon`), `titre`,
  `resume`, `evidence` (obligatoire : `[{type, ref}]`, par exemple `commit`, `fichier`, `pr`,
  `test`, `note`), `raison` facultative.
- Pour annuler une entrée passée, renseignez `annule` avec son identifiant.
- Repli CLI : `… lancer.py memoire history <projet> --agent <agent> --type decision --titre "…" --resume "…" --evidence commit:<sha>`

## 3. Signaler une règle durable (si elle mérite d'être curée)
- `memoire_flag` avec `kind` (`convention` pour une règle, `piege`, `manque`, `perime`,
  `contradiction`), `detail`, `evidence`. Un humain décide de la promouvoir en `records/`.
- Repli CLI : `… lancer.py memoire flag <projet> --agent <agent> --kind convention --detail "…" --evidence note:<ref>`

## 4. Changement de PC
Rappelez à l'utilisateur de synchroniser avant de quitter, et de nouveau sur l'autre PC :
`uv run --directory <dépôt> --group outils --no-dev python lancer.py memoire sync`
(`--pull-seul` pour récupérer sans pousser). Ne lancez pas la synchronisation sans son accord.

## Fin
Résumez en trois lignes ce qui a été déposé (état, entrées d'historique, flags).
