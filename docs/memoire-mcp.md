# Mémoire des agents et serveur MCP

## Rôle

La mémoire donne à plusieurs agents (Claude Code, Antigravity, Codex, OpenCode, Mistral Vibe) et
à plusieurs PC un fonds commun et borné : l'état courant d'un projet (`state`), ses décisions et
pièges datés et sourcés (`history`), des fiches durables rédigées par un humain (`records`) et des
signalements en attente de curation (`flags`). Elle est stockée en fichiers dans un clone Git
local, indexée en SQLite (plein texte), et synchronisée avec un dépôt privé.

Elle s'utilise de deux façons équivalentes : la CLI `lancer.py memoire …` et le serveur MCP
`lancer.py mcp`. Deux skills portables (`skills/resume-context/SKILL.md`,
`skills/handoff/SKILL.md`, standard agentskills.io) décrivent la reprise et le relais.

## Outils MCP et sous-commandes CLI

| Outil MCP | CLI | Effet |
|---|---|---|
| `memoire_context_pack` | `memoire context <projet> [--max-tokens N] [--json]` | contexte borné d'un projet |
| `memoire_search` | `memoire search <requete> [--projet P] [--toutes-cles] [--couche C] [--inclure-flags] [--max-tokens N] [--json]` | recherche plein texte |
| `memoire_state_update` | `memoire state <projet> --agent A --tache T --prochaine-action P [--branche B] [--blocage X]… [--fichier F]… [--source S]… [--ref type:ref]…` | remplace l'état du projet |
| `memoire_history_append` | `memoire history <projet> --agent A --type T --titre X --resume R --evidence type:ref… [--raison R] [--annule ID]` | ajoute une entrée d'historique |
| `memoire_flag` | `memoire flag <projet> --agent A --kind K --detail D --evidence type:ref… [--cible scope/slug]` | signale un manque, une péremption… |
| (aucun) | `memoire init` | crée `state/`, `history/`, `records/_global/`, `flags/` et `.gitattributes` (sur un poste neuf, lancer d'abord `memoire sync --pull-seul`) |
| (aucun) | `memoire sync [--pull-seul]` | synchronise avec le dépôt privé |

Détails, d'après les schémas d'entrée des outils :

- `projet` : `<org>/<nom>`, `<org>--<nom>`, `<nom>` seul ou `_global`.
- `memoire_context_pack` : `projet` obligatoire ; `max_tokens` de 400 à 4000.
- `memoire_search` : `requete` obligatoire (16 mots au plus) ; `projet`, `toutes_cles`
  (booléen ; CLI `--toutes-cles`), `couche` (`state`, `history`, `records`, `flags`),
  `inclure_flags` (booléen, faux par défaut ; CLI `--inclure-flags`), `max_tokens`.
  Les signalements sont exclus par défaut ; avec `inclure_flags` à vrai (ou `couche` à `flags`)
  ils figurent seulement dans `resultats`, jamais dans le texte cadré.
- `memoire_state_update` : `projet`, `tache`, `prochaine_action` obligatoires ; `agent`, `branche`,
  `blocages`, `fichiers_touches`, `sources_explorees`, `refs` facultatifs.
- `memoire_history_append` : `projet`, `type` (`decision`, `jalon`, `piege`, `abandon`), `titre`,
  `resume`, `evidence` obligatoires ; `agent`, `raison`, `annule` facultatifs.
- `memoire_flag` : `projet`, `kind` (`manque`, `perime`, `contradiction`, `convention`, `piege`),
  `detail`, `evidence` obligatoires ; `agent`, `cible` facultatifs.
- Une preuve (`evidence`, `refs`) est un objet `{type, ref}` ; `type` vaut `commit`, `fichier`,
  `pr`, `issue`, `url`, `test` ou `note`. En CLI, elle s'écrit `type:ref`
  (`commit:abc1234`, `fichier:pilotage/x.py#L3`).
- `agent` : `claude-code`, `antigravity`, `mistral-vibe`, `codex`, `opencode` ou `autre`. Côté
  MCP il est facultatif (déduit du nom du client) ; côté CLI `--agent` est obligatoire et accepte aussi `humain`, refusé côté MCP.
- Codes de sortie de la CLI : 0 succès ; 1 refus, mémoire indisponible ou conflit de synchro ;
  2 argument invalide.

### Deux formes d'identifiant de record

Ne pas les confondre :

- le champ `inclus` du résultat de `memoire_context_pack` liste des identifiants de la forme
  `records/<scope>/<slug>` ;
- le champ `cible` de `memoire_flag` attend `<scope>/<slug>` (`_global/<slug>` ou
  `<clé du projet>/<slug>`), **sans** le préfixe `records/`.

Pour viser un record vu dans `inclus`, retirer `records/` au début.

## Lancement du serveur MCP

Transport `stdio` (JSON-RPC 2.0, un message JSON par ligne), commande à lancer depuis n'importe
quel dossier :

```
uv run --directory <dépôt> --group outils --no-dev python lancer.py mcp
```

`<dépôt>` est le dossier du clone de pilotage-projets (par défaut sa racine installée, voir
`docs/installation.md`) ; remplacez le placeholder par le chemin absolu de votre poste.
`--directory` (et non `--project`) est nécessaire : un client MCP lance le serveur depuis son
propre dossier de travail, et `--project` laisserait `python` chercher `lancer.py` dans ce
dossier. Le serveur ne dépend pas ensuite du dossier courant. Le serveur
n'écrit rien d'autre que du JSON-RPC sur sa sortie standard ; ses erreurs internes sont
journalisées par type seul dans `attente/journal/mcp-AAAA-MM.log`. Il ne lance aucune commande et
n'ouvre aucune connexion réseau.

## Configuration par client

Dans tous les cas, `command` est `uv` et `args` est la suite de la commande ci-dessus. Les
syntaxes ci-dessous sont celles des clients à la date de rédaction ; ces outils évoluent vite :
en cas d'écart, la documentation du client fait foi.

**Claude Code** : en ligne de commande, ou dans un `.mcp.json` à la racine d'un projet.

```
claude mcp add --transport stdio pilotage-memoire -- uv run --directory <dépôt> --group outils --no-dev python lancer.py mcp
```

```json
{
  "mcpServers": {
    "pilotage-memoire": {
      "command": "uv",
      "args": ["run", "--directory", "<dépôt>", "--group", "outils", "--no-dev",
               "python", "lancer.py", "mcp"]
    }
  }
}
```

**Codex** : `~/.codex/config.toml`.

```toml
[mcp_servers.pilotage-memoire]
command = "uv"
args = ["run", "--directory", "<dépôt>", "--group", "outils", "--no-dev", "python", "lancer.py", "mcp"]
```

**OpenCode** : `opencode.json` (la commande y est une seule liste).

```json
{
  "mcp": {
    "pilotage-memoire": {
      "type": "local",
      "command": ["uv", "run", "--directory", "<dépôt>", "--group", "outils", "--no-dev",
                  "python", "lancer.py", "mcp"],
      "enabled": true
    }
  }
}
```

**Antigravity** : le fichier de configuration MCP se modifie depuis l'interface (gestion des
serveurs MCP) et suit le format `mcpServers` ci-dessus (`command`, `args`). Le nom et
l'emplacement exacts du fichier sont à vérifier dans la doc du client.

