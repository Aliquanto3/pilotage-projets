"""Validateur de l'état courant d'un projet dans la mémoire : `state/<cle_projet>.json` (P1.1).

Schéma fermé, `schema: 1`. Obligatoires : `schema`, `projet` (clé de projet), `maj` (horodatage
UTC), `pc`, `agent`, `tache` (≤ 300), `prochaine_action` (≤ 400). Facultatifs : `branche`
(≤ 255 ou `null`), `blocages` (≤ 5 × ≤ 200), `fichiers_touches` (≤ 20 chemins relatifs POSIX),
`sources_explorees` (≤ 10 × ≤ 200), `refs` (≤ 5 preuves `{type, ref}`). Tout texte libre est
refusé s'il porte un secret probable (`texte.est_secret_probable`) ou un caractère de contrôle.
L'objet validé est l'objet stocké complet ; `CHAMPS_SERVEUR` liste ceux que l'API génère.
"""

from pilotage.noyau import ids
from pilotage.noyau.schemas import _preuve as p

NOM = "memoire_state"
SCHEMA = p.SCHEMA
CHAMPS_SERVEUR = frozenset({"schema", "maj", "pc"})
OBLIGATOIRES = frozenset({"schema", "projet", "maj", "pc", "agent", "tache", "prochaine_action"})
FACULTATIFS = frozenset(
    {"branche", "blocages", "fichiers_touches", "sources_explorees", "refs"}
)
BORNE_TACHE = 300
BORNE_PROCHAINE_ACTION = 400
BORNE_BRANCHE = 255
BORNE_ELEMENT = 200
MAX_BLOCAGES = 5
MAX_FICHIERS = 20
MAX_SOURCES = 10
MAX_REFS = 5


def valider(objet: object) -> None:
    """Lève `ErreurValidation` pour un champ inconnu, manquant ou hors forme."""
    objet = p.objet_ferme(objet, NOM, OBLIGATOIRES, FACULTATIFS)
    p.identifiant(ids.valider_cle_projet, objet["projet"], NOM)
    p.horodatage(objet["maj"], "maj", NOM)
    p.communs(objet, NOM)
    p.texte_libre(objet["tache"], BORNE_TACHE, "tache", NOM)
    p.texte_libre(objet["prochaine_action"], BORNE_PROCHAINE_ACTION, "prochaine_action", NOM)
    if objet.get("branche") is not None:
        p.texte_libre(objet["branche"], BORNE_BRANCHE, "branche", NOM)
    for nom, maximum in (("blocages", MAX_BLOCAGES), ("sources_explorees", MAX_SOURCES)):
        if nom in objet:
            for rang, element in enumerate(p.liste(objet[nom], nom, NOM, 0, maximum)):
                p.texte_libre(element, BORNE_ELEMENT, f"{nom}[{rang}]", NOM)
    if "fichiers_touches" in objet:
        liste = p.liste(objet["fichiers_touches"], "fichiers_touches", NOM, 0, MAX_FICHIERS)
        for rang, element in enumerate(liste):
            p.chemin_relatif(element, f"fichiers_touches[{rang}]", NOM)
    if "refs" in objet:
        p.preuves(objet["refs"], "refs", NOM, 0, MAX_REFS)
