"""Lecture des fiches curées `records/<scope>/<slug>.md` (P1.4), seule lecture de `records/`.

API publique :
- `chemin_sur(*segments) -> Path | None` : chemin lexical sous `chemins.memoire()`, ou `None` si un
  lien symbolique ou une jonction se trouve sur le chemin (même discipline que `stockage`) ;
- `lire_fiche(chemin, scope, slug) -> (record | None, raison)` : `raison` vaut `""` si la fiche est
  valide, `"secret"` si elle est refusée et que son texte contient un jeton, `"invalide"` sinon
  (illisible, frontmatter absent ou mal formé, schéma refusé, `id` différent de `<scope>/<slug>`) ;
- `lire_records(cle_projet) -> Lecture` : fiches valides du scope `cle_projet` (`_global` compris),
  triées par nom de fichier ; `omis` compte les fichiers ignorés. P1.6 l'appelle pour le projet puis
  pour `_global`, et passe le résultat à `noyau.memoire.empaqueter_contexte`.

Un record rendu est le frontmatter désérialisé (`verified_at` en chaîne ISO) plus la clé `corps`.
Aucune écriture : les agents n'écrivent jamais dans `records/`.
"""

import os
from datetime import date
from pathlib import Path

import yaml

from pilotage import chemins
from pilotage.memoire.stockage import Lecture
from pilotage.noyau import ids
from pilotage.noyau import texte as noyau_texte
from pilotage.noyau.memoire import ErreurFrontmatter, parser_frontmatter
from pilotage.noyau.schemas import memoire_record
from pilotage.noyau.schemas.erreurs import ErreurValidation

BORNE_FICHE_OCTETS = 65536  # fiche plus grosse : illisible (frontmatter + corps de 8 Kio au plus)


def chemin_sur(*segments: str) -> Path | None:
    """Chemin lexical sous `chemins.memoire()` ; `None` si un lien ou une jonction s'y trouve."""
    racine = chemins.memoire()
    try:
        resolu = chemins.joindre_sous(racine, *segments)
        lexical = chemins.sans_prefixe_etendu(Path(racine).resolve()) / ids.joindre(*segments)
    except ids.ErreurId:
        return None
    if os.path.normcase(str(resolu)) != os.path.normcase(str(lexical)):
        return None
    return lexical


def lire_fiche(chemin: Path, scope: str, slug: str) -> tuple[dict | None, str]:
    """Fiche `scope/slug` lue à `chemin` : `(record, "")` ou `(None, raison)`."""
    try:
        if chemin.stat().st_size > BORNE_FICHE_OCTETS:
            return None, "invalide"
        contenu = chemin.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None, "invalide"
    try:
        brut, corps = parser_frontmatter(contenu)
        frontmatter = yaml.safe_load(brut)
        if not isinstance(frontmatter, dict):
            return None, "invalide"
        if type(frontmatter.get("verified_at")) is date:  # YAML lit AAAA-MM-JJ comme une date
            frontmatter["verified_at"] = frontmatter["verified_at"].isoformat()
        memoire_record.valider_fiche(frontmatter, corps)
        if frontmatter["id"] != f"{scope}/{slug}":
            return None, "invalide"
    except (ErreurFrontmatter, yaml.YAMLError, ErreurValidation, RecursionError):
        return None, "secret" if noyau_texte.est_secret_probable(contenu) else "invalide"
    return {**frontmatter, "corps": corps}, ""


def lire_records(cle_projet: str) -> Lecture:
    """Fiches valides de `records/<cle_projet>/` ; les autres fichiers sont omis et comptés.

    `ErreurId` (dérivée de `ValueError`) si `cle_projet` n'est pas une clé de projet ou `_global`.
    """
    scope = ids.valider_cle_projet(cle_projet)
    lexical = chemins.sans_prefixe_etendu(Path(chemins.memoire()).resolve()) / "records" / scope
    if not os.path.lexists(lexical):
        return Lecture([], 0)
    dossier = chemin_sur("records", scope)
    if dossier is None:
        return Lecture([], 1)
    valeurs: list[dict] = []
    omis = 0
    try:
        noms = sorted(n for n in os.listdir(dossier) if n.endswith(".md"))
    except OSError:
        return Lecture([], 1)
    for nom in noms:
        chemin = dossier / nom
        try:
            slug = ids.valider_slug(nom[: -len(".md")])
        except ids.ErreurId:
            omis += 1
            continue
        if chemin.is_symlink() or not chemin.is_file():
            omis += 1
            continue
        record, _raison = lire_fiche(chemin, scope, slug)
        if record is None:
            omis += 1
        else:
            valeurs.append(record)
    return Lecture(valeurs, omis)
