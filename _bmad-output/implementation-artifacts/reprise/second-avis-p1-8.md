# Second avis P1.8 (commit 5898383)

Base à jour (merge-base f139485 = main). Lecture seule.

- high · `docs/memoire-mcp.md:65,83` (config des 5 clients), `skills/resume-context/SKILL.md:14`, `skills/handoff/SKILL.md:16,32` : `uv run --project <dépôt>` ne change pas de répertoire ; `python lancer.py` est résolu dans le cwd du client, donc hors du dépôt le serveur ne démarre pas et le repli CLI échoue. « Depuis n'importe quel dossier » est faux. Hérité de la spec (l. 222, l. 398, D-P1-6). Correctif : `--directory <dépôt>` ou chemin absolu vers `lancer.py`.
- medium · `tests/test_skills.py:13-23` : ne contrôle ni les noms d'outils (`mcp/outils.py`), ni les options CLI, ni la doc ; un renommage passe au vert.
- low · `docs/memoire-mcp.md` (records.base) : affirmation sur les Propriétés d'Obsidian non signalée « à vérifier ».
- Conformes au code : 5 outils et champs requis, enums, couches, options CLI, `inclus`, bornes `max_tokens`, sync sans `records/` ; aucun chemin utilisateur ; skills de 36 et 41 lignes.
