# REVIEW.md

Points que le relecteur (humain ou agent) vérifie sur chaque diff. Consignes d'agent : `AGENTS.md`.

## 1. Invariants non négociables

- Couches : graphe des imports d'`AGENTS.md`, vérifié par `tests/test_imports.py`. `noyau/` pur
  (stdlib, ni E/S ni `subprocess`) ; `hooks/` et `mcp/` en stdlib seule (ni `yaml`, ni `socket`,
  `http`, `urllib`) ; PyYAML réservé à `scan`, `sync`, `serveur`, `memoire`.
- Contrats C1 (sous-commande de `lancer.py` = import tardif de `<couche>/cli.py:main`), C2 (un
  validateur par module dans `noyau/schemas/`, une ligne dans `REGISTRE`), C5 (`cle_dossier`).
- Chemins : seulement par `pilotage/chemins.py` ; écriture par `ecrire_atomique` ou création
  exclusive ; jamais d'écriture hors de `PILOTAGE_RACINE_LOCALE` dans un test.
- Publication : dépôt public, ni donnée personnelle, ni chemin utilisateur, ni coût dans l'arbre
  suivi (`tests/test_publication.py`).
- `subprocess` : toujours avec `options_sans_fenetre()` (`tests/test_sans_fenetre.py`).
- Charte : aucune couleur en dur hors `pilotage/web/charte.css` et `polices.css`.

### Mémoire et MCP (Palier 1)

- Aucune écriture d'agent dans `records/` ; aucun chemin hors de `memoire/` (`..`, absolu, lecteur).
- Secret détecté (`texte.est_secret_probable`, formes de jeton ; jamais `est_suspect` seul) : mutation refusée avant toute écriture (*fail-closed*) ;
  à la lecture, entrée suspecte omise, jamais masquée.
- `evidence` obligatoire sur `history`, `records`, `flags` ; schémas fermés (champ inconnu refusé).
- Tout texte rendu par `context_pack` ou `search` passe par `cadrer_memoire`, nonce frais à chaque
  appel ; texte libre de `flags` jamais dans `context_pack`.
- `lancer.py mcp` : rien d'autre que du JSON-RPC sur `stdout` ; message > 256 Kio refusé ; une
  requête invalide rend une erreur JSON-RPC sans arrêter le serveur ;
  refus métier en `isError: true`, `-32602` seulement pour outil inconnu ou arguments non objet ;
  `mcp/` n'importe jamais `yaml`.
- `memoire sync` : double contrôle `isPrivate` *fail-closed*, `git add` limité à `state/ history/
  flags/`, jamais `-A`.

## 2. Points d'accroche partagés

| Quand on ajoute… | Penser aussi à… |
|---|---|
| un schéma | `REGISTRE` de `noyau/schemas/__init__.py`, ses tests de refus |
| une sous-commande | `lancer.py` (C1), aide, `README.md` |
| une couche ou un import entre couches | `PILOTAGE_AUTORISE`, `TIERS_AUTORISES`, `COUCHES_PAQUETS` de `tests/test_imports.py`, `AGENTS.md` |
| une clé de `config.json` | accesseur dans `chemins.py`, variable de test `PILOTAGE_*` |
| un outil MCP | schéma et dispatch dans `mcp/outils.py`, commande CLI miroir, skills, `docs/memoire-mcp.md` |

## 3. Tests exclus de la boucle rapide

- `tests/test_sync_ps1.py` (sauté en CI) : à jouer en local pour tout diff dans
  `pilotage/installation/` (voir `AGENTS.md`).
- Tests à sous-processus (`lancer.py mcp`, `git`) : quand une garde ou un contrat change,
  `git grep` de la fonction dans `tests/`, jouer ces tests ciblés, réaligner dans le même commit.

## 4. Concurrence et état partagé

- SQLite en `WAL` avec `busy_timeout` ; index jetable, reconstruit sans exception bloquante.
- `flags/` : création exclusive, un fichier par signalement ; `history/` en ajout seul, sous verrou.
- Lecture et écriture de la même donnée sous le même verrou ; écriture atomique (`.tmp` puis
  `os.replace`).

## 5. Hygiène des tests

- Aucun mock de module interne ; on ne double que `git`, `gh`, l'horloge et l'aléatoire.
- `tmp_path` réel ; oracles en dur (bornes, messages, cas de refus), jamais recalculés par la
  formule du code.
