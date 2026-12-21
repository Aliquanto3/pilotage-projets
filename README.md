# pilotage-projets

Tableau de bord local qui suit les projets d'un dossier `Documents\GitHub` et les sessions
Claude Code menées en parallèle sur plusieurs PC. Pour chaque projet, il dit quoi reprendre :
stable, à stabiliser, en pause, à relancer ou à classer. L'appli s'ouvre dans le navigateur, sur
`127.0.0.1`.

<!-- Capture d'écran : à ajouter ici (données fictives). -->

## Statut

Outil personnel de son auteur, en version 0.10.1, en développement. Il ne tourne que sous Windows
et il est publié sans support : pas de garantie, et les issues ou demandes de fonctionnalité ne
seront pas forcément traitées. Les commandes de ce fichier ont été vérifiées contre le code ; le
parcours d'installation complet sur un PC neuf, avec un autre compte GitHub que celui de l'auteur,
n'a pas été rejoué.

## Comment ça marche

1. Des hooks Claude Code (début et fin de session, prompt, arrêt, compaction, notification)
   écrivent de petits fichiers d'état dans un dossier local (`%LOCALAPPDATA%\pilotage-projets` par défaut).
2. Un scan lit les dépôts git de `Documents\GitHub` (branches, commits récents, informations de
   `gh`).
3. `lancer.py sync` copie ces faits dans un clone local de la branche `donnees` d'un dépôt GitHub
   **privé à vous**, puis pousse. Une tâche planifiée la relance toutes les 15 minutes ; chaque PC
   pousse ses propres fichiers.
4. `lancer.py appli` lit ce clone et affiche l'état de tous vos PC dans une appli web locale.

Le code (ce dépôt) et les données (le dépôt privé) sont deux dépôts séparés.

## Prérequis

