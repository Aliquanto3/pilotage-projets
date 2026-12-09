"""Stockage de la mémoire sur disque : `state`, `history`, `flags`, existence des `records` (P1.3).

Disposition sous `chemins.memoire()` :
- `state/<cle_projet>.json` : un fichier par projet, écriture atomique, sous verrou ;
- `history/<cle_projet>.jsonl` : ajout seul, une ligne JSON par entrée, sous verrou ;
- `flags/<id>.json` : un fichier immuable par signalement, création exclusive sous verrou
  (`os.link`, ou réservation `O_EXCL` puis `os.replace` sans lien physique possible) ;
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

Échec disque à l'écriture : `ErreurIO`, dont le message ne porte que le type de l'exception
(jamais le chemin absolu qu'une `OSError` recopie).

Liens et jonctions sous `memoire()` (internes au clone compris) : refusés à l'écriture
(`ErreurLien`), ignorés à la lecture (comptés dans `omis`, ou `record_existe` faux).

`Lecture(valeurs, omis)` : `valeurs` liste d'objets validés, `omis` nombre d'entrées illisibles,
invalides ou suspectes ignorées (jamais masquées). Les objets reçus sont complets (champs serveur
déjà posés) ; chacun est validé par son schéma avant toute écriture (*fail-closed* : un secret
refuse la mutation sans `.tmp` ni verrou). Toute entrée relue est revalidée par son schéma.
"""

import contextlib
import errno
import json
import os
import re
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
# Verrou tenu ailleurs : EACCES / EDEADLOCK (msvcrt), EAGAIN / EWOULDBLOCK (flock).
_VERROU_OCCUPE = {
    errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK, getattr(errno, "EDEADLOCK", errno.EDEADLK),
}


class ErreurStockage(ValueError):
    """Mutation ou lecture refusée par le stockage de la mémoire."""


class ErreurVerrou(ErreurStockage):
    """Verrou de la mémoire tenu par un autre processus au-delà du délai."""


class ErreurCollision(ErreurStockage):
    """L'identifiant existe déjà (flag ou entrée d'history)."""


class ErreurIO(ErreurStockage):
    """Écriture impossible sur disque ; message sans chemin (seulement le type de l'erreur)."""

    def __init__(self, contexte: str, exc: BaseException) -> None:
        super().__init__(f"{contexte} : écriture impossible : {type(exc).__name__}")


# Chemin absolu entre parenthèses (`'memoire' (C:\\…) contient…`) : retiré des messages, y compris
# s'il contient lui-même des parenthèses (`C:\\Program Files (x86)\\…`, un niveau).
_CHEMIN_ENTRE_PARENTHESES = re.compile(r" ?\((?:[A-Za-z]:)?[\\/](?:[^()]|\([^()]*\))*\)")


def message_configuration(exc: chemins.ErreurConfiguration) -> str:
    """Message d'une `ErreurConfiguration` sans chemin absolu : `config.json` remplace le chemin
    du fichier, un chemin entre parenthèses est retiré (les messages vont sur stderr ou au
    client MCP)."""
    texte = str(exc)
    with contextlib.suppress(Exception):
        texte = texte.replace(str(chemins.chemin_config()), chemins.NOM_CONFIG)
    return _CHEMIN_ENTRE_PARENTHESES.sub("", texte)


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
    except OSError as exc:
        if exc.errno in _VERROU_OCCUPE:
            return False
        raise ErreurStockage(
            f"verrou de la mémoire inutilisable : {type(exc).__name__}"
        ) from exc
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
    try:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        descripteur = os.open(chemin, os.O_CREAT | os.O_RDWR | getattr(os, "O_BINARY", 0), 0o600)
    except OSError as exc:
        raise ErreurVerrou(f"verrou de la mémoire inutilisable : {type(exc).__name__}") from exc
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


class ErreurLien(ErreurStockage):
    """Un lien symbolique ou une jonction se trouve sur le chemin (dans le clone ou hors de lui)."""


