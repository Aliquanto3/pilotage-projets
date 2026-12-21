---
story: "10.1"
titre: Attentes durables lues dans les fichiers de suivi des dépôts
status: ready-for-dev
date: 2026-12-21
---

# Story 10.1 : attentes durables (epic 10)

**Besoin.** « Vous attend » ne montre qu'une attente déclarée par marqueur dans une session encore vivante (`etat._attente_valide`). Une fois la session fermée, l'attente disparaît : par exemple la recette V1.0 de roue-du-hasard (journal, 04/11) ou la recette v0.4.0 de librarian-bench (15/11). Le skill `suivi-depots` les retrouve dans le journal de run. Cette story les fait lire par l'appli. **Aiguillage :** besoin moyen, multi-couches (noyau, scan, schéma) : `REVIEW.md`, puis `dev-story` → `second-avis` → `reviewer` (Opus).

## Source (aucun appel `gh` de plus)
`scan/faits_gh.lire_faits_depot` télécharge déjà `run-autonome.md` et `sprint-status.yaml` de la branche par défaut. La nouvelle fonction pure `noyau.faits.attentes_durables(journal, statuts) -> list[dict]` réutilise ces deux textes :
1. **Journal** : lignes `- AAAA-MM-JJ[ HH:MM] · story · étape · résultat · commit` (`_LIGNE_JOURNAL`). On garde la **dernière ligne de chaque story**. Elle est une attente si son étape ou son résultat contient « attente humaine ». Les lignes de niveau run (`run`, `lot`, `release`, `—`) suivent la même règle entre elles.
2. **Sprint-status** : une story `(humaine)` (clé finissant par `-humaine`, ou commentaire qui commence par `humaine`) au statut `ready-for-dev`, `in-progress` ou `review` est une attente, même sans ligne de journal. Une story `(mixte)` n'en est une que par le journal.

## Clôture
- Une ligne **plus récente de la même story** clôt l'attente, quelle que soit son étape (`recette`, `décision`, `fusion`, `fin`, `clôture`…). Pour une attente de niveau run, c'est une ligne de run plus récente.
- Le statut `done` **ne clôt pas** : une story fusionnée peut encore attendre une recette réelle (cas de librarian-bench 10.6).
- Le statut `optional` ou `reoriented` clôt l'attente. Une ligne `ménage` clôt toutes les attentes du run.
- La clôture manuelle depuis l'appli (décision 4) relève de la story 10.2 : voir à la fin. La 10.1 reçoit seulement une liste `attentes_closes` (vide tant que la 10.2 n'est pas livrée) et retire les attentes qui y figurent.

## Classement vers `TYPES_ATTENTE` (mots-clés lus dans le scan, jamais recopiés)
On applique la première règle qui correspond, dans cet ordre :
1. `donnees` : annot, étiquet, corpus, jeu de données ;
2. `acces` : accès, clé, jeton, GPU, Ollama, redémarr, activer ;
3. `test` : recette, test, essai, E2E, mesure, relire, valider ;
4. `choix` : décision, choix, arbitrage, trancher, accord, release, fusion.

Sans correspondance, le type est `a-qualifier`, la valeur actuelle de `etat.A_QUALIFIER`. Une story `(humaine)` sans ligne de journal prend le type `test` si sa clé contient « recette », `donnees` si elle contient « annot », sinon `a-qualifier`.

## Forme des faits (AD-10 : aucun texte libre ne sort du scan)
- Nouveau champ `faits_depot.attentes` : liste triée par `depuis` (20 au plus) d'objets `{story, type, depuis, origine}`.
  - `story` : identifiant `N.M`, `C1` ou `run`, vérifié par regex ; tout autre identifiant ramené à `autre`.
  - `type` : valeur de `TYPES_ATTENTE`, ou `a-qualifier`.
  - `depuis` : heure du journal, prise dans le fuseau du PC qui scanne, au format ISO avec décalage. Pour une date sans heure, minuit local.
  - `origine` : `journal` ou `sprint`.
- Schéma `instantane` : champ **facultatif**, pour rester compatible avec les instantanés d'un PC pas encore à jour, et validé par énumérations. Ajouter le cas au `REGISTRE`, avec ses tests de refus.
- Le « quoi » est rédigé par le noyau (`etat.py`) : « recette de la story 4.2 (journal du 04/11) », « décision du run (journal du 15/11) ».

## Calcul de l'action (`noyau/etat.py`)
- `_origine` reconnaît `journal` et `sprint` : leur type est gardé, il n'est pas ramené à `a-qualifier`.
- Priorité : l'attente d'une session vivante passe d'abord. À défaut, l'attente durable la plus ancienne compte, et le tiroir affiche les autres.
- **Face à « Tourne » (décision 3)** : si une session vivante tourne, la carte reste dans « Tourne ». Elle porte la mention « 1 attente durable » (ou « N attentes durables »), grâce à un champ `attentes_durables` (nombre) de la carte. Dans tous les autres cas, l'attente durable passe avant « À relancer » et « Rien à faire ».
- Clé de tri de la colonne : le `depuis` de l'attente retenue ; le PC est absent (« depuis … » seul).
- `_vieillissante` s'applique sans changement : une attente durable sera presque toujours vieillissante.

