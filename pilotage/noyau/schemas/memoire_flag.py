"""Validateur d'un signalement de la mémoire : `flags/<id>.json` (P1.1).

Schéma fermé, `schema: 1`. Obligatoires : `schema`, `id` (`AAAAMMJJTHHMMSSZ-<8 hex>`), `projet`
(`_global` ou clé de projet), `date` (horodatage UTC), `pc`, `agent`, `kind` (`manque`,
`perime`, `contradiction`, `convention`, `piege`), `detail` (≤ 600), `evidence` (1 à 5 preuves),
`statut` (`ouvert`, `traite`, `rejete`). Facultatifs : `cible` (`<scope>/<slug>` ou `null` ;
existence vérifiée en P1.3), `resolution` (≤ 240). Texte libre : ni secret ni contrôle.
"""

from pilotage.noyau import ids
from pilotage.noyau.schemas import _preuve as p

NOM = "memoire_flag"
SCHEMA = p.SCHEMA
CHAMPS_SERVEUR = frozenset({"schema", "id", "date", "pc"})
OBLIGATOIRES = frozenset(
    {"schema", "id", "projet", "date", "pc", "agent", "kind", "detail", "evidence", "statut"}
)
FACULTATIFS = frozenset({"cible", "resolution"})
KINDS = frozenset({"manque", "perime", "contradiction", "convention", "piege"})
STATUTS = frozenset({"ouvert", "traite", "rejete"})
BORNE_DETAIL = 600
BORNE_RESOLUTION = 240
MAX_PREUVES = 5


def valider(objet: object) -> None:
    """Lève `ErreurValidation` pour un champ inconnu, manquant ou hors forme."""
    objet = p.objet_ferme(objet, NOM, OBLIGATOIRES, FACULTATIFS)
    p.identifiant(ids.valider_id, objet["id"], NOM)
    p.identifiant(ids.valider_cle_projet, objet["projet"], NOM)
    p.horodatage(objet["date"], "date", NOM)
    p.communs(objet, NOM)
    p.dans(objet["kind"], KINDS, "kind", NOM)
    p.texte_libre(objet["detail"], BORNE_DETAIL, "detail", NOM)
    p.preuves(objet["evidence"], "evidence", NOM, 1, MAX_PREUVES)
    p.dans(objet["statut"], STATUTS, "statut", NOM)
    if objet.get("cible") is not None:
        p.ref_fiche(objet["cible"], "cible", NOM)
    if "resolution" in objet:
        p.texte_libre(objet["resolution"], BORNE_RESOLUTION, "resolution", NOM)