def _chemin(*segments: str) -> Path:
    """Chemin lexical sous `chemins.memoire()` ; `ErreurLien` si un lien ou une jonction s'y trouve.

    Un lien interne au clone est refusé aussi : il permettrait d'écrire dans `records/` par
    `state/` ou `history/`. Seule la racine `memoire()` elle-même peut être un lien.
    """
    try:
        racine = chemins.memoire()
        resolu = chemins.joindre_sous(racine, *segments)
        lexical = chemins.sans_prefixe_etendu(Path(racine).resolve()) / ids.joindre(*segments)
    except ids.ErreurId as exc:
        raise ErreurLien(str(exc)) from None
    except chemins.ErreurConfiguration as exc:
        raise ErreurStockage(message_configuration(exc)) from None
    if os.path.normcase(str(resolu)) != os.path.normcase(str(lexical)):
        raise ErreurLien(f"lien ou jonction refusé sous la mémoire : {'/'.join(segments)}")
    return lexical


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
    1 si le fichier existe mais est illisible, invalide, suspect, d'un autre projet ou derrière
    un lien ou une jonction)."""
    cle = _cle(cle)
    try:
        chemin = _chemin("state", f"{cle}.json")
    except ErreurLien:
        return None, 1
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
    contenu = json.dumps(objet, ensure_ascii=False, indent=2) + "\n"
    with verrou():
        chemin = _chemin("state", f"{objet['projet']}.json")
        for essai in range(_ESSAIS_REMPLACEMENT):
            try:
                chemins.ecrire_atomique(chemin, contenu)
                return
            except PermissionError as exc:  # fichier tenu ouvert un instant (Windows)
                if essai == _ESSAIS_REMPLACEMENT - 1:
                    raise ErreurIO("state", exc) from None
                time.sleep(_PAUSE_REMPLACEMENT)
            except OSError as exc:
                raise ErreurIO("state", exc) from None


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
    try:
        chemin = _chemin("history", f"{cle}.jsonl")
    except ErreurLien:
        return Lecture([], 1)
    with verrou():
        return _lire_lignes(chemin, cle)


def _ids_existants(chemin: Path) -> dict[str, bytes]:
    """`id -> ligne brute` des lignes JSON du fichier, sans validation de schéma (O(n) léger)."""
    donnees = _lire_fichier(chemin)
    trouves: dict[str, bytes] = {}
    for brut in (donnees or b"").split(b"\n"):
        if not brut.strip():
            continue
        try:
            objet = json.loads(brut.decode("utf-8"))
        except (ValueError, RecursionError):
            continue
        if isinstance(objet, dict) and isinstance(objet.get("id"), str):
            trouves.setdefault(objet["id"], brut)
    return trouves


def ajouter_history(objet: dict) -> None:
    """Valide puis ajoute une ligne à `history/<projet>.jsonl`, sous verrou.

    `annule` doit viser une entrée valide du même fichier, qui n'est pas elle-même une
    annulation ; un id déjà présent est une collision. Antériorité : le fichier est en ajout seul
    sous verrou, donc toute entrée déjà écrite est antérieure (l'ordre des ids ne compte pas :
    même seconde, suffixe aléatoire, horloges décalées entre PC). Tous les contrôles précèdent
    l'écriture ; seule la cible est revalidée par son schéma.
    """
    _valider("memoire_history", objet)
    cle = objet["projet"]
    ligne = (_ligne(objet) + "\n").encode("utf-8")
    with verrou():
        chemin = _chemin("history", f"{cle}.jsonl")
        existantes = _ids_existants(chemin)
        if objet["id"] in existantes:
            raise ErreurCollision(f"history : id déjà présent : {objet['id']}")
        annule = objet.get("annule")
        if annule is not None:
            brut = existantes.get(annule)
            cible = None if brut is None else _relire(brut, "memoire_history")
            if cible is None or cible["projet"] != cle:
                raise ErreurStockage(f"history : annule vise un id inexistant : {annule}")
            if "annule" in cible:
                raise ErreurStockage(f"history : annule vise une annulation : {annule}")
        try:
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
        except OSError as exc:
            raise ErreurIO("history", exc) from None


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
    try:
        chemin = _chemin("records", scope, f"{slug}.md")
    except ErreurLien:
        return False
    return chemin.is_file()


# --- Flags ----------------------------------------------------------------------------------


def _remplacer(temporaire: Path, final: Path) -> None:
    """`os.replace`, réessayé brièvement sur `PermissionError` (fichier ouvert un instant)."""
    for essai in range(_ESSAIS_REMPLACEMENT):
        try:
            os.replace(temporaire, final)
            return
        except PermissionError:
            if essai == _ESSAIS_REMPLACEMENT - 1:
                raise
            time.sleep(_PAUSE_REMPLACEMENT)


def _creer_exclusif(final: Path, contenu: str) -> None:
    """Crée `final` avec `contenu`, sans jamais l'écraser ; `FileExistsError` s'il existe.

    Repris de `serveur.mutations.creer` : temporaire écrit et synchronisé, publié par `os.link`.
    Sans lien physique possible (WinError 5 en terminal cloisonné…), le nom est réservé par
    `O_CREAT | O_EXCL` puis remplacé d'un coup par le temporaire ; la réservation est retirée
    si le remplacement échoue. Le temporaire est toujours retiré.
    """
    temporaire = final.with_name(f"{final.name}.{os.getpid()}.{os.urandom(4).hex()}.tmp")
    try:
        with open(temporaire, "x", encoding="utf-8", newline="") as fichier:
            fichier.write(contenu)
            fichier.flush()
            os.fsync(fichier.fileno())
        try:
            os.link(temporaire, final)
            return
        except FileExistsError:
            raise
        except OSError:
            pass  # liens physiques indisponibles : réservation exclusive ci-dessous
        os.close(os.open(final, os.O_CREAT | os.O_EXCL | os.O_WRONLY))  # FileExistsError
        try:
            _remplacer(temporaire, final)
        except BaseException:
            with contextlib.suppress(OSError):
                final.unlink(missing_ok=True)  # la réservation, créée ici
            raise
    finally:
        with contextlib.suppress(OSError):
            temporaire.unlink(missing_ok=True)


def retirer_flags_vides() -> int:
    """À appeler SOUS `verrou()` : retire les `flags/*.json` de taille nulle et rend leur nombre.

    La création d'un flag se fait sous verrou ; seul le repli sans `os.link` de `_creer_exclusif`
    pose une réservation vide (`O_EXCL`) : un fichier vide vu sous verrou est donc celle d'un
    processus mort avant `os.replace`. Ni lien ni dossier n'est touché ; une erreur
    d'E/S laisse le fichier (il restera omis à la lecture, jamais commité s'il est vide).
    """
    try:
        dossier = _chemin("flags")
    except ErreurLien:
        return 0
    if not dossier.is_dir():
        return 0
    retires = 0
    for fichier in dossier.glob("*.json"):
        try:
            if fichier.is_symlink() or not fichier.is_file() or fichier.stat().st_size != 0:
                continue
            fichier.unlink()
            retires += 1
        except OSError:
            continue
    return retires


def creer_flag(objet: dict) -> None:
    """Valide puis crée `flags/<id>.json` de façon exclusive ; `ErreurCollision` si l'id existe.

    `cible` doit être un record existant, de scope `_global` ou du projet du flag. Contrôles et
    création sous verrou : `memoire sync` (rebase) ne bouge pas l'arbre entre les deux.
    """
    _valider("memoire_flag", objet)
    cible = objet.get("cible")
    contenu = json.dumps(objet, ensure_ascii=False, indent=2) + "\n"
    with verrou():
        if cible is not None:
            scope, _ = _decouper_ref(cible)
            if scope not in (ids.CLE_GLOBALE, objet["projet"]):
                raise ErreurStockage(f"flag : cible d'un autre scope : {scope}")
            if not record_existe(cible):
                raise ErreurStockage(f"flag : cible inexistante : {cible}")
        final = _chemin("flags", f"{objet['id']}.json")
        try:
            final.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:  # `flags` est un fichier, disque plein…
            raise ErreurIO("flag", exc) from None
        retirer_flags_vides()  # orphelins d'un processus mort avant `os.replace`
        try:
            _creer_exclusif(final, contenu)
        except FileExistsError:
            raise ErreurCollision(f"flag : id déjà présent : {objet['id']}") from None
        except OSError as exc:
            raise ErreurIO("flag", exc) from None


def lister_flags(projet: str | None = None) -> Lecture:
    """Flags valides (triés par id), ceux de `projet` si donné ; illisibles omis et comptés."""
    if projet is not None:
        projet = _cle(projet)
    try:
        dossier = _chemin("flags")
    except ErreurLien:
        return Lecture([], 1)
    if not dossier.is_dir():
        return Lecture([], 0)
    valeurs: list[dict] = []
    omis = 0
    for fichier in sorted(dossier.glob("*.json")):
        if not fichier.is_symlink() and not fichier.is_file():
            continue  # dossier nommé *.json : pas une entrée
        donnees = _lire_fichier(fichier)  # lien : None, donc omis et compté
        objet = None if donnees is None else _relire(donnees, "memoire_flag")
        if objet is None or f"{objet['id']}.json" != fichier.name:
            omis += 1
        elif projet is None or objet["projet"] == projet:
            valeurs.append(objet)
    return Lecture(valeurs, omis)
