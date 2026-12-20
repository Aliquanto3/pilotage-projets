# Relecture de la spec P2 (`specs/p2-migration-curation-pr.md`)

Relecture indépendante (sous-agent Opus, lecture seule) du 2026-12-20, base `v0.8.1`, contre le
code, la spec P1, `AGENTS.md`, `REVIEW.md` et les décisions D-P1-*. `l.N` = ligne de la spec P2.
Les questions de sécurité et de publication (D-P2-1 à D-P2-16) sont dans
`decisions-a-confirmer.md`. Le Palier 2 attend la recette P1.9.

## 1. Incohérences avec le code

| # | Spec P2 | Code réel | Écart |
|---|---|---|---|
| I1 | l.59, l.96 : `texte.est_suspect` | `noyau/texte.py` `est_secret_probable`, seul filtre de la mémoire (D-P1-1) | Remplacer partout. |
| I2 | l.144 : `schemas/memoire_plan.py`, schéma `memoire_plan_curation` | C2 : nom du module = clé du `REGISTRE` | Module `memoire_plan_curation.py`. |
| I3 | l.55, l.65 : flags passés à `traite`/`rejete` | Flags immuables, créés en exclusif (`stockage.creer_flag`), aucune réécriture | Poser l'exception (D-P2-2) et la sérialisation exacte. |
| I4 | l.53, l.119-121 : `delete` nettoie l'index FTS5 | Index local reconstruit depuis l'arbre de travail, supprime les fichiers disparus | Rien à nettoyer : la fiche disparaît après fusion de la PR puis `memoire sync`. |
| I5 | l.60 : « clone `memoire/` propre sur `main` » | Le clone porte toujours des `state/ history/ flags/` non commités jusqu'au `sync` | Précondition presque toujours fausse. |
| I6 | l.62-71 : bascule du clone partagé sur `curation/...` | Écritures concurrentes d'agents, verrou de 5 s, `verifier_clone` refuse un `sync` hors `main` | Travailler dans un `git worktree` jetable (D-P2-1). |
| I7 | l.27-31 : preuve `fichier` « d'un dépôt cloné » | Preuve `{type, ref}` sans champ dépôt | Déduire le dépôt du scope `<org>--<nom>` ; `_global` non vérifiable. |
| I8 | l.33 : « dépôt inconnu / non cloné » | Aucune correspondance clé de projet → dossier local | Écrire la règle. |
| I9 | l.32 : `git cat-file -e <sha>^{commit}` | `ref` de commit = texte libre | Valider `[0-9a-f]{7,40}` avant l'appel (option injectée sinon). |
| I10 | l.30 : `git log -- <chemin>` | Le chemin peut contenir `*`, `?`, `[` et un suffixe `#L…` | `--literal-pathspecs`, retirer `#L…`. |
| I11 | l.58 : « revalidation `memoire_record` » | `valider_fiche` et `records.lire_fiche` existent | Imposer l'aller-retour sérialisation puis `lire_fiche` avant commit. |
| I12 | l.68 : `gh pr create` | D-P1-12 : `github.com/<proprio>/<nom>` explicite ; `sync_git.controler` existe | `--repo github.com/<depot> --base main --head <branche> --body-file -`. |
| I13 | l.104-108 : compteurs par projet dans le tiroir | Serveur en nom de dossier, mémoire en `<org>--<nom>` | Correspondance à écrire. |
| I14 | l.146 : `serveur/memoire.py` | Homonyme du paquet `pilotage.memoire` | `serveur/etat_memoire.py`. |
| I15 | l.109, l.148 : arête `serveur → memoire` | Absente de `tests/test_imports.py` et `AGENTS.md` | Ajouter `AGENTS.md` aux fichiers touchés. |
| I16 | l.86 : sources `~/.claude/projects/*/memory/` | Aucun accesseur dans `chemins.py` | Nouvel accesseur redirigé par `PILOTAGE_RACINE_LOCALE`. |
| I17 | l.125-128 : jeton `ghp_...` de test | `est_secret_probable` exige `gh[pousr]_` + 30 caractères au moins | Fixture assez long, construit par concaténation. |
| I18 | l.25-35 : `curer --json` rend le texte des flags | Le cadrage n'accepte ni `flags/<id>` ni le `trust` `agent_flag` | Texte d'agent non cadré (D-P2-4). |
| I19 | l.144 : fichiers touchés | Manquent `chemins.py`, `noyau/cadrage.py`, `memoire/stockage.py`, `memoire/sync_git.py`, `AGENTS.md`, `REVIEW.md`, `README.md`, `docs/memoire-mcp.md` | `REVIEW.md` et la doc disent « aucune écriture d'agent dans `records/` », contredit par `curer --appliquer`. |
| I20 | l.152-154 : barrière `CODEOWNERS` | Protection de branche sans doute indisponible sur un dépôt privé en offre gratuite (à vérifier) | La barrière PR n'est qu'une procédure sans la garde de `sync` (D-P2-11). |

