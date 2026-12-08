"""Stockage de la mémoire sur disque : `state`, `history`, `flags`, existence des `records` (P1.3).

Disposition sous `chemins.memoire()` :
- `state/<cle_projet>.json` : un fichier par projet, écriture atomique, sous verrou ;
- `history/<cle_projet>.jsonl` : ajout seul, une ligne JSON par entrée, sous verrou ;
- `flags/<id>.json` : un fichier immuable par signalement, création exclusive (`os.link`) ;
- `records/<scope>/<slug>.md` : fiches curées, jamais écrites ici (seulement leur existence).

API publique (toute erreur : `ErreurStockage`, dérivée de `ValueError`) :
- `verrou(delai=DELAI_VERROU)` : gestionnaire de contexte, verrou exclusif inter-processus
  (`msvcrt.locking` sous Windows, `fcntl.flock` sinon), non réentrant ; `ErreurVerrou` après
  `delai` secondes ; libéré à la mort du processus. Réutilisable par `sync` ;
- `lire_state(cle) -> (objet | None, omis)`, `ecrire_state(objet) -> None` ;
- `lire_history(cle) -> Lecture`, `ajouter_history(objet) -> None` ;
- `lister_flags(projet=None) -> Lecture`, `creer_flag(objet) -> None` (`ErreurCollision` si l'id
  existe) ;
- `record_existe("<scope>/<slug>") -> bool`.

`Lecture(valeurs, omis)` : `valeurs` liste d'objets validés, `omis` nombre d'entrées illisibles,
invalides ou suspectes ignorées (jamais masquées). Les objets reçus sont complets (champs serveur
déjà posés) ; chacun est validé par son schéma avant toute écriture (*fail-closed* : un secret
refuse la mutation sans `.tmp` ni verrou). Toute entrée relue est revalidée par son schéma.
"""

import contextlib
import json
import os
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

from pilotage import chemins
from pilotage.noyau import ids, schemas
from pilotage.noyau.schemas.erreurs import ErreurValidation

if sys.platform == "win32":  # pragma: no cover - dépend de l'OS
    import msvcrt
else:  # pragma: no cover - dépend de l'OS
    import fcntl

DELAI_VERROU = 5.0
_PAUSE_VERROU = 0.05
_ESSAIS_REMPLACEMENT = 20
_PAUSE_REMPLACEMENT = 0.05


class ErreurStockage(ValueError):
    """Mutation ou lecture refusée par le stockage de la mémoire."""


class ErreurVerrou(ErreurStockage):
    """Verrou de la mémoire tenu par un autre processus au-delà du délai."""


class ErreurCollision(ErreurStockage):
    """L'identifiant existe déjà (flag ou entrée d'history)."""


class Lecture(NamedTuple):
    valeurs: list[dict]
    omis: int


# --- Verrou ---------------------------------------------------------------------------------


