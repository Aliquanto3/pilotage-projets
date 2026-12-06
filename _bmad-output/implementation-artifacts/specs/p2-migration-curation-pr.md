---
palier: "P2"
titre: Migration des mémoires existantes et boucle Knowledge Factory (flag -> PR)
status: draft
date: 2026-12-05
---

# Palier 2 : migration des mémoires existantes et boucle *Knowledge Factory* (`flag -> PR`)

Base : Palier 1 livré et validé en usage réel (CLI + MCP `stdio` sur au moins 2 agents).
Origine : étapes 1–2 du plan du 2026-11-14 (élagage et migration des ~92 fichiers existants de
`claude-config/memoire/` et `~/.claude/projects/*/memory/`) + pattern *Knowledge Factory*
(`flag -> curation batch -> PR`) + contrôle déterministe de fraîcheur (*anti-staleness*, leçon
`Trail-Code`) + opérateur `DELETE` déterministe (*MemRSI*, alignement RGPD).

**Risque :** moyen (manipulation de branches/PR sur le dépôt privé `memoire-agents`, ingestion
d'anciens fichiers pouvant contenir des secrets ou des chemins locaux).

## À livrer

### 1. Audit déterministe de fraîcheur (`pilotage/memoire/fraicheur.py`)

Sans appel LLM, en lecture seule sur `memoire/` et `racine_github/` :

- Pour chaque fichier de `records/<scope>/<slug>.md` :
  - **TTL dépassé** : `verified_at + timedelta(days=ttl_days) < aujourd_hui` → constat `ttl_expire`.
  - **Preuves locales vérifiées** (pour les `evidence` de type `fichier` ou `commit` d'un dépôt
    cloné sous `racine_github/`) :
    - `fichier` inexistant sur disque → constat `preuve_absente`.
    - `fichier` modifié dans Git après `verified_at` (`git log -1 --format=%cs -- <chemin>`, sans
      shell, `options_sans_fenetre()`) → constat `preuve_modifiee` (avec date du dernier commit).
    - `commit` introuvable (`git cat-file -e <sha>^{commit}`) → constat `preuve_absente`.
  - **Dépôt inconnu / non cloné** : signalé `depot_non_clone` (informatif, jamais bloquant).
- Sortie structurée pure (triée par gravité puis `id`) : consommable par `curer` et par la vue web
  optionnelle.

### 2. Exécuteur CRUD déterministe & boucle `flag -> PR` (`pilotage/memoire/curation.py`)

- **Sous-commande `lancer.py memoire curer`** :
  - **Mode diagnostic (défaut)** :
    - Lit tous les `flags/` au statut `ouvert`, les agrège par `(projet, kind, cible)` pour limiter
      la *Review Fatigue*.
    - Ajoute les constats de `fraicheur.py` (`ttl_expire`, `preuve_absente`, `preuve_modifiee`).
    - Rend un rapport Markdown lisible (ou `--json`) sans rien modifier.
  - **Mode application (`--appliquer <plan.json> [--ouvrir-pr]`)** :
    - Valide `<plan.json>` selon le schéma fermé `memoire_plan_curation` (`schema: 1`, enregistré
      dans `noyau/schemas/REGISTRE`) :
      - `actions` : liste d'opérations CRUD typées sur `records/` :
        - `create` (`scope`, `slug`, `frontmatter`, `corps`),
        - `update` (`id`, `frontmatter_patch`, `corps`),
        - `verify` (`id`, `verified_at`, `evidence?` — rafraîchit la date sans réécrire le corps),
        - `deprecate` (`id`, `raison`),
        - `delete` (`id`, `motif` — suppression physique déterministe du fichier + nettoyage de
          l'index FTS5, conforme au besoin RGPD).
      - `flags` : liste `{id, statut: "traite" | "rejete", resolution}` (tout flag référencé doit
        exister et être `ouvert`).
    - **Contrôles *fail-closed* avant toute écriture** :
      - Revalidation complète de chaque `Record` résultant (`memoire_record`), filtre secrets
        (`texte.est_suspect`), interdiction de `[[wikilinks]]`, normalisation `{{RACINE_GITHUB}}`.
      - Vérification que le clone `memoire/` est propre sur `main` et à jour (`isPrivate` vérifié
        avant tout push).
    - **Exécution isolée sur branche** :
      - Crée la branche `curation/AAAA-MM-JJ-<4 hex>` depuis `main` (**jamais** de commit direct
        sur `main`).
      - Applique les opérations CRUD sur `records/` et met à jour les `flags/` concernés.
      - Commite avec un message récapitulant le nombre de créations/mises à jour/suppressions et de
        flags clôturés.
      - Si `--ouvrir-pr` : vérifie `isPrivate`, pousse la branche et appelle `gh pr create` avec un
        corps structuré (liste des flags agrégés, preuves vérifiées, records supprimés/expirés),
        sans contenu secret ; puis remet le clone local sur `main` (pour ne pas bloquer l'usage
        courant).

### 3. Skill portable `skills/curate-memory/SKILL.md`

- Procédure courte (≤ 70 lignes) utilisable depuis n'importe lequel des 5 agents (ou avec un SLM
  local si souhaité) :
  1. Exécute `lancer.py memoire curer --json`.
  2. Regroupe les flags redondants et vérifie les `evidence` suspectes dans les dépôts locaux.
  3. Présente à l'utilisateur une synthèse concise des créations/modifications/suppressions
     proposées et **attend son accord explicite**.
  4. Écrit un `plan.json` temporaire (hors dépôt) et appelle
     `lancer.py memoire curer --appliquer <plan.json> --ouvrir-pr`.

### 4. Outil de migration sélective des mémoires du 14/11 (`pilotage/memoire/migration.py`)

- **Sous-commande `lancer.py memoire migrer --depuis <dossier> [...] [--renommage ancien=nouveau]
  [--sortie-plan <fichier.json>]`** :
  - Lecture seule des anciens dossiers (`claude-config/memoire/` et/ou `~/.claude/projects/*/memory/`).
  - Décode les noms de dossiers encodés par Claude Code (ex. `C--Users-...-Documents-GitHub-<nom>`),
    applique les `--renommage` déclarés, et signale automatiquement les doublons probables (même
    titre ou même dépôt cible après normalisation).
  - Classe chaque fichier source en 4 catégories dans un rapport d'audit :
    - `candidat` (dépôt présent localement, pas de secret, date récente),
    - `doublon` (deux sources pour un même projet renommé),
    - `obsolete` (dépôt absent ou non modifié depuis >180 jours),
    - `ecarte_secret` (contient un motif `texte.est_suspect` — jamais recopié, chemin seul cité).
  - Génère (optionnellement via `--sortie-plan`) un brouillon de `plan.json` ne contenant **que**
    les `candidat`s, à relire/élaguer avant application sur une branche `migration/claude-memoire`
    via `curer --appliquer --ouvrir-pr`. **Jamais d'écriture directe sur `main` ni de suppression
    des sources.**

### 5. Indicateur léger dans l'appli locale (lecture seule, sans éditeur)

- Nouvelle route protégée dans `pilotage/serveur/routes.py` : `GET /api/memoire` (rend uniquement
  des compteurs par projet : `{projet: {flags_ouverts, records_actifs, records_expires,
  state_maj}}`, aucun texte libre).
- Dans le tiroir projet (`pilotage/web/`), affichage discret d'une ligne de statut mémoire (ex.
  `Mémoire : 3 fiches · 1 à revoir · 2 flags ouverts`) si `memoire/` est présent localement.
  Graphe d'imports mis à jour : `serveur → memoire` (lecture seule, via `pilotage.memoire.api`).

