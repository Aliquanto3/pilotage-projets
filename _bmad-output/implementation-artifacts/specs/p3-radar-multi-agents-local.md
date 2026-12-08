---
palier: "P3"
titre: Allègement local et radar multi-agents de pilotage-projets
status: draft
date: 2026-12-05
---

# Palier 3 : allègement local et radar multi-agents de `pilotage-projets`

Base : Paliers 0 à 2 livrés, choix réel des agents du quotidien stabilisé.
Origine : passage confirmé à un **usage séquentiel sur 2 PC** (un seul PC actif à la fois),
parallélisme multi-agents sur le même PC, et support futur de **dépôts multi-organisations GitHub**.

**Risque :** moyen à élevé (évolution du schéma `session` en v2, évolution de `config.json` et de
l'UI du tiroir/reprise). Rétrocompatibilité stricte exigée sur la lecture des fichiers `schema: 1`.

## Problèmes traités

1. `pilotage-projets` maintient une machinerie distribuée lourde (synchro 15 min des sessions,
   `declencher_sync` détaché sur chaque hook, appels `gh` en rafale, fraîcheur distante 45 min)
   devenue superflue dès qu'un seul PC est actif à la fois.
2. Le schéma `session` (`schema: 1`) interdit tout champ `agent`, impose un UUID strict et un `pid`
   parent unique, ce qui empêche de suivre Antigravity, Codex, Mistral Vibe ou OpenCode.
3. `noyau/etat.py` réduit un projet à une seule session gagnante et masque les sessions parallèles
   d'autres agents sur le même dépôt/worktree.
4. `serveur/reprise.py` code en dur `claude --resume` / `claude '...'`.
5. `scan/inventaire.py` et `scan/faits_gh.py` sont figés sur un unique `proprietaire_github` et sur
   les seuls fichiers BMAD (`_bmad-output/implementation-artifacts/`).

## À livrer

### 1. Mode « local d'abord » (`mode_sync` dans `config.json`)

- Nouvelle clé facultative dans `config.json` (`pilotage/chemins.py`) :
  - `mode_sync` ∈ `{"local", "multi-pc"}` (défaut `"local"` pour les nouvelles installations ;
    `"multi-pc"` conservé pour compatibilité sans casser les tests existants).
- Comportement en mode `"local"` :
  - Les hooks (`hooks/_commun.declencher_sync`) deviennent sans effet (plus de lancement détaché
    `pythonw` ni de contention Git à chaque début/fin de session).
  - `scan/lecture.lire_etat` lit uniquement les sessions locales (`attente/etat/<projet>/<pc>/`),
    sans lire `donnees/etat/` ni calculer d'alertes « sans nouvelles de PC-X ».
  - `projets.yaml` (chantiers, exclus, pauses, dépendances) peut être lu depuis `chemins.memoire()
    / "projets.yaml"` s'il y existe (repli sur `chemins.donnees() / "projets.yaml"`), ce qui permet
    de n'avoir qu'**un seul dépôt privé** (`memoire-agents`) à synchroniser séquentiellement entre
    tes 2 PC.
  - Cache local optionnel sur les faits `gh` (`scan/faits_gh.py`, TTL par défaut 10 min, contourné
    par `--forcer-gh` ou bouton « Scanner ») pour éviter de consommer les quotas API lors d'appels
    rapprochés.

### 2. Schéma `session` v2 multi-agents (`pilotage/noyau/schemas/session.py`)

- `schema: 1` reste accepté en lecture (rétrocompatibilité) ; `schema: 2` ajoute et assouplit :
  - `agent` (obligatoire en v2) ∈ `{"claude-code", "antigravity", "mistral-vibe", "codex",
    "opencode", "autre"}`.
  - `session` : accepte UUID canonique **ou** identifiant sûr `[a-z0-9][a-z0-9._-]{3,63}` (validé
    sans `..` ni nom réservé Windows).
  - `pid` et `pid_cree` : deviennent **facultatifs (`int | null`, `str | null`)** pour les agents
    IDE/MCP sans relation 1:1 `ppid`.
  - `heartbeat` (ISO UTC, facultatif) : pour une session sans `pid`, elle est considérée `vivante`
    si `statut != "finie"` et `maintenant - max(heartbeat, dernier_tour, debut) < 30 min` (seuil
    configurable, pur dans `noyau/`).
  - `worktree` (relatif normalisé, facultatif) : distingue plusieurs agents travaillant en parallèle
    sur des worktrees séparés du même dépôt.

### 3. Ingestion d'activité découplée des hooks

- **Canal universel (les 5 agents)** :
  - Nouvel outil MCP / CLI sobre optionnel `pilotage_heartbeat(projet, agent, statut, worktree?,
    attente_quoi?)` dans `pilotage/memoire/` / `pilotage/mcp/` (ou déclenché automatiquement par
    `memoire_state_update` lors d'un `/handoff` ou changement d'étape) qui écrit/met à jour un état
    `schema: 2` sous `attente/etat/<projet>/<pc>/<session>.json`.
- **Adaptateur Claude Code rétrogradé en option** :
  - `pilotage/hooks/` continue de fonctionner comme adaptateur optionnel pour Claude Code (écrit
    désormais `schema: 2` avec `agent: "claude-code"`), mais n'est plus requis ni supposé présent
    pour faire tourner le tableau de bord.

### 4. Radar multi-sessions parallèles & alerte collision locale (`pilotage/noyau/etat.py`)

- Chaque carte projet et son `detail` exposent désormais :
  - `sessions_actives` : liste de **toutes** les sessions vivantes ou en attente du projet
    (`{agent, statut, branche, worktree, dernier_tour}`), plus un compteur visible sur la carte dès
    qu'il y a ≥ 2 agents actifs en parallèle.
  - **Détection de collision locale** : si ≥ 2 sessions vivantes (agents différents ou identiques)
    pointent sur le **même dossier (`dossier`) sans `worktree` distinct**, alerte dédiée
    `collision-agents` affichée sur la carte et dans le tiroir.
- **Reprise multi-agents (`pilotage/serveur/reprise.py` + `pilotage/web/reprise.js`)** :
  - `POST /api/reprise` accepte un champ facultatif `agent_cible` ∈ `{"claude-code", "antigravity",
    "codex", "opencode", "mistral-vibe"}` (défaut : agent de la session, sinon `"claude-code"`).
  - Table fermée côté serveur des gabarits de commande sûrs (toujours rendue, jamais exécutée) :
    - `claude-code` : `claude --resume <uuid>` (si même session UUID Claude) ou `claude '<prompt>'`,
    - `codex` / `opencode` / `mistral-vibe` : commande CLI correspondante dans `<dossier>` pointant
      sur `/resume-context` ou le brief,
    - `antigravity` : commande d'ouverture du dossier + consigne `/resume-context` à coller.

### 5. Support multi-organisations GitHub (`proprietaires_github`)

- `config.json` accepte `proprietaires_github` (liste non vide de logins/organisations GitHub
  validés par `est_login_github`) ; `proprietaire_github` reste accepté en lecture comme liste à un
  élément (rétrocompatibilité).
- `scan/inventaire.py` et `scan/faits_gh.py` :
  - Recensent les dépôts dont un remote pointe vers l'un des propriétaires déclarés.
  - Identifiant de projet : nom court `<nom>` pour le propriétaire principal (premier de la liste)
    s'il n'y a pas d'homonyme ; clé qualifiée `<org>--<nom>` pour les autres organisations (ou en
    cas d'homonyme), cohérente avec la clé `<org>--<projet>` de `memoire-agents` (P1).
  - Les faits `gh` interrogent le vrai `<org>/<nom>` du dépôt.

### 6. Suivi d'avancement agnostique (au-delà de BMAD seul)

- `scan/inventaire.py` (adaptateur local) :
  - Lit en priorité `state/<cle_projet>.json` dans `memoire/` (si présent) pour alimenter les
    signaux « travail en cours / bloqué » (`blocages` non vide → `run: "bloque"`, `prochaine_action`
    non vide → `run: "en_cours"`), avec repli sur `_bmad-output/implementation-artifacts/`
    (`sprint-status.yaml`, `run-autonome.md`) pour les dépôts encore pilotés sous BMAD.
  - Prépare l'adoption ultérieure d'OpenSpec, Spec Kit ou EGM sans coupler `pilotage-projets` à un
    seul framework SDLC.

## Critères d'acceptation

- **Given** `mode_sync="local"`, **When** un hook ou `lancer.py appli` tourne, **Then** aucun
  processus `sync` n'est lancé en arrière-plan et l'état affiché provient exclusivement du PC local.
- **Given** une session `claude-code` et une session `antigravity` actives en même temps sur deux
  worktrees d'un même dépôt, **When** l'accueil charge, **Then** la carte affiche les deux agents
  actifs et aucune alerte `collision-agents`.
- **Given** deux agents actifs sur le même dossier sans worktree séparé, **When** l'état est
  calculé, **Then** l'alerte `collision-agents` remonte.
- **Given** `proprietaires_github = ["perso", "orga-client"]` et deux dépôts homonymes `perso/api`
  et `orga-client/api`, **When** `lancer.py scan` tourne, **Then** les deux sont suivis sans
  collision (`api` et `orga-client--api`) et leurs faits `gh` sont lus chacun sur son dépôt réel.
- **Given** une session `schema: 1` (sans champ `agent`), **When** le scan la lit, **Then** elle
  reste valide et traitée comme `agent: "claude-code"` sans alerte.
- **Given** un choix `agent_cible="codex"` ou `"antigravity"` dans le panneau de reprise, **When**
  `POST /api/reprise` répond, **Then** la commande rendue ne contient pas `claude` et cite
  uniquement le dossier résolu validé et `/resume-context` (ou le brief).
- Toute la suite (`pytest`, `ruff`, `test_imports.py`, `test_sans_fenetre.py`,
  `test_publication.py`, tests web Node) reste verte.

## Tests

- `tests/test_schemas_session.py` : v1 rétrocompatible + v2 (`agent`, `session` non-UUID, `pid`
  null, `heartbeat`, `worktree`, refus valeurs invalides).
- `tests/test_etat.py` : `sessions_actives` multiples, détection `collision-agents`, vivacité par
  `heartbeat` sans `pid`.
- `tests/test_inventaire.py` et `tests/test_faits_gh.py` : `proprietaires_github` multi-org +
  homonymes, source d'avancement depuis `memoire/state/` avec repli BMAD.
- `tests/test_serveur_reprise.py` et `tests/test_web_reprise.py` : sélecteur `agent_cible`,
  gabarits par agent, sécurité apostrophes/contrôles préservée.
- `tests/test_hooks_session.py` : `mode_sync="local"` ne déclenche aucun `declencher_sync`.

## Fichiers touchés

- `pilotage/chemins.py` ;
- `pilotage/noyau/` (`ids.py`, `etat.py`, `alertes.py`, `schemas/session.py`) ;
- `pilotage/scan/` (`inventaire.py`, `faits_gh.py`, `sessions.py`, `lecture.py`, `cli.py`) ;
- `pilotage/hooks/` (`_commun.py`, `cycle.py`) ;
- `pilotage/serveur/` (`reprise.py`, `etat.py`) et `pilotage/web/` (`accueil.js`, `reprise.js`,
  `tiroir.js`, `appli.css`) ;
- `pilotage/memoire/` et `pilotage/mcp/` (option `heartbeat` / intégration `projets.yaml`) ;
- `docs/securite.md`, `README.md`, `AGENTS.md` ; tests ci-dessus.

## Décisions

- **Conservation optionnelle de `mode_sync="multi-pc"`** : ne détruit pas le travail déjà testé
  d'epic 3 ; le mode `"local"` devient le chemin principal sobre pour un usage séquentiel sur 2 PC.
- **Un seul dépôt privé en mode local** : permettre à `projets.yaml` de vivre dans `memoire-agents`
  évite d'avoir deux dépôts privés à synchroniser quand tu bascules de PC-1 à PC-2.
- **Pas de détection invasive des processus IDE tiers** : plutôt que de bricoler des heuristiques
  fragiles sur les processus d'Antigravity/Codex/OpenCode/Vibe, la vivacité des sessions sans `pid`
  repose sur un `heartbeat` explicite (MCP/CLI) avec TTL déterministe.