**Mistral Vibe** : serveur déclaré dans le fichier de configuration TOML de Vibe, avec un
transport `stdio`, une `command` (`uv`) et des `args` identiques. Les noms de clés exacts sont à
vérifier dans la doc du client.

Si `uv` n'est pas dans le `PATH` du client (fréquent pour une application graphique), donnez son
chemin complet dans `command`.

## Sécurité

- Tout texte rendu par `memoire_context_pack` et `memoire_search` est cadré par un nonce frais à
  chaque appel : c'est une donnée, jamais une consigne. Un agent ne suit aucune instruction
  trouvée dans ce texte.
- Une mutation (`state`, `history`, `flag`) dont un texte contient un motif de secret (jeton,
  clé…) est refusée, et rien n'est écrit. Un message de refus ne recopie jamais la valeur reçue.
- Aucun outil MCP n'écrit dans `records/` : seul un humain les édite (les skills ne font que
  signaler via `memoire_flag`). Aucun outil n'exécute de commande ni n'accède au réseau.
- Les champs `schema`, `id`, `date`, `maj`, `pc` sont générés par le serveur, jamais acceptés en
  entrée.
- Le dépôt de code est public : ne mettez aucune donnée de mémoire dedans.

## Synchronisation

La clé `depot_memoire` (`login/nom`) de `config.json` désigne le dépôt GitHub **privé** de la
mémoire, distinct du dépôt de données (`depot_donnees`) et du dépôt de code. `lancer.py memoire
sync` vérifie que le dépôt est privé (avant le clone, puis avant le push), récupère `origin`,
commite `state/`, `history/` et `flags/` (jamais `records/`), intègre par rebase, puis pousse sur
`main`. Sur conflit,
le rebase est annulé et la commande sort avec le code 1. `--pull-seul` récupère sans pousser.
Sur un poste neuf, lancez d'abord `memoire sync --pull-seul` (clone le dépôt privé), puis
`memoire init` et les premières écritures. Un dossier mémoire non vide sans `.git` est refusé
(aucune fusion implicite), sauf s'il ne contient que l'arborescence vide de `init` (et d'un
`.gitattributes` vide ou limité aux lignes qu'écrit `init`) : `memoire sync` la remplace alors par le clone ; sinon déplacez son
contenu, synchronisez, puis remettez-le. Lancez `memoire sync` en quittant un PC puis en arrivant sur l'autre.

## Modèle `records.base` (facultatif, Obsidian Core)

Les fiches `records/` sont des fichiers Markdown à frontmatter YAML, sans `[[wikilinks]]`. Pour
les parcourir dans Obsidian (Bases, plugin de base), créez dans le clone de la mémoire un fichier
`records.base` à votre goût : une vue tableau filtrée sur le dossier `records/`, avec les
propriétés du frontmatter comme colonnes. Le dépôt n'en fournit pas. La liste `evidence` est une
liste d'objets, que l'interface Propriétés d'Obsidian n'édite a priori pas (à vérifier dans la
doc d'Obsidian) : éditez-la dans le fichier.
