---
story: "10.1"
titre: Attentes durables lues dans les fichiers de suivi des dépôts
status: review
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
- La clôture manuelle depuis l'appli (décision 4) relève de la story 10.2 (`specs/10-2-cloture-manuelle.md`). La 10.1 reçoit seulement une liste `attentes_closes` (vide tant que la 10.2 n'est pas livrée) et retire les attentes qui y figurent.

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
4. **Clôture manuelle** : bouton « C'est fait », livré par la story 10.2 (`specs/10-2-cloture-manuelle.md`).
5. **Stories `(humaine)`** : attente dès `ready-for-dev`, même sans ligne de journal.
6. **Version** : `v0.10.0` après les stories 10.1 et 10.2. Ensuite, le skill `suivi-depots` ne calcule plus les attentes et renvoie à l'appli.

## Story 10.2 : clôture manuelle
Voir `specs/10-2-cloture-manuelle.md`, qui fait foi. Le stockage n'y est plus une clé de `projets.yaml`, mais un fichier par clôture dans `donnees/attentes-closes/<projet>/`. Une attente d'origine `sprint` a `depuis: null` et la clé `<story>@sprint`.

## Revue

### Passe 1 (2026-12-21, SHA revu fcdd46a, CI absente)
CI de branche pas encore jouée sur ce SHA (consigne de l'orchestrateur : pas de push par le relecteur) ; tests ciblés locaux à la place.
- Important · medium · second avis 1 · corrigé : `tests/test_serveur_etat.py` figeait les clés de `detail` sans `attentes_durables` (test rouge) ; réaligné, et `[]` vérifié pour un instantané sans `attentes`.
- Important · medium · second avis 2 · corrigé : `faits._instant_local` appelait `astimezone()` hors du `try` ; une ligne `0001-01-01` ou `9999-12-31` levait `OSError`/`OverflowError`, et le projet perdait tous ses faits de dépôt (reproduit). Date hors bornes ignorée ; chaque attente produite passe par `valider_cle_attente` avant d'entrer dans l'instantané.
- Important · low · second avis 5 · corrigé : `valider_cle_attente` acceptait un `depuis` à l'an 1 ou 9999 qui débordait une fois ramené en UTC (`OverflowError` au tri de `etat._attentes_durables`, reproduit). Refusé désormais (schéma et noyau).
- Nit · low · second avis 3 · rejeté : une story `(humaine)` citée par le journal suit le journal. Sa dernière ligne décide : attente datée si elle dit « attente humaine », close sinon. L'attente `sprint` n'a pas de date, donc toute ligne de la story est « plus récente » au sens de la règle de clôture. La décision 5 ne vaut que « même sans ligne de journal ». Test ajouté pour le cas « dernière ligne = attente ».
- Nit · low · second avis 4 · corrigé : l'attente durable passait déjà avant `run-bloque` sans session vivante, comme le veut la fiche (« avant À relancer »). Ce n'est pas l'ordre qu'annonçait dev-story. Avec une session vivante et un run bloqué, la carte n'est pas « Tourne » : l'attente durable passe désormais aussi avant `run-bloque`.
- Nit · low · relecteur · corrigé : la clé de colonne « Vous attend » comparait un `depuis` à décalage (`+01:00`) aux `Z` des marqueurs. Le texte est trié tel quel entre projets, d'où un ordre faux de quelques heures. `depuis` est rendu en UTC (`Z`).
- Pre-existing · low · relecteur · noté : `tests/test_scan_cli.py::test_deux_scans_simultanes_un_0_un_3` échoue en local sous Windows (stderr du sous-processus lu en cp1252). C'est sans lien avec la story.
- Pre-existing · low · relecteur · noté : `tests/test_sync_archivage.py::test_verrou_de_session_pris_laisse_au_cycle_suivant` a échoué une fois en local, puis est passé quand il a été rejoué seul (instable, hors périmètre).

### Passe 2 (2026-12-21, SHA revu c956f58, CI verte)
Relecture du seul correctif c956f58 ; origin/main inchangée (76c5d03), pas de rebase.
- Nit · low · relecteur · reporté à la 10.2 : la clé `<story>@<depuis>` garde le décalage du PC qui scanne (`fuseau` absent dans `scan/faits_gh.py`). Elle est stable d'un scan à l'autre sur un même PC, et le passage de la carte en UTC ne la touche pas. Mais deux PC de fuseaux différents (ou une ligne dans l'heure inexistante du passage à l'heure d'été, rendue `03:30+02:00`) donnent deux textes pour le même instant. La 10.2 rend la clôture possible telle quelle ; elle doit comparer les clés par instant (`<story>` + `depuis` ramené en UTC), pas par texte. L'exemple `4.2@2026-11-04T05:38+01:00` de la fiche 10.2 reste une forme valide.
- Nit · low · relecteur · rejeté : run bloqué et session vivante, avec une attente durable, donnent « Vous attend » et pas « Tourne ». Sans attente, ce cas était déjà « À relancer » (run-bloque passe avant Tourne) : la décision 3 (« reste dans Tourne ») ne s'applique qu'à une carte qui serait « Tourne », et « dans tous les autres cas » l'attente passe avant « À relancer ». Test `test_run_bloque_avec_session_vivante_l_attente_durable_passe_avant` conforme.
Vérifié sans constat : bornes an 1 / an 9999 ignorées (journal) et refusées (schéma), dates normales, heure d'été, date seule (minuit local) ; `depuis` de la carte en `…Z` lu par `lireInstant` comme celui des marqueurs, libellé « journal du JJ/MM » tiré du `depuis` local de l'attente ; oracles des tests réalignés en dur, sans dépendance au fuseau du PC.
