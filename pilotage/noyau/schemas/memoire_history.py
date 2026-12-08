"""Validateur d'une ligne de `history/<cle_projet>.jsonl` dans la mémoire (P1.1).

Schéma fermé, `schema: 1`. Obligatoires : `schema`, `id` (`AAAAMMJJTHHMMSSZ-<8 hex>`), `projet`
(clé de projet), `date` (horodatage UTC), `pc`, `agent`, `type` (`decision`, `jalon`, `piege`,
`abandon`), `titre` (≤ 160), `resume` (≤ 600), `evidence` (1 à 5 preuves). Facultatifs :
`raison` (≤ 400), `annule` (`id` d'une entrée ; son existence est vérifiée en P1.3, hors schéma).
Tout texte libre est refusé s'il porte un secret probable ou un caractère de contrôle.
"""

from pilotage.noyau import ids
from pilotage.noyau.schemas import _preuve as p

NOM = "memoire_history"
SCHEMA = p.SCHEMA
CHAMPS_SERVEUR = frozenset({"schema", "id", "date", "pc"})
OBLIGATOIRES = frozenset(
    {"schema", "id", "projet", "date", "pc", "agent", "type", "titre", "resume", "evidence"}
)
FACULTATIFS = frozenset({"raison", "annule"})
TYPES = frozenset({"decision", "jalon", "piege", "abandon"})
BORNE_TITRE = 160
BORNE_RESUME = 600
BORNE_RAISON = 400
MAX_PREUVES = 5


def valider(objet: object) -> None:
    """Lève `ErreurValidation` pour un champ inconnu, manquant ou hors forme."""
    objet = p.objet_ferme(objet, NOM, OBLIGATOIRES, FACULTATIFS)
    p.identifiant(ids.valider_id, objet["id"], NOM)
    p.identifiant(ids.valider_cle_projet, objet["projet"], NOM)
    p.horodatage(objet["date"], "date", NOM)
    p.communs(objet, NOM)
    p.dans(objet["type"], TYPES, "type", NOM)
    p.texte_libre(objet["titre"], BORNE_TITRE, "titre", NOM)
    p.texte_libre(objet["resume"], BORNE_RESUME, "resume", NOM)
    p.preuves(objet["evidence"], "evidence", NOM, 1, MAX_PREUVES)
    if "raison" in objet:
        p.texte_libre(objet["raison"], BORNE_RAISON, "raison", NOM)
    if "annule" in objet:
        p.identifiant(ids.valider_id, objet["annule"], NOM)