## 2. Cas non exprimés ou ambigus

**Fraîcheur** : ordre de gravité à définir (`preuve_absente` > `preuve_modifiee` > `ttl_expire` >
`fiche_invalide` > `depot_non_clone` > `preuve_non_verifiable`) ; constat `fiche_invalide` (sans
texte) ; `deprecated` exclues, `stale` à part ; règle d'expiration reprise de
`empaqueter_contexte`, `aujourd_hui` injectable ; comparaison au `HEAD` local sans `fetch` (le
dire) ; commit absent d'un clone superficiel = « introuvable localement » ; fichier renommé =
`preuve_absente` ; dépôt GitHub renommé = `depot_non_clone` ; `preuve_modifiee` seulement si
commit strictement postérieur à `verified_at` ; preuves `pr`, `issue`, `url` jamais vérifiées ;
borne de temps par appel `git` et plafond de preuves.

**Boucle flag → PR** : worktree créé depuis `origin/main` après `memoire sync` ; plan obsolète
(champ `base`, D-P2-10) ; idempotence (D-P2-9) ; par action, champs interdits ou facultatifs
(`update` sans `schema`/`id`/`scope`/`trust`, sort de `verified_at` ; `verify` : `evidence`
remplacée ou ajoutée ; `create` : `id` dérivé, slug libre exigé ; `delete` : flags qui ciblent la
fiche, lieu du `motif`) ; bornes du plan (taille, nombre d'actions, une action par fiche) ;
contrôle de `gh` avant toute écriture ; reprise après échec entre push et `gh pr create` ;
conflit de PR résolu par un humain, jamais de `--force` (D-P1-11 refusée) ; un seul schéma de
nom de branche (la migration aussi) ; agrégation des flags `cible: null`.

**Migration** : formats sources (mémoire Claude Code avec `MEMORY.md` à ignorer ; format de
`claude-config/memoire/` non décrit) ; règles pour les sources sans frontmatter (titre, slug via
`valider_slug`, preuve D-P2-14, `verified_at`, `ttl_days`, `tags`) ; corps > 8 192 octets,
wikilinks, non UTF-8, chemin absolu → catégorie `ecarte_invalide` ; décodage des noms de dossier
par encodage des dossiers de `racine_github()` (jamais à l'envers), propriétaire par l'URL
`origin` ; grammaire de `--renommage` ; « doublon » défini deux fois, et doublon d'une fiche déjà
présente ; « récent » et « 180 jours » à mesurer explicitement ; mémoires de type `user`
(D-P2-15) ; destination de `--sortie-plan` (D-P2-7).

**Indicateur web** : `records_expires` par le TTL seul, sans `git` ; `state_maj` horodatage
seul ; mémoire absente → `{}` ; aucune réindexation déclenchée par la route.

## 3. Découpage proposé

★ = à risque. Aucune story d'une même vague ne partage un fichier (`memoire/cli.py` en
particulier, C1).

| Vague | Stories | Après |
|---|---|---|
| V0 | P2.0 statut de D-P2-1 à D-P2-16, section « Précisions après relecture » de la spec | P1.9 |
| V1 | P2.1 ★ schéma `memoire_plan_curation` · P2.2 ★ `memoire/fraicheur.py` · P2.3 accesseurs de `chemins.py` · P2.4 ★ cadrage des flags (si D-P2-4) | P2.0 |
| V2 | P2.5 diagnostic `curer` (`curation.py`, `cli.py`) · P2.6 ★ garde de `sync` sur `records/` · P2.7 route `GET /api/memoire` (`serveur/etat_memoire.py`, `routes.py`, `test_imports.py`, `AGENTS.md`) | P2.5 ← P2.1, P2.2, P2.4 |
| V3 | P2.8 ★ `curer --appliquer [--ouvrir-pr]` (préflight, worktree, CRUD, réécriture des flags, commit, push, PR, idempotence) · P2.9 ligne mémoire du tiroir (`web/`) | P2.8 ← P2.3, P2.5, P2.6 ; P2.9 ← P2.7 |
| V4 | P2.10 ★ `migrer` (6 catégories, brouillon de plan) · P2.11 skill `curate-memory` | P2.10 ← P2.8 (même `cli.py`) ; P2.11 ← P2.8 |
| V5 | P2.12 docs et invariants (`docs/memoire-mcp.md`, `REVIEW.md`, `README.md`, `AGENTS.md`) · P2.13 recette humaine (migration réelle, PR, `sync` sur les 2 PC) | V4 |

## 4. Corrections à apporter au texte de la spec

1. `est_suspect` → `est_secret_probable` (l.59, l.96).
2. Module `memoire_plan_curation.py` ; champ `base` et bornes du plan (l.46-56).
3. Champs interdits ou facultatifs par action (l.49-54).
4. Retirer « nettoyage de l'index » et « conforme RGPD » (D-P2-5).
5. Procédure en worktree précédée d'un `memoire sync` ; `gh` et `isPrivate` contrôlés avant toute
   écriture, avant le push et avant `gh pr create` (l.60-71).
6. Un seul schéma de nom de branche, migration comprise (l.63, l.98).
7. Corps de PR en champs fermés ; jamais `gh pr merge`, push sur `main` ni `--force` (l.69-70).
8. Fraîcheur : correspondance clé → clone, constats `preuve_non_verifiable` et `fiche_invalide`,
   `git` sécurisé, comparaison stricte, sans réseau, ordre de gravité (l.25-33).
9. Sortie `--json` cadrée ; `noyau/cadrage.py` dans les fichiers touchés (l.42-44).
10. Migration : décodage par encodage, `--renommage`, « doublon », mesures de date, 6 catégories,
    règles sans frontmatter, bornes de `--sortie-plan`, aucune écriture dans les sources (l.86-100).
11. Indicateur web : `serveur/etat_memoire.py`, clé et correspondance, TTL seul, `AGENTS.md` et
    `test_imports.py` (l.104-109).
12. Critères : « après fusion de la PR puis `memoire sync` » ; « clone partagé resté sur `main` ».
13. Critères à ajouter : plan rejoué refusé ; `base` obsolète refusée ; `gh` absent refusé avant
    écriture ; dépôt non confirmé privé refusé avant push ; `sync` refuse un commit qui touche
    `records/` ; injection dans un flag absente du corps de PR.
14. Jeton de test assez long, par concaténation ; aucun chemin ni nom réel (l.125-128).
15. Fichiers touchés complétés (l.142-148).
16. Barrière PR nuancée (l.152-154).
17. Rappel en tête des invariants P1 maintenus (aucun outil MCP d'écriture de `records/`,
    `context_pack` sans texte de flag, D-P1-11 refusée).

Fichiers critiques : `memoire/sync_git.py`, `memoire/stockage.py`, `memoire/records.py`,
`noyau/schemas/_preuve.py`, `noyau/cadrage.py`.
