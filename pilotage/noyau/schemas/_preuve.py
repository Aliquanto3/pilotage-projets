"""Briques communes aux quatre schémas de la mémoire (`memoire_*`), dont la preuve `{type, ref}`.

Module privé : il n'est pas dans `REGISTRE`. Chaque fonction reçoit le nom du schéma appelant
(`schema`) pour préfixer le message, et lève `ErreurValidation`. Aucun message ne recopie la
valeur refusée (elle peut porter un secret).

Texte libre (`texte_libre`) : chaîne non vide hors blancs, bornée en points de code, sans
caractère de contrôle (Cc, sauf `\\n`, `\\r`, `\\t` quand `lignes=True`) ni substitut UTF-16
isolé, sans forme de jeton (`texte.est_secret_probable`, D-P1-1), sans chemin absolu Windows
(`X:\\`, `X:/`) ni UNC (`\\\\hôte`) : la racine GitHub est écrite `{{RACINE_GITHUB}}`.
"""

import re
from datetime import datetime

from pilotage.noyau import ids, texte
from pilotage.noyau.schemas.erreurs import ErreurValidation

SCHEMA = 1
AGENTS = frozenset(
    {"claude-code", "antigravity", "mistral-vibe", "codex", "opencode", "humain", "autre"}
)
# Champs générés par le serveur, jamais acceptés en entrée d'une mutation (R6 ; refus en P1.6).
CHAMPS_SERVEUR = frozenset({"schema", "id", "date", "maj", "pc"})
TYPES_PREUVE = frozenset({"commit", "fichier", "pr", "issue", "url", "test", "note"})
BORNE_REF = 240
BORNE_CHEMIN = 240
_HORODATAGE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_ABSOLU_WINDOWS = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]|\\\\")
_LIGNES = re.compile(r"#L[1-9][0-9]{0,6}(?:-L[1-9][0-9]{0,6})?")
_CONTROLES_LIGNES = frozenset("\n\r\t")


def refus(schema: str, message: str) -> ErreurValidation:
    return ErreurValidation(f"{schema} : {message}")


def objet_ferme(
    objet: object, schema: str, obligatoires: frozenset[str], facultatifs: frozenset[str]
) -> dict:
    """Objet, sans champ inconnu ni champ obligatoire manquant, `schema` à 1."""
    if not isinstance(objet, dict):
        raise refus(schema, "un objet est attendu")
    inconnus = sorted(str(c) for c in objet.keys() - obligatoires - facultatifs)
    if inconnus:
        raise refus(schema, f"champ inconnu : {', '.join(inconnus)}")
    manquants = sorted(obligatoires - objet.keys())
    if manquants:
        raise refus(schema, f"champ manquant : {', '.join(manquants)}")
    if "schema" in objet and (type(objet["schema"]) is not int or objet["schema"] != SCHEMA):
        raise refus(schema, f"schema {SCHEMA} attendu")
    return objet


def texte_libre(valeur: object, borne: int, nom: str, schema: str, *, lignes: bool = False) -> str:
    if not isinstance(valeur, str) or not valeur.strip():
        raise refus(schema, f"{nom} : chaîne non vide attendue")
    if len(valeur) > borne:
        raise refus(schema, f"{nom} : {len(valeur)} caractères, {borne} au plus")
    for c in valeur:
        code = ord(c)
        if 0xD800 <= code <= 0xDFFF:
            raise refus(schema, f"{nom} : substitut UTF-16 isolé")
        if (code < 0x20 or 0x7F <= code <= 0x9F) and not (lignes and c in _CONTROLES_LIGNES):
            raise refus(schema, f"{nom} : caractère de contrôle")
    if texte.est_secret_probable(valeur):
        raise refus(schema, f"{nom} : secret probable, refusé")
    if _ABSOLU_WINDOWS.search(valeur):
        raise refus(schema, f"{nom} : chemin absolu (écrire {texte.RACINE_GITHUB})")
    return valeur


def liste(valeur: object, nom: str, schema: str, minimum: int, maximum: int) -> list:
    if not isinstance(valeur, list) or not minimum <= len(valeur) <= maximum:
        raise refus(schema, f"{nom} : liste de {minimum} à {maximum} éléments attendue")
    return valeur