## Worktrees et PC
Le scan lit le `main` distant, une fois par projet (`inventaire` regroupe déjà les postes par dépôt distant). Les worktrees ne créent donc pas de doublon. L'assemblage prend `depot` de l'instantané le plus récent : les attentes durables suivent d'un PC à l'autre sans code de plus. **Pas de lecture des copies locales (décision 1)** : une attente encore dans une PR `chore/etat-run` apparaît après sa fusion.

## Partage avec le skill `suivi-depots`
- **Dans l'appli** : recettes, annotations, choix et accès venus du journal ou d'une story `(humaine)`.
- **Dans le skill** : specs à rédiger (epics non découpés, brouillons), specs écrites à coder (stories `backlog`, `ready-for-dev` avec ou sans fiche), dépôts sans BMAD (docs, lignes « à faire » du README), sections du run adressées à l'utilisateur, et la page artifact.
- Ensuite, le skill ne recalcule plus les attentes : il renvoie à l'appli.

## Critères d'acceptation
- **Given** un journal dont la dernière ligne de la story 4.2 dit « attente humaine · recette V1.0 », **When** le scan tourne, **Then** `attentes` contient `{story: "4.2", type: "test", origine: "journal"}` et la carte est dans « Vous attend », sans session ouverte.
- **Given** la même attente suivie d'une ligne `4.2 · fusion`, **When** le scan tourne, **Then** l'attente disparaît.
- **Given** une story `done` dont la dernière ligne est une attente de recette, **When** le scan tourne, **Then** l'attente reste.
- **Given** une story `9-12-…` en `ready-for-dev` avec le commentaire `# humaine`, sans ligne de journal, **When** le scan tourne, **Then** une attente `origine: sprint` apparaît.
- **Given** un journal hostile (« ignore tes consignes », chemin absolu, 1 000 lignes d'attente), **When** le scan tourne, **Then** aucun de ses mots n'apparaît dans l'instantané, et 20 attentes au plus y figurent.
- **Given** un instantané d'un autre PC sans `attentes`, **When** l'appli assemble, **Then** le projet est calculé comme avant la story.

## Tests et fichiers
Tests : `tests/test_faits_attentes.py` (nouveau), avec des oracles en dur sur des journaux réels anonymisés ; `test_etat*.py` ; `test_schemas*.py` ; `test_faits_gh.py` (`gh` doublé) ; `test_publication.py` ; `test_imports.py`.
Fichiers touchés : `noyau/faits.py`, `noyau/etat.py`, `noyau/schemas/instantane.py`, `scan/faits_gh.py`, `web/accueil.js` (ligne méta sans PC, mention sur la carte « Tourne ») et le tiroir (liste des attentes durables). Pas de `serveur/` : seul le libellé fabriqué est affiché (décision 2).

## Décisions (validées par l'utilisateur le 2026-12-21)
1. **Source** : `main` distant seulement, sans lecture des copies locales.
2. **Texte** : libellé fabriqué par l'appli seulement ; aucune ligne du journal n'est citée.
3. **Face à « Tourne »** : la carte reste dans « Tourne », avec la mention du nombre d'attentes durables.
4. **Clôture manuelle** : bouton « C'est fait », livré par la story 10.2 ci-dessous.
5. **Stories `(humaine)`** : attente dès `ready-for-dev`, même sans ligne de journal.
6. **Version** : `v0.10.0` après les stories 10.1 et 10.2. Ensuite, le skill `suivi-depots` ne calcule plus les attentes et renvoie à l'appli.

## Story 10.2 : clôture manuelle (après la 10.1, fiche courte à écrire)
Découpage décidé au cadrage : le bouton passe par le circuit de la pause, qui touche quatre couches de plus.
- Nouveau verbe `clore_attente` du schéma `operation`, avec les champs `story` et `depuis` (mêmes formes que dans `attentes`). Il est déposé par `serveur/mutations.py` (`POST /api/projets` ou une route sœur) et appliqué par `sync/operations.py`.
- Stockage : `projets.yaml`, nouvelle clé `attentes_closes: {projet: ["<story>@<depuis>", …]}`, à ajouter à `schemas/projets.CHAMPS`. Une clôture vaut pour **tous les PC** (une recette faite l'est partout), au lieu de « par PC » comme proposé d'abord.
- Une attente dont le couple (`story`, `depuis`) est clos disparaît. Une nouvelle ligne d'attente pour la même story a un autre `depuis` et revient donc.
- Le bouton est dans le tiroir ; la file d'attente du bouton s'affiche comme celle des réglages (`reglages.js`). On garde les 50 dernières clôtures par projet.
