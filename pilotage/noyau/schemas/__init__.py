"""Validateurs des schémas JSON : un module par validateur, un registre commun.

Contrat (C2) : chaque story ajoute son module (`etat`, `instantane`, `message`,
`acquittement`, `operation`, `cloture_attente`, `table_dossiers`, `alertes`, `projets`,
`memoire_*`), qui expose `valider(objet: object) -> None` et lève `ErreurValidation` sur un
objet refusé, puis une ligne dans `REGISTRE`, par exemple :

    from pilotage.noyau.schemas import etat
    REGISTRE["etat"] = etat.valider  # ou dans le littéral ci-dessous
"""

from collections.abc import Callable

from pilotage.noyau.schemas import (
    acquittement,
    alertes,
    cloture_attente,
    instantane,
    memoire_flag,
    memoire_history,
    memoire_record,
    memoire_state,
    message,
    operation,
    projets,
    session,
    table_dossiers,
)
from pilotage.noyau.schemas.erreurs import ErreurValidation, SchemaInconnu

Validateur = Callable[[object], None]

REGISTRE: dict[str, Validateur] = {
    "projets": projets.valider,
    "table_dossiers": table_dossiers.valider,
    "instantane": instantane.valider,
    "session": session.valider,
    "alertes": alertes.valider,
    "operation": operation.valider,
    "cloture_attente": cloture_attente.valider,
    "message": message.valider,
    "acquittement": acquittement.valider,
    "memoire_state": memoire_state.valider,
    "memoire_history": memoire_history.valider,
    "memoire_record": memoire_record.valider,
    "memoire_flag": memoire_flag.valider,
}


def valider(nom: str, objet: object) -> None:
    """Valide `objet` avec le validateur `nom` ; lève `SchemaInconnu` si `nom` est absent."""
    try:
        validateur = REGISTRE[nom]
    except KeyError:
        connus = ", ".join(sorted(REGISTRE)) or "aucun"
        raise SchemaInconnu(f"schéma inconnu : {nom!r} (connus : {connus})") from None
    validateur(objet)


__all__ = ["REGISTRE", "ErreurValidation", "SchemaInconnu", "Validateur", "valider"]
