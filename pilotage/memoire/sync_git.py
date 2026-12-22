"""Synchronisation Git séquentielle du clone mémoire avec le dépôt privé `depot_memoire` (P1.5).

Reprend la discipline de `sync/depot.py` sans l'importer (graphe des couches : `memoire` ne
dépend ni de `sync` ni de `scan`) : `git` en tableau d'arguments, sans shell ni invite
(`GIT_TERMINAL_PROMPT=0`, `GCM_INTERACTIVE=never`), délai borné, `options_sans_fenetre()` ;
aucune sortie git ni gh dans les messages d'erreur (elle peut contenir une URL avec jeton).

API publique (aucun `print` ; toute erreur dérive d'`ErreurSync`, message prêt à afficher) :
- `synchroniser(*, pull_seul=False) -> Resultat` ;
- `initialiser_depot() -> bool` : `.gitattributes` du clone (vrai s'il a été écrit) ;
- `est_prive(depot) -> bool` : `gh repo view <depot> --json isPrivate` en échec fermé.

Déroulé de `synchroniser` sur la branche `main` :
1. `depot_memoire()` lu une seule fois ; clone absent : contrôle (URL que `git clone` contactera,
   `insteadOf` compris, puis `isPrivate`), puis clone.
2. Contrôle avant le fetch : toutes les URL de fetch et de push d'`origin` (brutes et
   effectives) désignent `depot_memoire`, puis `isPrivate`.
3. Hors verrou (réseau, jusqu'à `DELAI_GIT_S`) : `git fetch origin main`. Le verrou n'est jamais
   tenu pendant un appel réseau : les écritures d'agent n'attendent que `DELAI_VERROU` (5 s).
4. Sous `stockage.verrou()` (opérations locales seulement) : clone sur `main` sans rebase en cours
   (sinon `ConflitSync`, rien n'est abandonné), `.gitattributes`, refus de tout lien ou jonction
   sous `state/`, `history/`, `flags/` ; sauf `pull_seul` : index vidé,
   `git add -- state/ history/ flags/ .gitattributes ':(exclude,icase)*.tmp'` (jamais `-A`,
   jamais `records/`, jamais un `*.tmp` d'écriture atomique), commit
   `memoire(<pc>): AAAA-MM-JJ HH:MM` (heure locale du PC, comme les commits `etat(<pc>)` de
   `sync`) ; puis `git rebase --autostash origin/main`. Le commit précède le rebase : un conflit
   est alors un conflit de rebase, abandonné (`rebase --abort`) sans rien perdre (le commit local
   reste).
5. Sauf `pull_seul`, s'il y a des commits à envoyer : contrôle complet juste avant chaque push,
   `git push origin main` sans force, hors verrou ; refus `non-fast-forward` : pause aléatoire,
   nouveau contrôle, fetch hors verrou, rebase sous verrou, nouvel essai ; `ESSAIS_PUSH` essais
   au plus.
"""

import contextlib
import json
import os
import random
import re
import subprocess
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pilotage import chemins
from pilotage.memoire import stockage

BRANCHE = "main"
DOSSIERS = ("state", "history", "flags")
EXCLUSION_TMP = ":(exclude,icase)*.tmp"  # `B.TMP` exclu aussi
GITATTRIBUTES = ".gitattributes"
LIGNES_GITATTRIBUTES = ("* text eol=lf", "history/*.jsonl merge=union")
DELAI_GIT_S = 120.0
DELAI_GH_S = 30.0
DELAI_VERROU = stockage.DELAI_VERROU
ESSAIS_PUSH = 3
PAUSE_PUSH_S = (1.0, 4.0)  # bornes de la pause aléatoire entre deux essais de push
# Formes d'URL admises pour `origin` : HTTPS, SSH court et SSH long de github.com.
_URL = re.compile(
    r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
    r"(?P<depot>[^/\s]+/[^/\s]+?)(?:\.git)?/?",
    re.IGNORECASE,
)


class ErreurSync(Exception):
    """Synchronisation de la mémoire refusée ou en échec (message sans sortie git)."""


class ConfigurationMemoire(ErreurSync):
    """`depot_memoire` ou le chemin du clone mal configuré dans `config.json`."""


class DepotNonPrive(ErreurSync):
    """`origin` ne désigne pas `depot_memoire`, ou `isPrivate` n'est pas confirmé."""


class ErreurGit(ErreurSync):
    """Commande git en échec ou clone invalide."""


