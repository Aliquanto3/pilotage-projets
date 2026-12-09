# Revue P1.8

## Passe 1 (5898383 → e000ae4)
- high confirmé et corrigé : `uv run --project <dépôt> … python lancer.py` échoue hors du dépôt (`can't open file …\lancer.py`, essai réel) ; remplacé par `uv run --directory <dépôt> --group outils --no-dev python lancer.py …` dans doc, skills, README, AGENTS.md ; `initialize` + `tools/list` vérifiés de bout en bout depuis un dossier hors dépôt. Écart avec D-P1-6 : spec l. 222-223 et 398, docstring de `pilotage/mcp/cli.py` l. 4 à aligner.
- medium confirmé et corrigé : `tests/test_skills.py` vérifie la commande identique partout, les blocs JSON/TOML parsés, les noms d'outils contre `mcp.outils.NOMS`, les options CLI contre `memoire.cli._parser()`.
- low corrigé : Propriétés d'Obsidian marquées « à vérifier ».
- Nit non corrigé : `uv run python lancer.py memoire …` sans `--group outils` dans README et AGENTS.md (forme déjà utilisée pour `scan` et `sync`).

## Passe 2 (e000ae4 → 42458c3)
- medium corrigé : `uv run --project … python lancer.py memoire …` sans `--group` passait le test ; toute ligne `uv run` + `--project` échoue désormais (mutation vérifiée).
- Nit corrigé : docstring de `pilotage/mcp/cli.py` en `--directory`, ajoutée aux fichiers contrôlés.
- Nit rejeté : `uv run python lancer.py memoire …` sans `--group outils` fonctionne (uv ne retire pas les paquets en trop).
- Pre-existing : AGENTS.md affirme à tort que `uv run` sans `--all-groups` retire PyYAML (essai uv 0.12.23).

## Passe 3 (42458c3)
- Aucun Important ; Nit : faux positif possible si une remise en forme met `uv run` et « (et non `--project`) » sur la même ligne de la doc (échec visible).
