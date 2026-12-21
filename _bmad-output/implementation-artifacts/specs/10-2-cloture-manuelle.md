---
story: "10.2"
titre: Clôture manuelle d'une attente durable (« C'est fait »)
status: review
date: 2026-12-21
---

# Story 10.2 : clôture manuelle d'une attente durable

**Besoin.** Une attente durable (story 10.1) ne se clôt que par une ligne plus récente dans le journal du dépôt. Une recette faite mais jamais notée resterait donc toujours dans « Vous attend ». Cette story ajoute un bouton « C'est fait » dans le tiroir, qui clôt l'attente sur tous les PC. **Dépend de la 10.1** (champ `attentes`, liste `attentes_closes`). **Aiguillage :** besoin moyen, multi-couches (noyau, serveur, sync, scan, web) : `dev-story` → `second-avis` → `reviewer` (Opus).

**Remplace** la section « Story 10.2 » de la fiche 10.1 sur un point : le stockage. Ce n'est plus une clé de `projets.yaml`. Ce fichier se modifie par remplacement ciblé de texte, avec contrôle de la valeur attendue (`sync/patch_projets.py`) : une liste qui grandit s'y prête mal, et deux PC qui clôturent en même temps se gêneraient. On suit plutôt le modèle de `deposer_message` : un fichier par clôture, créé seulement s'il est absent.

## Clé d'une attente
`(story, depuis)`, avec les formes de la 10.1. **Précision à la 10.1** : une attente d'origine `sprint` n'a pas de ligne de journal. Son `depuis` vaut `null`, et sa clé s'écrit `<story>@sprint`. La validation de `story` et `depuis` se fait dans une seule fonction pure de `noyau/faits.py`, partagée par la 10.1, l'opération et le nouveau schéma.

## À livrer
1. **Opération** (`noyau/schemas/operation.py`) : verbe `clore_attente`, champs `schema`, `id`, `verbe`, `projet`, `story`, `depuis`. Ni texte libre, ni filtre de secrets nécessaire. Le message d'erreur des verbes est mis à jour.
2. **Schéma** `cloture_attente` (C2, une ligne dans `REGISTRE`) : `{schema: 1, id, projet, story, depuis}`, fichier `donnees/attentes-closes/<projet>/<id>.json`.
3. **Serveur** (`serveur/mutations.py`, `routes.py`) : `POST /api/attentes/clore`, corps fermé `{projet, story, depuis}`, avec `verifier_projet`. L'attente doit figurer dans l'état chargé (`lecture.lire_etat`, `depots[projet].attentes`). Sinon, 400 « Attente inconnue ou déjà close », et rien n'est écrit. Ensuite, `deposer` puis `relance.demander`, comme les deux routes existantes ; réponse 202.
4. **Sync** (`sync/operations.py`) : `_clore(ctx, op, figee)` sur le modèle de `_deposer`. Il crée le fichier s'il est absent ; présent avec un autre contenu : raison `cloture-differente`, jamais d'écrasement. Le chemin s'ajoute à `ctx.relatifs`. `appliquer` aiguille désormais sur trois verbes (le `else` actuel suppose `modifier_projets`). La nouvelle raison va dans `RAISONS` et le catalogue de `noyau/alertes.py`. Les traces et le rejeu restent inchangés.
5. **Lecture** (`scan/donnees.py` ou `scan/lecture.py`) : pour chaque projet, au plus les **200 fichiers les plus récents** par nom (les identifiants se trient par date). Un fichier invalide est ignoré, avec une alerte de lecture, jamais écrite. `assembler_tout` passe `attentes_closes` (ensemble de clés) à `assemblage.assembler_faits`, et le noyau (10.1) retire les attentes closes. Les clôtures déposées mais pas encore synchronisées ne masquent rien.
6. **Web** (`tiroir.js` ou `sections-projet.js`, `operations.js`) : dans la liste des attentes durables du tiroir, un bouton « C'est fait » par attente. Un premier clic affiche « Confirmer » à la même place, et le second envoie la requête. Après le 202 : « Clôture en attente de synchro » (file lue par `GET /api/operations`, comme les réglages), puis l'attente disparaît après la synchro. Pas de bouton sur la carte de l'accueil. Couleurs prises dans la charte seulement.
7. **Docs** : `docs/securite.md` (nouvelle route, champs fermés), `README.md` (le bouton).

## Critères d'acceptation
- **Given** une attente `4.2@2026-11-04T05:38+01:00` dans l'état, **When** on clique « C'est fait » puis « Confirmer », **Then** une opération `clore_attente` est déposée et la réponse est 202.
- **Given** une attente absente de l'état, ou un corps avec un champ en plus, **When** on envoie la requête, **Then** la réponse est 400 et rien n'est écrit.
- **Given** l'opération, **When** `sync` tourne, **Then** `donnees/attentes-closes/<projet>/<id>.json` est créé et commité, et au cycle suivant l'attente n'est plus dans « Vous attend », sur tous les PC.
- **Given** un fichier de même nom au contenu différent, **When** `sync` l'applique, **Then** l'opération est rejetée (`cloture-differente`) et le fichier n'est pas modifié.
- **Given** une attente close, puis une nouvelle ligne d'attente pour la même story, **When** le scan tourne, **Then** la nouvelle attente apparaît (autre `depuis`).
- **Given** une attente d'origine `sprint` close, **When** la story reste `ready-for-dev`, **Then** elle ne réapparaît pas.
- **Given** 250 clôtures pour un projet, **When** l'état est lu, **Then** seules les 200 plus récentes comptent.