- Windows 11 (PowerShell).
- [uv](https://docs.astral.sh/uv/) et Python 3.14 (uv peut l'installer : `uv python install 3.14`).
- git, avec une identité (`git config --global user.name "…"` et
  `git config --global user.email "…"`) : la synchro crée des commits dans le clone de données.
- [GitHub CLI](https://cli.github.com/) `gh`, authentifié (`gh auth login`) : la synchro s'en sert
  pour vérifier que le dépôt de données est privé.
- Un accès HTTPS à GitHub sans invite, par exemple `gh auth setup-git` (gh devient l'assistant
  d'identification de git) : la synchro lance git avec les invites coupées
  (`GIT_TERMINAL_PROMPT=0`, `GCM_INTERACTIVE=never`), donc un clone ou un push qui demanderait
  un mot de passe échoue au lieu d'attendre.
- Claude Code.

## Installation

1. **Dépôt de données.** Sur GitHub, créez un dépôt **privé** (par exemple
   `<votre-login>/pilotage-projets-donnees`) et donnez-lui une branche `donnees` avec au moins un
   commit : la synchro clone cette branche seule et ne la crée pas.
   ```powershell
   gh repo create <votre-login>/pilotage-projets-donnees --private
   git clone https://github.com/<votre-login>/pilotage-projets-donnees.git $env:TEMP\donnees-init
   cd $env:TEMP\donnees-init
   git switch --orphan donnees
   git commit --allow-empty -m "init"
   git push origin donnees
   ```
2. **Le code et son environnement.** Clonez ce dépôt dans `~/.claude/pilotage` (dossier absent ou
   vide : c'est la racine installée par défaut), puis installez les dépendances de l'outil :
   ```powershell
   git clone https://github.com/Aliquanto3/pilotage-projets.git $HOME\.claude\pilotage
   cd $HOME\.claude\pilotage
   uv sync --group outils --no-dev
   ```
3. **Réglages.** Cette commande écrit `~/.claude/pilotage/config.json` et fusionne les hooks dans
   `~/.claude/settings.json` (une copie `settings.json.avant-pilotage-<date>` est gardée, le reste
   du fichier n'est pas touché) :
   ```powershell
   uv run python lancer.py installer-reglages `
     --config "$HOME\.claude\pilotage\config.json" `
     --racine-github "$HOME\Documents\GitHub" `
     --proprietaire <votre-login> `
     --depot-donnees <votre-login>/pilotage-projets-donnees `
     --utilisateur "Votre nom"
   ```
   `--config` et `--racine-github` vont ensemble ; `--proprietaire`, `--depot-donnees` et
   `--utilisateur` ne s'emploient qu'avec `--config`. Sans `--racine`, la racine installée est
   `~/.claude/pilotage` ; sans `--python`, l'interpréteur est `<racine>\.venv\Scripts\python.exe`
   (celui créé par `uv sync` à l'étape 2), sauf si `config.json` en désigne déjà un.
   `--proprietaire` (login GitHub du propriétaire des projets) et `--depot-donnees` (`login/nom`)
   sont facultatifs pour cette commande, qui réussit sans eux (une valeur déjà présente dans
   `config.json` est gardée) ; mais sans ces deux valeurs dans `config.json`, le scan et la
   synchro échouent ensuite avec un message qui demande de relancer l'installation.
   `--utilisateur` (nom affiché) est facultatif. Redémarrez Claude Code pour que les hooks soient pris en compte.
4. **Tâche planifiée.** Le dépôt ne la crée pas : créez-la vous-même, par exemple toutes les
   15 minutes, sans console (`pythonw`) et avec `-I` :
   ```powershell
   $action = New-ScheduledTaskAction `
     -Execute "$HOME\.claude\pilotage\.venv\Scripts\pythonw.exe" `
     -Argument "-I `"$HOME\.claude\pilotage\lancer.py`" sync"
   $declencheur = New-ScheduledTaskTrigger -Once -At (Get-Date) `
     -RepetitionInterval (New-TimeSpan -Minutes 15)
   Register-ScheduledTask -TaskName "pilotage-projets-sync" -Action $action `
     -Trigger $declencheur -Force
   ```
   Cette commande est un exemple, pas rejoué tel quel (`-Force` remplace une tâche du même nom).
5. **Premier tour.**
   ```powershell
   uv run python lancer.py scan    # inventaire de ce PC, rien n'est poussé
   uv run python lancer.py sync    # scan, copie, commit et push vers la branche donnees
   uv run python lancer.py appli   # ouvre l'appli dans le navigateur (127.0.0.1)
   ```
   `scan` et `sync` acceptent `--racine-github` et `--pc` ; `appli` accepte `--port` (47615 par
   défaut) et `--sans-sync`.
6. **Rapport de la semaine.**
   ```powershell
   uv run python lancer.py rapport                     # semaine ISO courante (heure locale)
   uv run python lancer.py rapport --semaine 2026-W46
   ```
   Écrit une page HTML autonome (sans script, sans lien, sans ressource externe) sous
   `%LOCALAPPDATA%\pilotage-projets\rapports\semaine-AAAA-Www.html`, calculée sans modèle à
   partir des seules données de pilotage. Le rapport reste sur ce PC : `sync` ne le copie pas.
   Dans l'appli, le bouton « Rapport de la semaine » de la barre du haut génère la page de la
   semaine en cours et l'ouvre : l'ouverture suit l'application associée aux fichiers `.html`
   (ou la variable d'environnement `BROWSER`, si elle est posée). Si rien ne s'ouvre, la page est
   quand même écrite à l'emplacement ci-dessus.

   **« C'est fait » (attentes durables).** Dans le tiroir d'un projet, la section « Attentes
   durables » liste ce qui vous attend (recette, choix, accès). Un bouton « C'est fait » par
   attente, puis « Confirmer » à la même place : l'attente est close sur tous vos PC après la
   prochaine synchro (« Clôture en attente de synchro » en attendant). Il n'y a pas d'annulation :
   une nouvelle ligne d'attente dans le journal du projet rouvre la question. Chaque clôture est
   un petit fichier `donnees/attentes-closes/<projet>/<id>.json`, jamais supprimé par `sync`.

7. **Mémoire des agents.** Sur un poste neuf, récupérez d'abord le dépôt privé, avant `init` et
   toute écriture. Depuis le dépôt de développement, ajoutez le groupe de dépendances `outils` aux
   commandes (option `--group` de `uv run`) pour disposer de PyYAML.
   ```powershell
   uv run python lancer.py memoire sync --pull-seul   # poste neuf : clone le dépôt privé
   uv run python lancer.py memoire init
   uv run python lancer.py memoire state proprio/projet --agent claude-code --tache "..." --prochaine-action "..."
   uv run python lancer.py memoire history proprio/projet --agent claude-code --type decision --titre "..." --resume "..." --evidence commit:abc1234
   uv run python lancer.py memoire flag proprio/projet --agent claude-code --kind manque --detail "..." --evidence note:ref
   uv run python lancer.py memoire context proprio/projet [--max-tokens 1500] [--json]
   uv run python lancer.py memoire search "mémoire" [--projet proprio/projet] [--couche records] [--toutes-cles] [--json]
   uv run python lancer.py memoire sync [--pull-seul]   # dépôt privé `depot_memoire`
   uv run --directory <dépôt> --group outils --no-dev python lancer.py mcp   # serveur MCP stdio (5 outils memoire_*)
   ```
   `--max-tokens` : de 400 à 4000. Une mutation qui porte un secret, ou une `history` sans
   `--evidence`, est refusée (code non nul) avant toute écriture. Codes : 0 succès, 1 refus,
   verrou ou conflit de synchronisation, 2 argument invalide.

   Le serveur MCP (`lancer.py mcp`) expose les mêmes opérations aux agents (Claude Code,
   Antigravity, Codex, OpenCode, Mistral Vibe). Configuration par client, sécurité et synchro :
   `docs/memoire-mcp.md`. Skills portables de reprise et de relais : `skills/resume-context/` et
   `skills/handoff/`.

L'auteur publie le runtime vers un dépôt de configuration privé et le restaure sur chaque PC avec
un script qui n'est pas dans ce dépôt. C'est sa façon de faire, pas la seule : voir
`docs/installation.md`.

## Ce qui est poussé, ce qui ne l'est jamais

Ce qui part vers la branche `donnees` du dépôt privé :

- des métadonnées : nom du projet, nom du PC, identifiant de session, dossier relatif, branche
  git, horodatages, statut ; l'inventaire des projets (compteurs et faits `git`/`gh`) ;
- deux textes libres tirés de la session : le texte court d'une attente (question posée,
  permission demandée ; 200 caractères au plus) et la **note de reprise** (300 caractères au
  plus), que Claude (le modèle) rédige dans son dernier message pour dire où reprendre, et qui
  peut donc citer le contenu de la session ;
- les messages que vous déposez vous-même depuis l'appli (2 048 octets au plus).

Ces textes passent par un filtre de motifs de secrets (`pilotage/noyau/texte.py`) : la racine
`Documents\GitHub` est remplacée par `{{RACINE_GITHUB}}`, une note ou une attente qui contient un
motif (`ghp_`, `sk-`, `Bearer`, `TOKEN=`…) n'est pas transmise, un message qui en contient un est
refusé. Ce filtre vise la fuite accidentelle d'un jeton, pas le reste du contenu : relisez ce que
Claude écrit dans ses notes de reprise si vos sessions touchent des données sensibles.

Ce qui n'est jamais poussé : les rapports de la semaine (`lancer.py rapport`, écrits sous
`%LOCALAPPDATA%\pilotage-projets\rapports\`) ; le texte de vos prompts (les hooks ne gardent
que la date du dernier). La synchro refuse de pousser si `gh` ne confirme pas que le dépôt de données est privé,
avant le clone et de nouveau avant le push.

Écrit seulement en local, jamais copié vers le dépôt de données, et seulement si vous le lancez à
la main : `outils/extraire_jeu.py` copie des fins de tour tirées des transcriptions (le dernier
message de l'utilisateur compris, passé par le même filtre) sous
`%LOCALAPPDATA%\pilotage-projets\jeu-etiquete\` ; la capture de payloads de
`docs/capture-payloads.md`, faite hors de l'outil, a gardé des payloads bruts sous
`%LOCALAPPDATA%\pilotage-projets\capture\`. Détail et limites : `docs/securite.md`.

## Couper et rallumer les hooks
Les hooks de session vérifient d'abord le fichier `~/.claude/pilotage/desactive` : s'il existe,
ils sortent aussitôt (code 0), sans rien lire ni écrire.

- Couper (PowerShell) : `New-Item -ItemType File "$HOME\.claude\pilotage\desactive"`
- Rallumer : `Remove-Item "$HOME\.claude\pilotage\desactive"`

Sous `PILOTAGE_RACINE_LOCALE` (tests), le fichier est `<racine>\installation\desactive`.
Les erreurs des hooks vont dans `attente\journal\hooks-AAAA-MM.log` (événement et type d'erreur).

## Limites connues

- Windows seulement (chemins, tâche planifiée, mutex, `pythonw`).
- Python 3.14 exact (`requires-python = ">=3.14,<3.15"`).
- Un dépôt de données privé est nécessaire à la synchro entre PC.
- Pas de script d'installation ni de désinstallation : les étapes ci-dessus sont manuelles.
- Les noms locaux `%LOCALAPPDATA%\pilotage-projets` et `~/.claude/pilotage` sont fixes.
- Les formats des hooks de Claude Code évoluent : une mise à jour de Claude Code peut casser la
  capture (voir `docs/capture-payloads.md`).

## Développement

```powershell
uv sync --all-groups
uv run ruff check .
uv run --all-groups pytest -q --tb=short
```

Les tests redirigent toutes leurs écritures sous un dossier temporaire (`PILOTAGE_RACINE_LOCALE`) :
ils n'écrivent ni dans `~/.claude/` ni dans `%LOCALAPPDATA%`. Les consignes pour Claude Code sont
dans `CLAUDE.md`.

## Licence

Code sous licence Apache-2.0 (fichier `LICENSE`). Les polices embarquées dans
`pilotage/web/polices/` (Atkinson Hyperlegible, JetBrains Mono, Sora) sont sous licence SIL
OFL 1.1 ; leurs textes sont dans `pilotage/web/polices/OFL-*.txt`.
