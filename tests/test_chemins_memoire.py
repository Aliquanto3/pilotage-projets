"""Accesseurs `chemins` de la mémoire (Palier 1, story P1.0)."""

import json
import platform

import pytest

from pilotage import chemins
from pilotage.noyau import ids


def test_accesseurs_sous_la_racine_locale(racine_locale_isolee):
    racine = racine_locale_isolee
    assert chemins.memoire() == racine / "memoire"
    assert chemins.index_memoire() == racine / "memoire-index.sqlite"
    assert chemins.verrou_memoire() == racine / "memoire.lock"
    assert chemins.journal_mcp("2026-12") == racine / "attente" / "journal" / "mcp-2026-12.log"


def test_index_et_verrou_hors_du_clone(racine_locale_isolee):
    clone = chemins.memoire()
    for chemin in (chemins.index_memoire(), chemins.verrou_memoire()):
        assert clone not in chemin.parents
        assert chemin != clone


def test_memoire_personnalisee_suivie_et_index_hors_clone(tmp_path, monkeypatch):
    monkeypatch.delenv(chemins.VARIABLE_RACINE)
    install = tmp_path / "install"
    perso = tmp_path / "ailleurs" / "ma-memoire"
    monkeypatch.setattr(chemins, "chemin_config", lambda: install / "config.json")
    install.mkdir()
    (install / "config.json").write_text(
        json.dumps({"memoire": str(perso), "racine_locale": str(tmp_path / "locale")}),
        encoding="utf-8",
    )
    assert chemins.memoire() == perso
    assert chemins.index_memoire() == tmp_path / "locale" / "memoire-index.sqlite"
    assert chemins.verrou_memoire() == tmp_path / "locale" / "memoire.lock"
    for chemin in (chemins.index_memoire(), chemins.verrou_memoire()):
        assert perso not in chemin.parents


def test_memoire_relative_refusee(tmp_path, monkeypatch):
    monkeypatch.delenv(chemins.VARIABLE_RACINE)
    monkeypatch.setattr(chemins, "chemin_config", lambda: tmp_path / "config.json")
    (tmp_path / "config.json").write_text('{"memoire": "relatif/m"}', encoding="utf-8")
    with pytest.raises(chemins.ErreurConfiguration, match="absolu"):
        chemins.memoire()


@pytest.mark.parametrize("mois", ["2026-13", "2026-00", "x", "", "2026-1", "2026-12\n", "26-12"])
def test_journal_mcp_refuse_un_mois_invalide(mois):
    with pytest.raises(ValueError, match="AAAA-MM"):
        chemins.journal_mcp(mois)


def test_journal_mcp_refuse_un_non_texte():
    with pytest.raises(ValueError):
        chemins.journal_mcp(None)  # type: ignore[arg-type]


def test_depot_memoire_depuis_la_variable(monkeypatch):
    assert chemins.depot_memoire() == "proprio-test/memoire-test"
    monkeypatch.setenv(chemins.VARIABLE_DEPOT_MEMOIRE, "proprio/depot")
    assert chemins.depot_memoire() == "proprio/depot"


@pytest.mark.parametrize("valeur", [None, "", "sans-barre", "a/b/c", "proprio/..", "a/b.git"])
def test_depot_memoire_absent_ou_invalide(monkeypatch, valeur):
    if valeur is None:
        monkeypatch.delenv(chemins.VARIABLE_DEPOT_MEMOIRE)
    else:
        monkeypatch.setenv(chemins.VARIABLE_DEPOT_MEMOIRE, valeur)
    with pytest.raises(chemins.ConfigurationGithubAbsente, match="depot_memoire"):
        chemins.depot_memoire()


def test_depot_memoire_depuis_config_json(tmp_path, monkeypatch):
    monkeypatch.delenv(chemins.VARIABLE_RACINE)
    monkeypatch.setattr(chemins, "chemin_config", lambda: tmp_path / "config.json")
    (tmp_path / "config.json").write_text('{"depot_memoire": "proprio/depot"}', encoding="utf-8")
    assert chemins.depot_memoire() == "proprio/depot"
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    with pytest.raises(chemins.ConfigurationGithubAbsente):
        chemins.depot_memoire()


def test_nom_pc_normalise_computername(monkeypatch):
    monkeypatch.setenv("COMPUTERNAME", "Mon_PC.Local")
    assert chemins.nom_pc() == ids.normaliser_pc("Mon_PC.Local") == "mon-pc-local"


def test_nom_pc_repli_sur_platform_node(monkeypatch):
    monkeypatch.delenv("COMPUTERNAME", raising=False)
    monkeypatch.setattr(platform, "node", lambda: "Hote-Linux.exemple.test")
    assert chemins.nom_pc() == "hote-linux"


@pytest.mark.parametrize("relatif", ["locale", "", "locale/sous/../..", "locale/.."])
def test_memoire_contenant_la_racine_locale_refusee(tmp_path, monkeypatch, relatif):
    monkeypatch.delenv(chemins.VARIABLE_RACINE)
    monkeypatch.setattr(chemins, "chemin_config", lambda: tmp_path / "config.json")
    valeur = str(tmp_path / relatif) if relatif else str(tmp_path)
    (tmp_path / "config.json").write_text(
        json.dumps({"memoire": valeur, "racine_locale": str(tmp_path / "locale")}),
        encoding="utf-8",
    )
    with pytest.raises(chemins.ErreurConfiguration, match="contient la racine locale"):
        chemins.memoire()


def test_memoire_voisine_de_la_racine_locale_acceptee(tmp_path, monkeypatch):
    monkeypatch.delenv(chemins.VARIABLE_RACINE)
    monkeypatch.setattr(chemins, "chemin_config", lambda: tmp_path / "config.json")
    (tmp_path / "config.json").write_text(
        json.dumps({"memoire": str(tmp_path / "locale-memoire"),
                    "racine_locale": str(tmp_path / "locale")}),
        encoding="utf-8",
    )
    assert chemins.memoire() == tmp_path / "locale-memoire"
