"""Skills portables : longueur, frontmatter agentskills.io, MCP puis repli CLI (P1.8)."""

from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
SKILLS = ("resume-context", "handoff")
REPLI = "uv run --project <dépôt> --group outils --no-dev python lancer.py memoire"


@pytest.mark.parametrize("nom", SKILLS)
def test_skill_conforme(nom):
    texte = (RACINE / "skills" / nom / "SKILL.md").read_text(encoding="utf-8")
    lignes = texte.splitlines()
    assert len(lignes) <= 60
    assert lignes[0] == "---"
    fin = lignes.index("---", 1)
    entete = lignes[1:fin]
    assert f"name: {nom}" in entete
    assert any(ligne.startswith("description: ") for ligne in entete)
    assert REPLI in texte
    assert texte.index("memoire_") < texte.index(REPLI)