def chemin_relatif(valeur: object, nom: str, schema: str) -> str:
    """Chemin relatif POSIX ≤ 240 : ni `\\`, ni `:` (lecteur), ni absolu, ni segment vide, `.`
    ou `..`. Jamais ouvert (R12)."""
    if not isinstance(valeur, str) or not valeur or len(valeur) > BORNE_CHEMIN:
        raise refus(schema, f"{nom} : chemin relatif de 1 à {BORNE_CHEMIN} caractères attendu")
    if (
        any(c in valeur for c in ("\\", ":"))
        or any(s in ("", ".", "..") for s in valeur.split("/"))
    ):
        raise refus(schema, f"{nom} : chemin relatif POSIX attendu (ni absolu, ni lecteur, ni ..)")
    return texte_libre(valeur, BORNE_CHEMIN, nom, schema)


def preuve(valeur: object, nom: str, schema: str) -> None:
    """Preuve `{type, ref}` : `type` fermé, `ref` texte ≤ 240 ; pour `fichier`, chemin relatif
    POSIX, suivi au plus de `#L<n>` ou `#L<n>-L<m>`."""
    if not isinstance(valeur, dict) or valeur.keys() != {"type", "ref"}:
        raise refus(schema, f"{nom} : preuve {{type, ref}} attendue")
    if not isinstance(valeur["type"], str) or valeur["type"] not in TYPES_PREUVE:
        raise refus(schema, f"{nom}.type : {', '.join(sorted(TYPES_PREUVE))} attendu")
    ref = texte_libre(valeur["ref"], BORNE_REF, f"{nom}.ref", schema)
    if valeur["type"] == "fichier":
        chemin, diese, lignes = ref.partition("#")
        if diese and not _LIGNES.fullmatch(diese + lignes):
            raise refus(schema, f"{nom}.ref : suffixe #L<n> ou #L<n>-L<m> attendu")
        chemin_relatif(chemin, f"{nom}.ref", schema)


def preuves(valeur: object, nom: str, schema: str, minimum: int, maximum: int) -> None:
    for rang, element in enumerate(liste(valeur, nom, schema, minimum, maximum)):
        preuve(element, f"{nom}[{rang}]", schema)


def horodatage(valeur: object, nom: str, schema: str) -> None:
    if isinstance(valeur, str) and _HORODATAGE.fullmatch(valeur):
        try:
            datetime.strptime(valeur, "%Y-%m-%dT%H:%M:%SZ")
            return
        except ValueError:
            pass
    raise refus(schema, f"{nom} : horodatage AAAA-MM-JJTHH:MM:SSZ attendu")


def date_iso(valeur: object, nom: str, schema: str) -> None:
    if isinstance(valeur, str) and _DATE.fullmatch(valeur):
        try:
            datetime.strptime(valeur, "%Y-%m-%d")
            return
        except ValueError:
            pass
    raise refus(schema, f"{nom} : date AAAA-MM-JJ attendue")


def agent(valeur: object, schema: str) -> None:
    if not isinstance(valeur, str) or valeur not in AGENTS:
        raise refus(schema, f"agent : {', '.join(sorted(AGENTS))} attendu")


def dans(valeur: object, permis: frozenset[str], nom: str, schema: str) -> None:
    if not isinstance(valeur, str) or valeur not in permis:
        raise refus(schema, f"{nom} : {', '.join(sorted(permis))} attendu")


def identifiant(fonction, valeur: object, schema: str) -> str:
    """Applique un validateur de `ids` et traduit `ErreurId` en `ErreurValidation`."""
    try:
        return fonction(valeur)
    except ids.ErreurId as exc:
        raise refus(schema, str(exc)) from None


def ref_fiche(valeur: object, nom: str, schema: str) -> tuple[str, str]:
    """`<scope>/<slug>` : scope `_global` ou clé de projet, slug de fiche."""
    if not isinstance(valeur, str) or valeur.count("/") != 1:
        raise refus(schema, f"{nom} : <scope>/<slug> attendu")
    scope, slug = valeur.split("/")
    return identifiant(ids.valider_cle_projet, scope, schema), identifiant(
        ids.valider_slug, slug, schema
    )


def communs(objet: dict, schema: str) -> None:
    """`pc` et `agent` (state, history, flag ; absents des records)."""
    identifiant(ids.valider_pc, objet["pc"], schema)
    agent(objet["agent"], schema)
