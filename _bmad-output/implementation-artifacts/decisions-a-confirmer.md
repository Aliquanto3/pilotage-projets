# Décisions à confirmer

Questions de sécurité, de protocole ou de publication relevées pendant le run. L'utilisateur valide chaque ligne avant la fusion de la story concernée. Statuts : `proposée`, `validée`, `refusée`.

| Story | Question | Réponse proposée | Statut |
|---|---|---|---|
| 8.3 | Où vivent l'état court et le journal de décisions d'un dépôt ? Dans le dépôt, ils seraient publiés pour un dépôt public. | Hors du dépôt : `attente/` local, poussé vers `donnees/` (privé) comme les notes de reprise ; jamais dans un dépôt public. | proposée |
| P1 · D-P1-1 | Filtre de secrets de la mémoire : `est_suspect` (sous-chaînes) refuse `feat/task-list`, « the bearer ». | Détecteur dédié `texte.est_secret_probable` (formes de jeton : `sk-…{20,}`, `gh[pousr]_…{30,}`, `Bearer\s+\S{16,}`, JWT, `AIza`, `npm_`, `pypi-`, `://user:pass@`) plus `est_suspect` limité aux clés `KEY=`. | validée (2026-12-08) |
| P1 · D-P1-2 | Lots JSON-RPC et versions MCP. | Lots acceptés (`initialize` refusé dans un lot, lot vide → `-32600`, lot de notifications → rien) ; `2024-11-05`, `2025-03-26`, `2025-06-18` renvoyées à l'identique, sinon `2025-03-26`. | validée (2026-12-08) |
| P1 · D-P1-3 | Erreurs de `tools/call`. | `-32602` seulement pour un outil inconnu ou des `arguments` non objet ; tout refus métier en résultat `isError: true`. | validée (2026-12-08) |
| P1 · D-P1-4 | Portée de `memoire_search`. | Par défaut projet courant et `_global` ; toutes clés seulement sur option explicite. | validée (2026-12-08) |
| P1 · D-P1-5 | `agent` déclaré par l'appelant. | Défaut tiré de `clientInfo.name` à `initialize`, ramené à `AGENTS` (`autre` sinon). | validée (2026-12-08) |
| P1 · D-P1-6 | PyYAML dans le chemin du serveur MCP. | Lancement par `uv run --project <dépôt> --group outils --no-dev python lancer.py mcp` ; `mcp/` n'importe jamais `yaml`. | validée (2026-12-08) |
| P1 · D-P1-7 | Schémas d'entrée MCP. | Sous-ensemble minimal (`type`, `properties`, `required`, `enum`, `maxLength`, `items`), ni `$ref`, ni `oneOf`, ni `pattern` ; démarrage rapide (imports tardifs). | validée (2026-12-08) |
