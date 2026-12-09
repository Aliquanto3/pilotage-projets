"""Skills portables et doc MCP : forme, commande de lancement, outils, options (P1.8)."""

import json
import re
import tomllib
from pathlib import Path

import pytest

from pilotage.mcp.outils import NOMS
from pilotage.memoire.cli import _parser

RACINE = Path(__file__).resolve().parents[1]
SKILLS = ("resume-context", "handoff")
# `--directory`, pas `--project` : un client MCP lance la commande depuis son propre dossier.
LANCEMENT = "uv run --directory <dépôt> --group outils --no-dev python lancer.py"
ARGS_MCP = ["run", "--directory", "<dépôt>", "--group", "outils", "--no-dev",
            "python", "lancer.py", "mcp"]
DOC = RACINE / "docs" / "memoire-mcp.md"
FICHIERS = [DOC, RACINE / "README.md", RACINE / "AGENTS.md",
            *(RACINE / "skills" / nom / "SKILL.md" for nom in SKILLS)]
# Docstring de lancement du serveur : même commande, sans participer au décompte des options.
LANCEURS = [*FICHIERS, RACINE / "pilotage" / "mcp" / "cli.py"]


def _lire(chemin: Path) -> str:
    return chemin.read_text(encoding="utf-8")


@pytest.mark.parametrize("nom", SKILLS)
def test_skill_conforme(nom):
    texte = _lire(RACINE / "skills" / nom / "SKILL.md")
    lignes = texte.splitlines()
    assert len(lignes) <= 60
    assert lignes[0] == "---"
    fin = lignes.index("---", 1)
    entete = lignes[1:fin]
    assert f"name: {nom}" in entete
    assert any(ligne.startswith("description: ") for ligne in entete)
    repli = f"{LANCEMENT} memoire"
    assert repli in texte
    assert texte.index("memoire_") < texte.index(repli)


@pytest.mark.parametrize("chemin", LANCEURS, ids=lambda c: c.name)
def test_commande_de_lancement_unique(chemin):
    texte = _lire(chemin)
    assert '"--project"' not in texte
    for ligne in texte.splitlines():
        if "uv run" in ligne:
            assert "--project" not in ligne, ligne
        if "uv run" in ligne and ("lancer.py mcp" in ligne or "--group outils" in ligne):
            assert LANCEMENT in ligne, ligne


def test_configs_clients_identiques():
    texte = _lire(DOC)
    blocs_json = [json.loads(b) for b in re.findall(r"```json\n(.*?)```", texte, re.S)]
    blocs_toml = [tomllib.loads(b) for b in re.findall(r"```toml\n(.*?)```", texte, re.S)]
    assert len(blocs_json) == 2 and len(blocs_toml) == 1
    claude = blocs_json[0]["mcpServers"]["pilotage-memoire"]
    assert (claude["command"], claude["args"]) == ("uv", ARGS_MCP)
    assert blocs_json[1]["mcp"]["pilotage-memoire"]["command"] == ["uv", *ARGS_MCP]
    codex = blocs_toml[0]["mcp_servers"]["pilotage-memoire"]
    assert (codex["command"], codex["args"]) == ("uv", ARGS_MCP)


def test_doc_cite_chaque_outil_mcp():
    texte = _lire(DOC)
    assert len(NOMS) == 5
    for nom in NOMS:
        assert f"`{nom}`" in texte, nom
    cites = set(re.findall(r"\bmemoire_[a-z_]+\b", "\n".join(_lire(c) for c in FICHIERS)))
    assert cites <= NOMS


def _options_du_parseur() -> dict[str, set[str]]:
    sous = next(a for a in _parser()._actions if a.dest == "action")
    return {nom: {o for action in p._actions for o in action.option_strings}
            for nom, p in sous.choices.items()}


def test_options_cli_citees_existent():
    options = _options_du_parseur()
    vus = 0
    for chemin in FICHIERS:
        for ligne in _lire(chemin).splitlines():
            for m in re.finditer(r"\bmemoire ([a-z]+)\b", ligne):
                if m.group(1) not in options:
                    continue
                suite = re.split(r"\bmemoire [a-z]+\b|\|", ligne[m.end():])[0]
                for option in re.findall(r"(?<![\w-])--[a-z][a-z-]*", suite):
                    assert option in options[m.group(1)], (chemin.name, m.group(1), option)
                    vus += 1
    assert vus >= 30
