"""Validateur d'une clôture d'attente durable `donnees/attentes-closes/<projet>/<id>.json`
(story 10.2, AD-9, AD-10).

`{schema: 1, id, projet, story, depuis}`, fermé. `story` et `depuis` suivent
`faits.valider_cle_attente` (`depuis` null : attente d'origine `sprint`). Aucun texte libre.
"""

from pilotage.noyau import faits, ids
from pilotage.noyau.schemas.erreurs import ErreurValidation

SCHEMA = 1
CHAMPS = frozenset({"schema", "id", "projet", "story", "depuis"})


def valider(objet: object) -> None:
    """Lève `ErreurValidation` pour un champ inconnu ou manquant, un identifiant hors d'AD-9 ou
    une clé d'attente (`story`, `depuis`) invalide."""
    if not isinstance(objet, dict):
        raise ErreurValidation("cloture_attente : un objet est attendu")
    inconnus = sorted(str(c) for c in objet.keys() - CHAMPS)
    if inconnus:
        raise ErreurValidation(f"cloture_attente : champ inconnu : {', '.join(inconnus)}")
    manquants = sorted(CHAMPS - objet.keys())
    if manquants:
        raise ErreurValidation(f"cloture_attente : champ manquant : {', '.join(manquants)}")
    if type(objet["schema"]) is not int or objet["schema"] != SCHEMA:
        raise ErreurValidation(f"cloture_attente : schema {SCHEMA} attendu")
    try:
        ids.valider_id(objet["id"])
        ids.valider_projet(objet["projet"])
        faits.valider_cle_attente(objet["story"], objet["depuis"])
    except (ids.ErreurId, ValueError) as exc:
        raise ErreurValidation(f"cloture_attente : {exc}") from None