def _essayer_verrou(descripteur: int) -> bool:
    try:
        if sys.platform == "win32":
            os.lseek(descripteur, 0, os.SEEK_SET)
            msvcrt.locking(descripteur, msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(descripteur, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _liberer_verrou(descripteur: int) -> None:
    with contextlib.suppress(OSError):
        if sys.platform == "win32":
            os.lseek(descripteur, 0, os.SEEK_SET)
            msvcrt.locking(descripteur, msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(descripteur, fcntl.LOCK_UN)


@contextlib.contextmanager
def verrou(delai: float = DELAI_VERROU) -> Iterator[None]:
    """Verrou exclusif des écritures de la mémoire ; `ErreurVerrou` après `delai` secondes.

    Non réentrant : ne pas l'ouvrir deux fois dans le même processus.
    """
    chemin = chemins.verrou_memoire()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    descripteur = os.open(chemin, os.O_CREAT | os.O_RDWR | getattr(os, "O_BINARY", 0), 0o600)
    try:
        limite = time.monotonic() + delai
        while not _essayer_verrou(descripteur):
            if time.monotonic() >= limite:
                raise ErreurVerrou(
                    f"verrou de la mémoire tenu par un autre processus depuis plus de {delai:g} s"
                )
            time.sleep(_PAUSE_VERROU)
        try:
            yield
        finally:
            _liberer_verrou(descripteur)
    finally:
        os.close(descripteur)


# --- Briques --------------------------------------------------------------------------------


def _cle(valeur: object) -> str:
    try:
        return ids.valider_cle_projet(valeur)
    except ids.ErreurId as exc:
        raise ErreurStockage(str(exc)) from None


def _valider(nom: str, objet: object) -> dict:
    try:
        schemas.valider(nom, objet)
    except ErreurValidation as exc:
        raise ErreurStockage(str(exc)) from None
    return objet  # type: ignore[return-value]


def _chemin(*segments: str) -> Path:
    """Chemin sous `chemins.memoire()` (liens et jonctions sortant du clone refusés)."""
    try:
        return chemins.joindre_sous(chemins.memoire(), *segments)
    except ids.ErreurId as exc:
        raise ErreurStockage(str(exc)) from None


def _ligne(objet: dict) -> str:
    return json.dumps(objet, ensure_ascii=False, separators=(",", ":"))


def _relire(donnees: bytes, nom: str) -> dict | None:
    """Objet JSON de `donnees` s'il est lisible et valide pour le schéma `nom`, sinon `None`."""
    try:
        objet = json.loads(donnees.decode("utf-8"))
        schemas.valider(nom, objet)
    except (ValueError, RecursionError):  # UnicodeDecodeError, JSONDecodeError, ErreurValidation
        return None
    return objet


def _lire_fichier(chemin: Path) -> bytes | None:
    if chemin.is_symlink() or not chemin.is_file():
        return None
    try:
        return chemin.read_bytes()
    except OSError:
        return None


# --- State ----------------------------------------------------------------------------------


def lire_state(cle: str) -> tuple[dict | None, int]:
    """`(state, omis)` : `state` est `None` si le fichier est absent ou omis (`omis` vaut alors
    1 si le fichier existe mais est illisible, invalide, suspect ou d'un autre projet)."""
    cle = _cle(cle)
    chemin = _chemin("state", f"{cle}.json")
    with verrou():
        donnees = _lire_fichier(chemin)
    if donnees is None:
        return None, 0
    objet = _relire(donnees, "memoire_state")
    if objet is None or objet["projet"] != cle:
        return None, 1
    return objet, 0


def ecrire_state(objet: dict) -> None:
    """Valide puis écrit `state/<projet>.json` de façon atomique, sous verrou."""
    _valider("memoire_state", objet)
    chemin = _chemin("state", f"{objet['projet']}.json")
    contenu = json.dumps(objet, ensure_ascii=False, indent=2) + "\n"
    with verrou():
        for essai in range(_ESSAIS_REMPLACEMENT):
            try:
                chemins.ecrire_atomique(chemin, contenu)
                return
            except PermissionError:  # fichier tenu ouvert un instant (Windows) : nouvel essai
                if essai == _ESSAIS_REMPLACEMENT - 1:
                    raise
                time.sleep(_PAUSE_REMPLACEMENT)


# --- History --------------------------------------------------------------------------------


def _lire_lignes(chemin: Path, cle: str) -> Lecture:
    donnees = _lire_fichier(chemin)
    if donnees is None:
        return Lecture([], 0)
    valeurs: list[dict] = []
    omis = 0
    for brut in donnees.split(b"\n"):
        if not brut.strip():
            continue
        objet = _relire(brut, "memoire_history")
        if objet is None or objet["projet"] != cle:
            omis += 1
        else:
            valeurs.append(objet)
    return Lecture(valeurs, omis)


def lire_history(cle: str) -> Lecture:
    """Entrées valides de `history/<cle>.jsonl` dans l'ordre du fichier ; les autres sont omises."""
    cle = _cle(cle)
    chemin = _chemin("history", f"{cle}.jsonl")
    with verrou():
        return _lire_lignes(chemin, cle)


def ajouter_history(objet: dict) -> None:
    """Valide puis ajoute une ligne à `history/<projet>.jsonl`, sous verrou.

    `annule` doit viser une entrée existante du même fichier, antérieure (id strictement
    inférieur) et qui n'est pas elle-même une annulation ; un id déjà présent est une collision.
    Tous les contrôles précèdent l'écriture.
    """
    _valider("memoire_history", objet)
    cle = objet["projet"]
    chemin = _chemin("history", f"{cle}.jsonl")
    ligne = (_ligne(objet) + "\n").encode("utf-8")
    with verrou():
        existantes = {e["id"]: e for e in _lire_lignes(chemin, cle).valeurs}
        if objet["id"] in existantes:
            raise ErreurCollision(f"history : id déjà présent : {objet['id']}")
        annule = objet.get("annule")
        if annule is not None:
            cible = existantes.get(annule)
            if cible is None:
                raise ErreurStockage(f"history : annule vise un id inexistant : {annule}")
            if annule >= objet["id"]:
                raise ErreurStockage(f"history : annule vise une entrée postérieure : {annule}")
            if "annule" in cible:
                raise ErreurStockage(f"history : annule vise une annulation : {annule}")
        chemin.parent.mkdir(parents=True, exist_ok=True)
        with open(chemin, "ab") as fichier:
            fin = fichier.tell()
            if fin:
                # Ligne précédente tronquée (coupure) : on la referme pour ne pas la souder.
                with open(chemin, "rb") as lecture:
                    lecture.seek(fin - 1)
                    if lecture.read(1) != b"\n":
                        ligne = b"\n" + ligne
            fichier.write(ligne)
            fichier.flush()
            os.fsync(fichier.fileno())


# --- Records (existence seulement) ----------------------------------------------------------


def _decouper_ref(ref: object) -> tuple[str, str]:
    if not isinstance(ref, str) or ref.count("/") != 1:
        raise ErreurStockage("record : <scope>/<slug> attendu")
    scope, slug = ref.split("/")
    try:
        return ids.valider_cle_projet(scope), ids.valider_slug(slug)
    except ids.ErreurId as exc:
        raise ErreurStockage(str(exc)) from None


def record_existe(ref: str) -> bool:
    """Vrai si `records/<scope>/<slug>.md` est un fichier régulier (ni lien, ni jonction)."""
    scope, slug = _decouper_ref(ref)
    chemin = _chemin("records", scope, f"{slug}.md")
    brut = chemins.memoire() / "records" / scope / f"{slug}.md"
    return chemin.is_file() and not brut.is_symlink()


# --- Flags ----------------------------------------------------------------------------------


def creer_flag(objet: dict) -> None:
    """Valide puis crée `flags/<id>.json` de façon exclusive ; `ErreurCollision` si l'id existe.

    `cible` doit être un record existant, de scope `_global` ou du projet du flag.
    """
    _valider("memoire_flag", objet)
    cible = objet.get("cible")
    if cible is not None:
        scope, _ = _decouper_ref(cible)
        if scope not in (ids.CLE_GLOBALE, objet["projet"]):
            raise ErreurStockage(f"flag : cible d'un autre scope : {scope}")
        if not record_existe(cible):
            raise ErreurStockage(f"flag : cible inexistante : {cible}")
    final = _chemin("flags", f"{objet['id']}.json")
    final.parent.mkdir(parents=True, exist_ok=True)
    temporaire = final.with_name(f"{final.name}.{os.getpid()}.{os.urandom(4).hex()}.tmp")
    try:
        with open(temporaire, "w", encoding="utf-8", newline="") as fichier:
            fichier.write(json.dumps(objet, ensure_ascii=False, indent=2) + "\n")
            fichier.flush()
            os.fsync(fichier.fileno())
        try:
            os.link(temporaire, final)
        except FileExistsError:
            raise ErreurCollision(f"flag : id déjà présent : {objet['id']}") from None
    finally:
        temporaire.unlink(missing_ok=True)


def lister_flags(projet: str | None = None) -> Lecture:
    """Flags valides (triés par id), ceux de `projet` si donné ; illisibles omis et comptés."""
    if projet is not None:
        projet = _cle(projet)
    dossier = _chemin("flags")
    if not dossier.is_dir():
        return Lecture([], 0)
    valeurs: list[dict] = []
    omis = 0
    for fichier in sorted(dossier.glob("*.json")):
        if fichier.is_symlink() or not fichier.is_file():
            continue
        donnees = _lire_fichier(fichier)
        objet = None if donnees is None else _relire(donnees, "memoire_flag")
        if objet is None or f"{objet['id']}.json" != fichier.name:
            omis += 1
        elif projet is None or objet["projet"] == projet:
            valeurs.append(objet)
    return Lecture(valeurs, omis)