## Critères d'acceptation

- **Given** un `Record` dont `verified_at` date de 120 jours (`ttl_days=90`) et un autre dont le
  fichier cité en `evidence` a été supprimé, **When** `lancer.py memoire curer` tourne, **Then**
  les deux sont signalés respectivement `ttl_expire` et `preuve_absente` sans appel réseau ni LLM.
- **Given** 3 `flags` ouverts portant sur le même projet et un `plan.json` valide, **When**
  `lancer.py memoire curer --appliquer plan.json` tourne, **Then** les modifications sont commitées
  sur une nouvelle branche `curation/...`, `main` reste intacte, les 3 flags passent à `traite`, et
  l'index FTS5 reflète l'état après merge (ou lecture de branche).
- **Given** un `plan.json` contenant une action `delete`, **When** il est appliqué, **Then** le
  fichier `.md` est supprimé du dépôt et disparaît de l'index SQLite FTS5.
- **Given** un `plan.json` contenant un secret ou un `[[wikilink]]`, **When** il est soumis à
  `--appliquer`, **Then** toute l'opération est refusée avant la création de la branche (code 1,
  rien modifié).
- **Given** un jeu de test reproduisant `claude-config/memoire/` avec un projet renommé en double
  et un fichier contenant un jeton `ghp_...`, **When** `lancer.py memoire migrer` tourne, **Then**
  le doublon est groupé, le fichier contenant le secret est classé `ecarte_secret` sans que son
  contenu figure dans le plan généré, et aucun fichier source n'est modifié.

## Tests

- `tests/test_memoire_fraicheur.py` : TTL expiré/valide, fichier présent/absent/modifié après
  `verified_at`, commit présent/absent, dépôt non cloné.
- `tests/test_memoire_curation.py` : schéma `memoire_plan_curation`, agrégation des flags, CRUD
  complet (`create`, `update`, `verify`, `deprecate`, `delete`), refus secret/wikilink, branche
  créée + `main` intacte, appel `gh pr create` simulé, contrôle `isPrivate`.
- `tests/test_memoire_migration.py` : décodage dossiers Claude Code, `--renommage`, détection
  doublons, rejet secrets, lecture seule stricte des sources.
- `tests/test_serveur_memoire.py` : route `GET /api/memoire` (401 sans jeton, compteurs exacts,
  absence de texte libre, mémoire absente → objet vide sans erreur).

## Fichiers touchés

- `pilotage/noyau/schemas/memoire_plan.py`, `pilotage/noyau/schemas/__init__.py` ;
- `pilotage/memoire/` (`fraicheur.py`, `curation.py`, `migration.py`, `cli.py`, `api.py`) ;
- `pilotage/serveur/` (`routes.py`, `memoire.py`), `pilotage/web/` (ligne statut mémoire) ;
- `skills/curate-memory/SKILL.md` ;
- `tests/test_imports.py` (`serveur → memoire`), tests ci-dessus.

## Décisions

- **Barrière PR obligatoire sur `memoire-agents`** : même en usage solo, le diff GitHub d'une PR
  est la meilleure barrière anti-poisoning et anti-*auto-gaslighting* (et réutilise exactement le
  modèle gouverné vendable en Grand Compte avec `CODEOWNERS`).
- **Migration en lecture seule via `plan.json`** : empêche d'importer les ~23 fichiers obsolètes et
  doublons du 14/11 dans le nouveau socle.
- **Zéro éditeur dans l'UI web** : l'édition humaine se fait dans VS Code, GitHub PR ou Obsidian
  Core (*Restricted mode*, `Bases`).