## Tests
`tests/test_schemas_operation.py`, `tests/test_schemas_cloture_attente.py` (nouveau), `tests/test_serveur_mutations.py`, `tests/test_sync_operations.py`, `tests/test_scan_donnees.py`, `tests/test_alertes_noyau.py`, `tests/test_web_tiroir.py`, `tests/test_web_serveur.py`, `tests/test_imports.py`, `tests/test_publication.py`. Chercher avec `git grep` les listes de verbes et de routes (`VERBES`, `DEPOTS` d'`app.js`, table de `routes.py`) dans `tests/`, et les réaligner dans le même commit.

## Décisions de cadrage (techniques, consignées sans arbitrage)
- Un fichier par clôture dans `donnees/`, plutôt qu'une clé de `projets.yaml` : aucun conflit entre PC, et l'opération ne fait qu'ajouter.
- Clôture commune à tous les PC : une recette faite l'est partout.
- Rien n'est supprimé par `sync` ; la lecture est bornée à 200 clôtures par projet.
- Confirmation en deux clics à la même place, plutôt qu'une fenêtre.

## Décisions produit (validées par l'utilisateur le 2026-12-21)
1. **Pas d'annulation** dans la 10.2 : une nouvelle ligne de journal rouvre l'attente, et la confirmation en deux clics évite le clic par erreur.
2. **Attentes closes à la main non affichées** dans la 10.2 : le besoin n'est pas établi.

## Réalisation (dev-story)
- **Clé comparée par instant, pas par texte.** `faits.instant_canonique(depuis)` ramène le `depuis`
  en UTC (`AAAA-MM-JJTHH:MM:SSZ`, `sprint` si null) ; `faits.cle_attente` = `<story>@<instant UTC>`
  sert au retrait des attentes closes (noyau), à la lecture des clôtures et à la vérification
  serveur « l'attente figure dans l'état ». La clôture vaut donc pour tous les PC, quel que soit
  leur décalage (fuseau, heure d'été). Le fichier stocké garde le `depuis` tel que reçu (lisible).
- `attentes_closes` est un `{projet: ensemble de clés}` (déjà ainsi dans `assembler_faits`, 10.1).
- Lecture : `scan/donnees.lire_clotures()` (200 plus récentes par nom et par projet, alerte
  `donnees-illisibles` pour un fichier invalide, jamais réécrit) ; appelée par `assembler_tout`.
- Serveur : l'attente est cherchée dans `details[projet].attentes_durables` de `lire_etat`
  (qui ne contient déjà plus les attentes closes et synchronisées) ; `GET /api/operations` rend
  aussi `story` et `depuis` pour afficher « Clôture en attente de synchro ».
- `appliquer` aiguille sur trois verbes ; un verbe inconnu (impossible après validation) est rejeté
  `invalide`.

## Revue

### Passe 1 (2026-12-21, SHA revu f231c82, CI verte)
Rebasée sur origin/main (72f7384, sans code) ; CI verte sur 5b7e0a1 (run 50779998672, suite complète), même arbre de code. Tests ciblés relancés après rebase : 664 verts.
- Nit · low · second avis 1 (`lire_clotures`, `_noms` suit les liens de dossier) · rejeté : même fonction que `lire_autres_pcs` (existant), lecture seule, fichiers liens refusés, schéma et concordance projet/id vérifiés ; `donnees/` est un clone Git.
- Nit · low · second avis 2 (`exists()` puis `ecrire_atomique`) · rejeté : copie exacte de `_deposer` (messages), sous le mutex du cycle, seul écrivain du clone ; `ecrire_atomique` est l'une des deux écritures admises par REVIEW.md, et le contenu présent différent n'est jamais écrasé (testé).
- Nit · low · second avis 3 (`sans_lien` faux → `cloture-differente`) · rejeté : même choix que `message-different`, jamais d'écrasement.
- Nit · low · second avis 4 (deux POST avant synchro → deux fichiers de même clé) · reporté : le web marque « Clôture en attente de synchro » d'après la file ; effet borné (doublon inoffensif, une place du plafond). Refuser côté serveur une clôture déjà en file serait une amélioration.
- Nit · low · second avis 5 (au-delà de 200 clôtures, une attente ancienne réapparaît) · rejeté : conforme à la fiche.
- Nit · low · second avis 6 (oracles) · corrigé pour `test_serveur_mutations` (message exact par cas, plus d'ensemble) ; rejeté pour `test_web_attentes` (oracle exact) et `contenu_cloture` (transformation de la donnée de test, pas la formule du code).
- Nit · low · reviewer · reporté : `POST /api/attentes/clore` assemble l'état deux fois (`verifier_projet` puis `attentes_de_l_etat`, chacun via `lire_etat`) ; coût d'un clic, sans effet sur la justesse.
- Nit · low · reviewer · reporté : tiroir ouvert, `majAttentes` retire les attentes closes mais n'ajoute pas une attente apparue entre-temps (comme en 10.1, sans `maj`), et laisse le titre de section sur une liste vide ; une clôture rejetée par `sync` reste « en attente de synchro » jusqu'à la réouverture du tiroir.
- Vérifié sans constat : corps fermé, jeton et origine communs à toutes les routes POST (tests paramétrés sur `routes.TABLE`), `projet` validé AD-9 et seul segment de chemin dérivé de l'entrée, `id` généré par le serveur ; clé par instant UTC (`+01:00` et `+00:00` → même clé, `depuis` hors bornes refusé) ; listes figées de tests/ et outils/ (VERBES, RAISONS, MODELES, TABLE, DEPOTS, ORDRE_SECTIONS) alignées.
- Complexité : 0 constat (lecture bornée à 200 fichiers par projet).