class ConflitSync(ErreurSync):
    """Conflit au pull : rebase abandonné, ou modifications locales gardées dans le stash."""


class PushRefuse(ErreurSync):
    """Push refusé (`non-fast-forward`) après `ESSAIS_PUSH` essais."""


class LienRefuse(ErreurSync):
    """Lien ou jonction sous `state/`, `history/`, `flags/` ou `.gitattributes`."""


class VerrouOccupe(ErreurSync, stockage.ErreurVerrou):
    """Verrou de la mémoire tenu par un autre processus au-delà du délai."""


@dataclass
class Resultat:
    clone: bool = False  # clone initial fait par cet appel
    tire: bool = False  # fetch et rebase faits (faux si `main` n'existe pas encore sur le distant)
    commit: bool = False  # commit local créé par cet appel
    pousse: bool = False  # push réussi
    essais: int = 0  # essais de push
    message: str = ""


# --- Commandes ------------------------------------------------------------------------------


def git(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    """`git <args>` sans shell ni invite ; `ErreurGit` si git manque ou dépasse le délai."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
    try:
        return subprocess.run(  # noqa: S603 (tableau d'arguments, pas de shell)
            ["git", *args],  # noqa: S607
            cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=DELAI_GIT_S, check=False, stdin=subprocess.DEVNULL,
            **chemins.options_sans_fenetre(),
        )
    except (OSError, subprocess.TimeoutExpired):
        raise ErreurGit(f"git {args[0]} indisponible ou trop lent") from None


def git_ok(args: list[str], cwd: Path | None = None) -> str:
    resultat = git(args, cwd)
    if resultat.returncode != 0:
        raise ErreurGit(f"git {args[0]} a échoué")
    return resultat.stdout


def _executeur(args: list[str], delai: float) -> subprocess.CompletedProcess | None:
    """`gh <args>` sans shell ; None si `gh` manque ou dépasse le délai (frontière doublée en
    test)."""
    try:
        return subprocess.run(  # noqa: S603 (tableau d'arguments, pas de shell)
            ["gh", *args],  # noqa: S607
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=delai, check=False, stdin=subprocess.DEVNULL, env=chemins.environnement_gh(),
            **chemins.options_sans_fenetre(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def _maintenant() -> datetime:
    return datetime.now().astimezone()


def _attendre(secondes: float) -> None:
    time.sleep(secondes)


def _pause() -> float:
    return random.uniform(*PAUSE_PUSH_S)  # noqa: S311 (étalement, pas de la cryptographie)


# --- Contrôle du dépôt privé ----------------------------------------------------------------


def est_prive(depot: str) -> bool:
    """Vrai seulement si `gh` répond `{"isPrivate": true}` pour `depot` (échec fermé)."""
    try:
        resultat = _executeur(
            ["repo", "view", f"github.com/{depot}", "--json", "isPrivate"], DELAI_GH_S
        )
    except Exception:  # noqa: BLE001 (toute erreur de la frontière vaut refus)
        return False
    if resultat is None or resultat.returncode != 0:
        return False
    try:
        objet = json.loads(resultat.stdout or "")
    except (TypeError, ValueError):
        return False
    return isinstance(objet, dict) and objet.get("isPrivate") is True


def url_distant(depot: str) -> str:
    return f"https://github.com/{depot}.git"


def depot_de_url(url: str) -> str | None:
    """`propriétaire/nom` d'une URL github.com admise, sinon None."""
    correspondance = _URL.fullmatch(url.strip())
    return correspondance.group("depot") if correspondance else None


def _lignes(resultat: subprocess.CompletedProcess, commande: str) -> list[str]:
    if resultat.returncode != 0:
        raise ErreurGit(f"git {commande} a échoué")
    return [ligne.strip() for ligne in resultat.stdout.splitlines() if ligne.strip()]


def urls_origine(clone: Path) -> list[str]:
    """URL brutes (`url`, `pushurl`) et effectives (`insteadOf`, `pushInsteadOf`) d'`origin`."""
    urls: list[str] = []
    for cle in ("remote.origin.url", "remote.origin.pushurl"):
        resultat = git(["config", "--get-all", cle], clone)
        if resultat.returncode == 0:
            urls += _lignes(resultat, "config")
        elif resultat.returncode != 1:  # 1 : clé absente
            raise ErreurGit("git config a échoué")
    if not urls:
        return []
    for options in (["--all"], ["--all", "--push"]):
        urls += _lignes(git(["remote", "get-url", *options, "origin"], clone), "remote")
    return urls


def url_clone(clone: Path, depot: str) -> list[str]:
    """`url_distant(depot)` et l'URL que `git clone` contactera (lancé du parent du clone)."""
    clone.parent.mkdir(parents=True, exist_ok=True)
    distant = url_distant(depot)
    return [distant, *_lignes(git(["ls-remote", "--get-url", distant], clone.parent), "ls-remote")]


def controler(clone: Path, depot: str) -> None:
    """URL d'`origin` (ou du futur clone), puis `isPrivate` ; `DepotNonPrive` au moindre doute."""
    urls = urls_origine(clone) if est_clone(clone) else url_clone(clone, depot)
    if not urls:
        raise DepotNonPrive("origin absent du clone mémoire : synchronisation refusée")
    for url in urls:
        trouve = depot_de_url(url)
        if trouve is None or trouve.casefold() != depot.casefold():
            raise DepotNonPrive(
                f"origin du clone mémoire ne désigne pas {depot} : synchronisation refusée"
            )
    if not est_prive(depot):
        raise DepotNonPrive(
            f"le dépôt mémoire {depot} n'est pas confirmé privé : synchronisation refusée"
        )


# --- Clone ----------------------------------------------------------------------------------


def est_clone(clone: Path) -> bool:
    return (clone / ".git").is_dir()


def _a_ref(clone: Path, ref: str) -> bool:
    return git(["rev-parse", "--verify", "--quiet", ref], clone).returncode == 0


_DOSSIERS_INIT = frozenset({"state", "history", "flags", "records", "records/_global"})


def _squelette_init(clone: Path) -> bool:
    """Vrai si `clone` ne contient que ce que pose `memoire init` : dossiers vides et
    `.gitattributes` aux seules lignes requises (rien à perdre en le supprimant)."""
    def _illisible(exc: OSError) -> None:
        raise exc  # dossier illisible : contenu inconnu, jamais qualifié de vide

    try:
        for dossier, sous, fichiers in os.walk(clone, onerror=_illisible, followlinks=False):
            base = Path(dossier)
            for nom in sous:
                chemin = base / nom
                if _est_lien(chemin) or chemin.relative_to(clone).as_posix() not in _DOSSIERS_INIT:
                    return False
            for nom in fichiers:
                chemin = base / nom
                if base != clone or nom != GITATTRIBUTES or _est_lien(chemin):
                    return False
                try:
                    lignes = chemin.read_text(encoding="utf-8").splitlines()
                except (OSError, UnicodeDecodeError):
                    return False
                if not {ligne.strip() for ligne in lignes} <= {"", *LIGNES_GITATTRIBUTES}:
                    return False
    except OSError:
        return False
    return True


def _retirer_squelette(clone: Path) -> bool:
    """Retire, sous verrou, le squelette de `memoire init` (revérifié sous verrou) ; faux, sans
    rien supprimer d'utile, si le dossier contient autre chose. Seuls `os.rmdir` (refuse un dossier
    non vide) et la suppression du `.gitattributes` standard sont employés : aucune perte."""
    with _sous_verrou():
        if not _squelette_init(clone):
            return False
        try:
            (clone / GITATTRIBUTES).unlink(missing_ok=True)
            for relatif in sorted(_DOSSIERS_INIT, key=len, reverse=True):  # enfants d'abord
                with contextlib.suppress(FileNotFoundError):
                    (clone / relatif).rmdir()
        except OSError:
            return False  # un dossier a reçu du contenu entre-temps : refus
    return True


def cloner(clone: Path, depot: str) -> None:
    """Clone de `depot` dans `clone` (absent ou vide), HEAD sur `main` (né ou à naître).

    Dossier non vide sans `.git` : refusé (jamais de fusion implicite), message selon son contenu ;
    seul le squelette vide de `memoire init` est retiré (sous verrou), puis le clone est fait.
    """
    if clone.exists() and any(clone.iterdir()) and not _retirer_squelette(clone):
        raise ErreurGit(
            "le dossier mémoire existe sans être un clone git : déplacez son contenu hors du "
            "dossier mémoire, lancez « memoire sync », puis remettez-le (sur un poste neuf, "
            "« memoire sync » se lance avant « memoire init »)"
        )
    clone.parent.mkdir(parents=True, exist_ok=True)
    git_ok(["clone", "--quiet", url_distant(depot), str(clone)], clone.parent)
    if _a_ref(clone, f"refs/remotes/origin/{BRANCHE}"):
        if git(["symbolic-ref", "--short", "-q", "HEAD"], clone).stdout.strip() != BRANCHE:
            git_ok(["checkout", "--quiet", "-B", BRANCHE, f"origin/{BRANCHE}"], clone)
    elif _a_ref(clone, "HEAD"):
        raise ErreurGit("le dépôt mémoire n'a pas de branche main")
    else:  # dépôt distant vide : la première synchro crée `main`
        git_ok(["symbolic-ref", "HEAD", f"refs/heads/{BRANCHE}"], clone)


def verifier_clone(clone: Path) -> None:
    """Le clone est la racine de son dépôt git, sans rebase en cours et sur `main`, sinon
    `ConflitSync` (rebase en cours, laissé intact) ou `ErreurGit`."""
    if _rebase_en_cours(clone):
        raise ConflitSync(
            "rebase en cours dans le clone mémoire : terminez-le (git rebase --continue) ou "
            "annulez-le (git rebase --abort), puis relancez la synchronisation"
        )
    racine = git_ok(["rev-parse", "--show-toplevel"], clone).strip()
    if not chemins.meme_chemin(racine, clone):
        raise ErreurGit("le dossier mémoire n'est pas la racine de son clone git")
    if git_ok(["symbolic-ref", "--short", "HEAD"], clone).strip() != BRANCHE:
        raise ErreurGit("le clone mémoire n'est pas sur la branche main")


# --- Opérations locales ---------------------------------------------------------------------


@contextlib.contextmanager
def _sous_verrou() -> Iterator[None]:
    gestion = stockage.verrou(DELAI_VERROU)
    try:
        gestion.__enter__()
    except stockage.ErreurVerrou as exc:
        raise VerrouOccupe(str(exc)) from None
    except stockage.ErreurStockage as exc:
        raise ErreurSync(str(exc)) from None
    try:
        yield
    finally:
        gestion.__exit__(None, None, None)


def _est_lien(chemin: Path) -> bool:
    return chemin.is_symlink() or chemin.is_junction()


def refuser_liens(clone: Path) -> None:
    """`LienRefuse` si `.gitattributes`, `state/`, `history/`, `flags/` ou l'un de leurs contenus
    est un lien ou une jonction (git les enregistrerait, ou suivrait une cible hors du clone)."""
    for nom in (GITATTRIBUTES, *DOSSIERS):
        racine = clone / nom
        if _est_lien(racine):
            raise LienRefuse(f"lien ou jonction refusé dans le clone mémoire : {nom}")
        if not racine.is_dir():
            continue
        for dossier, sous, fichiers in os.walk(racine, followlinks=False):
            for entree in (*sous, *fichiers):
                chemin = Path(dossier) / entree
                if _est_lien(chemin):
                    relatif = chemin.relative_to(clone).as_posix()
                    raise LienRefuse(f"lien ou jonction refusé dans le clone mémoire : {relatif}")


def _ecrire_gitattributes(clone: Path) -> bool:
    """Ajoute à `.gitattributes` les lignes requises qui manquent ; vrai s'il a été écrit."""
    chemin = clone / GITATTRIBUTES
    if _est_lien(chemin):
        raise LienRefuse(f"lien ou jonction refusé dans le clone mémoire : {GITATTRIBUTES}")
    try:
        actuel = chemin.read_text(encoding="utf-8") if chemin.is_file() else ""
    except UnicodeDecodeError:
        raise ErreurSync(
            f"{GITATTRIBUTES} du clone mémoire illisible : encodage non UTF-8"
        ) from None
    presentes = {ligne.strip() for ligne in actuel.splitlines()}
    manquantes = [ligne for ligne in LIGNES_GITATTRIBUTES if ligne not in presentes]
    if not manquantes:
        return False
    debut = actuel if not actuel or actuel.endswith("\n") else actuel + "\n"
    chemins.ecrire_atomique(chemin, debut + "".join(f"{ligne}\n" for ligne in manquantes))
    return True


def initialiser_depot() -> bool:
    """`.gitattributes` du clone mémoire (`* text eol=lf`, `history/*.jsonl merge=union`), sous
    verrou ; vrai s'il a été écrit. Le clone (ou le dossier) doit exister."""
    clone = _clone()
    if not clone.is_dir():
        raise ErreurSync("dossier mémoire absent : lancez d'abord la synchronisation")
    with _sous_verrou():
        return _ecrire_gitattributes(clone)


def _vider_index(clone: Path) -> None:
    if _a_ref(clone, "HEAD"):
        git_ok(["reset", "--quiet"], clone)
    else:
        git_ok(["read-tree", "--empty"], clone)


def commiter(clone: Path) -> bool:
    """Index vidé, ajout des seuls `state/ history/ flags/ .gitattributes` (sans `*.tmp`), commit
    s'il y a un changement indexé ; vrai si un commit a été créé."""
    _vider_index(clone)
    chemins_suivis = [
        nom for nom in (*DOSSIERS, GITATTRIBUTES)
        if (clone / nom).exists() or git_ok(["ls-files", "-z", "--", nom], clone)
    ]
    if not chemins_suivis:
        return False
    git_ok(["add", "--", *chemins_suivis, EXCLUSION_TMP], clone)
    if git(["diff", "--cached", "--quiet"], clone).returncode == 0:
        return False
    message = f"memoire({chemins.nom_pc()}): {_maintenant():%Y-%m-%d %H:%M}"
    git_ok(["commit", "--quiet", "-m", message], clone)
    return True


def _rebase_en_cours(clone: Path) -> bool:
    return any((clone / ".git" / nom).is_dir() for nom in ("rebase-merge", "rebase-apply"))


def _non_fusionnes(clone: Path) -> list[str]:
    sortie = git_ok(["diff", "--name-only", "--diff-filter=U", "-z"], clone)
    return sorted({p for p in sortie.split("\0") if p})


def _remettre_a_head(clone: Path, conflits: list[str]) -> None:
    git_ok(["reset", "--quiet", "--", *conflits], clone)
    suivis = set(git_ok(["ls-tree", "-z", "--name-only", "HEAD", "--", *conflits], clone)
                 .split("\0"))
    presents = [c for c in conflits if c in suivis]
    if presents:
        git_ok(["checkout", "--quiet", "HEAD", "--", *presents], clone)
    for chemin in conflits:
        if chemin not in suivis:
            (clone / chemin).unlink(missing_ok=True)


def distant_a_main(clone: Path) -> bool:
    """Vrai si `main` existe sur `origin` (`ls-remote --exit-code` : 2 = absente)."""
    resultat = git(["ls-remote", "--quiet", "--exit-code", "--heads", "origin", BRANCHE], clone)
    if resultat.returncode == 2:
        return False
    if resultat.returncode != 0:
        raise ErreurGit("git ls-remote a échoué : dépôt mémoire injoignable")
    return True


def recuperer(clone: Path) -> bool:
    """Réseau, hors verrou : `git fetch origin main` ; faux si `main` n'existe pas encore."""
    if not distant_a_main(clone):
        return False
    if git(["fetch", "--quiet", "origin", BRANCHE], clone).returncode != 0:
        raise ErreurGit("git fetch a échoué : dépôt mémoire injoignable")
    return True


def integrer(clone: Path) -> None:
    """Local, sous verrou : `git rebase --autostash origin/main` (après `recuperer`).

    Rebase en conflit : `rebase --abort`, puis `ConflitSync` (le clone reste sur ses commits).
    Autostash réappliqué en conflit (git sort 0, ou non nul hors rebase selon la version) :
    fichiers remis à `HEAD`, modifications locales gardées dans le stash, puis `ConflitSync`.
    """
    distant = f"refs/remotes/origin/{BRANCHE}"
    if not _a_ref(clone, "HEAD"):  # clone d'un dépôt vide qu'un autre PC a rempli depuis
        git_ok(["checkout", "--quiet", "-B", BRANCHE, distant], clone)
        return
    resultat = git(["rebase", "--quiet", "--autostash", distant], clone)
    if resultat.returncode != 0 and _rebase_en_cours(clone):
        git_ok(["rebase", "--abort"], clone)
        raise ConflitSync(
            "conflit entre ce PC et le dépôt mémoire : rebase abandonné, commit local conservé, "
            "résolution manuelle nécessaire dans le clone"
        )
    try:
        conflits = _non_fusionnes(clone)
    except ErreurGit:
        if resultat.returncode == 0:
            raise
        conflits = []
    if conflits:
        _remettre_a_head(clone, conflits)
        git_ok(["reset", "--quiet"], clone)
        raise ConflitSync(
            "conflit entre les modifications locales et le dépôt mémoire : elles sont "
            "gardées dans le stash git du clone (git stash list)"
        )
    if resultat.returncode != 0:
        raise ErreurGit("git rebase a échoué : clone mémoire invalide")


def a_pousser(clone: Path) -> bool:
    """Vrai si `HEAD` porte des commits absents de `origin/main`."""
    if not _a_ref(clone, "HEAD"):
        return False
    distant = f"refs/remotes/origin/{BRANCHE}"
    if not _a_ref(clone, distant):
        return True
    return git_ok(["rev-list", "--count", f"{distant}..HEAD"], clone).strip() != "0"


class _NonFastForward(Exception):
    pass


def pousser(clone: Path) -> None:
    """`git push origin main` sans force ; `_NonFastForward` si le distant a avancé.

    Refus reconnu sans lire le texte de git : `fetch`, puis `origin/main` non ancêtre de `HEAD`.
    """
    if git(["push", "--quiet", "origin", BRANCHE], clone).returncode == 0:
        return
    if git(["fetch", "--quiet", "origin", BRANCHE], clone).returncode == 0:
        distant = f"refs/remotes/origin/{BRANCHE}"
        if git(["merge-base", "--is-ancestor", distant, "HEAD"], clone).returncode == 1:
            raise _NonFastForward
    raise ErreurGit("git push a échoué : dépôt mémoire injoignable")


# --- Synchronisation ------------------------------------------------------------------------


def _depot() -> str:
    try:
        return chemins.depot_memoire()
    except chemins.ErreurConfiguration as exc:
        raise ConfigurationMemoire(stockage.message_configuration(exc)) from None


def _clone() -> Path:
    try:
        return chemins.memoire()
    except chemins.ErreurConfiguration as exc:
        raise ConfigurationMemoire(stockage.message_configuration(exc)) from None


def synchroniser(*, pull_seul: bool = False) -> Resultat:
    """Synchro séquentielle du clone mémoire (voir le module) ; `ErreurSync` en cas de refus."""
    depot = _depot()
    clone = _clone()
    resultat = Resultat()
    if not est_clone(clone):
        controler(clone, depot)
        cloner(clone, depot)
        resultat.clone = True
    verifier_clone(clone)  # lecture seule : refus avant tout réseau (revérifié sous verrou)
    controler(clone, depot)
    resultat.tire = recuperer(clone)  # réseau : hors verrou
    with _sous_verrou():
        verifier_clone(clone)
        if not pull_seul:
            _ecrire_gitattributes(clone)
            refuser_liens(clone)
            stockage.retirer_flags_vides()  # jamais de flag vide commité
            resultat.commit = commiter(clone)
        if resultat.tire:
            integrer(clone)
        if pull_seul:
            _ecrire_gitattributes(clone)
    if not pull_seul and a_pousser(clone):
        _pousser_avec_essais(clone, depot, resultat)
    resultat.message = _message(resultat, pull_seul)
    return resultat


def _pousser_avec_essais(clone: Path, depot: str, resultat: Resultat) -> None:
    while True:
        resultat.essais += 1
        controler(clone, depot)  # juste avant le push
        try:
            pousser(clone)
        except _NonFastForward:
            if resultat.essais >= ESSAIS_PUSH:
                raise PushRefuse(
                    f"push refusé {ESSAIS_PUSH} fois : le dépôt mémoire avance plus vite que ce "
                    "PC, relancez la synchronisation"
                ) from None
            _attendre(_pause())
            controler(clone, depot)  # avant le fetch
            recuperer(clone)  # réseau : hors verrou
            with _sous_verrou():
                verifier_clone(clone)
                integrer(clone)
            continue
        resultat.pousse = True
        return


def _message(resultat: Resultat, pull_seul: bool) -> str:
    parties = []
    if resultat.clone:
        parties.append("clone mémoire créé")
    parties.append("dépôt mémoire tiré" if resultat.tire else "dépôt mémoire encore vide")
    if not pull_seul:
        parties.append("modifications commitées" if resultat.commit else "rien à commiter")
        if resultat.pousse:
            parties.append(f"poussé ({resultat.essais} essai{'s' if resultat.essais > 1 else ''})")
        else:
            parties.append("rien à pousser")
    return "Synchronisation de la mémoire : " + ", ".join(parties) + "."
