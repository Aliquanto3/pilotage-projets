"""Schéma `cloture_attente` (story 10.2, C2) : `donnees/attentes-closes/<projet>/<id>.json`."""

import pytest

from pilotage.noyau import schemas
from pilotage.noyau.schemas import ErreurValidation

ID = "20261106T090500Z-0123abcd"


def cloture(**champs):
    objet = {"schema": 1, "id": ID, "projet": "demo", "story": "4.2",
             "depuis": "2026-11-04T05:38+01:00"}
    objet.update(champs)
    return objet


def test_registre_porte_le_schema():
    assert "cloture_attente" in schemas.REGISTRE


def test_clotures_valides():
    schemas.valider("cloture_attente", cloture())
    schemas.valider("cloture_attente", cloture(story="9.12", depuis=None))
    schemas.valider("cloture_attente", cloture(story="run", depuis="2026-11-04T05:38:10-05:00"))


@pytest.mark.parametrize("objet, motif", [
    ([], "un objet est attendu"),
    (cloture(extra=1), "champ inconnu : extra"),
    ({k: v for k, v in cloture().items() if k != "depuis"}, "champ manquant : depuis"),
    ({k: v for k, v in cloture().items() if k != "id"}, "champ manquant : id"),
    (cloture(schema=2), "schema 1 attendu"),
    (cloture(schema=True), "schema 1 attendu"),
    (cloture(id="20261340T090500Z-0123abcd"), "id"),
    (cloture(projet="Demo"), "projet"),
    (cloture(story="4"), "story d'attente invalide"),
    (cloture(story=None), "story d'attente invalide"),
    (cloture(depuis="2026-11-04T05:38"), "depuis d'attente invalide"),
    (cloture(depuis=""), "depuis d'attente invalide"),
    (cloture(depuis="0001-01-01T00:00+05:00"), "depuis d'attente invalide"),
])
def test_clotures_refusees(objet, motif):
    with pytest.raises(ErreurValidation, match=motif):
        schemas.valider("cloture_attente", objet)
