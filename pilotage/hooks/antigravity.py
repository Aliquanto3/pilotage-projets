"""Adaptateur de hooks Antigravity (`SessionStart`, `PreInvocation`, `Stop`).

Lancé en `python -I -S pilotage/hooks/antigravity.py --event <nom>`, sort toujours avec 0 et écrit
toujours un objet JSON sur stdout (`{}`, ou `injectSteps` sur `SessionStart`). Stdlib seule, aucun
appel réseau. Le traitement est celui des hooks Claude Code (`cycle`, `tour`, `boite`) ; seules les
différences d'Antigravity (payloads relevés sur la CLI 1.6.4) sont ici :

- la session est `conversationId` ; un sous-agent a un `rootConversationId` différent ;
- le hook est lancé par `cmd /c` : la session tourne dans le processus au-dessus du shell (et du
  lanceur de l'environnement virtuel) ;
- `Stop` ne porte pas le dernier message : il est lu dans la fin de la transcription
  (`transcriptPath`), et rien de ce fichier n'est copié hors des marqueurs (`tour.fin_de_tour`) ;
- `PreInvocation` précède chaque appel du modèle : seul le début d'un tour ouvert par la personne
  compte, pas un tour relancé par la fin d'une tâche de fond ;
- aucun événement de fin de session : l'état n'est jamais `finie`, il cesse d'être vivant avec le
  processus d'Antigravity.
"""

from __future__ import annotations

import json
import os
import sys

EVENEMENT_DEFAUT = "Antigravity"
VIDE = b"{}"
SHELLS = frozenset({"cmd.exe"})
# `.venv/Scripts/python.exe` relance le vrai interpréteur : un parent de plus, éphémère lui aussi.
LANCEURS = frozenset({"python.exe", "pythonw.exe", "py.exe"})
BORNE_TRANSCRIPTION = 1024 * 1024  # octets lus à la fin du fichier
UTILISATEUR = "USER_INPUT"
REPONSE = "PLANNER_RESPONSE"


def _est_desactive() -> bool:
    surcharge = os.environ.get("PILOTAGE_RACINE_LOCALE", "")
    if surcharge:
        desactive = os.path.join(os.path.abspath(surcharge), "installation", "desactive")
    else:
        desactive = os.path.join(os.path.expanduser("~"), ".claude", "pilotage", "desactive")
    return os.path.exists(desactive)


def _session(payload: dict) -> str | None:
    """Id de la session principale, ou `None` (absent, ou sous-agent)."""
    session = payload.get("conversationId")
    if not isinstance(session, str) or not session:
        return None
    racine = payload.get("rootConversationId")
    return None if racine and racine != session else session


def _cwd(payload: dict) -> str | None:
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd:
        return cwd
    espaces = payload.get("workspacePaths")
    if isinstance(espaces, list) and espaces and isinstance(espaces[0], str) and espaces[0]:
        return espaces[0]
    return None


def _fin_de_transcription(payload: dict) -> list[dict] | None:
    """Derniers pas de la conversation (lecture bornée), ou `None` si le fichier est illisible."""
    chemin = payload.get("transcriptPath")
    if not isinstance(chemin, str) or not chemin:
        return None
    try:
        with open(chemin, "rb") as fichier:
            debut = max(0, os.fstat(fichier.fileno()).st_size - BORNE_TRANSCRIPTION)
            fichier.seek(debut)
            lignes = fichier.read(BORNE_TRANSCRIPTION).split(b"\n")
    except OSError:
        return None
    pas = []
    for ligne in lignes[1:] if debut else lignes:  # première ligne coupée par la borne
        try:
            objet = json.loads(ligne.decode("utf-8"))
        except ValueError:
            continue
        if isinstance(objet, dict):
            pas.append(objet)
    return pas


def _dernier_message(payload: dict) -> str:
    """Réponse finale du tour ; `""` si elle est inconnue ou si le tour a été coupé avant."""
    direct = payload.get("finalModelOutput")  # au schéma d'Antigravity, vide en 1.6.4
    if isinstance(direct, str) and direct:
        return direct
    for pas in reversed(_fin_de_transcription(payload) or []):
        if pas.get("type") == UTILISATEUR:
            break
        if pas.get("type") == REPONSE:
            contenu = pas.get("content")
            return contenu if isinstance(contenu, str) else ""
    return ""


def _ouvert_par_utilisateur(payload: dict) -> bool:
    """Faux si le tour suit une réponse du modèle sans nouveau message de la personne.

    Transcription illisible : vrai (comportement des hooks Claude Code)."""
    pas = _fin_de_transcription(payload)
    if not pas:
        return True
    for objet in reversed(pas):
        if objet.get("type") == UTILISATEUR:
            return True
        if objet.get("type") == REPONSE:
            return False
    return True


def _processus() -> dict[int, tuple[int, str]]:
    """`{pid: (pid parent, exécutable)}` des processus Windows, en lecture seule."""
    import ctypes
    from ctypes import wintypes

    class Entree(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260),
        ]

    noyau32 = ctypes.WinDLL("kernel32", use_last_error=True)
    noyau32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    noyau32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    noyau32.CloseHandle.argtypes = (wintypes.HANDLE,)
    for nom in ("Process32FirstW", "Process32NextW"):
        getattr(noyau32, nom).argtypes = (wintypes.HANDLE, ctypes.POINTER(Entree))
        getattr(noyau32, nom).restype = wintypes.BOOL
    cliche = noyau32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if cliche is None or cliche == ctypes.c_void_p(-1).value:
        return {}
    trouves = {}
    try:
        entree = Entree()
        entree.dwSize = ctypes.sizeof(Entree)
        suite = noyau32.Process32FirstW(cliche, ctypes.byref(entree))
        while suite:
            trouves[entree.th32ProcessID] = (entree.th32ParentProcessID, entree.szExeFile)
            suite = noyau32.Process32NextW(cliche, ctypes.byref(entree))
    finally:
        noyau32.CloseHandle(cliche)
    return trouves


def _pid_session() -> int:
    """Pid du processus d'Antigravity : premier ancêtre au-dessus du lanceur Python et du
    shell du hook."""
    parent = os.getppid()
    if sys.platform != "win32":
        return parent
    try:
        processus = _processus()
    except Exception:  # noqa: BLE001 - jamais bloquant : le parent direct reste noté
        return parent
    pid = parent
    a_sauter = SHELLS | LANCEURS
    for _ in range(5):
        au_dessus, executable = processus.get(pid, (0, ""))
        executable = executable.casefold()
        if executable not in a_sauter or au_dessus not in processus:
            break
        if executable in SHELLS:
            a_sauter = SHELLS  # au-dessus du shell, un Python n'est plus le lanceur du hook
        pid = au_dessus
    return pid


def _demarrer(payload: dict) -> tuple[dict, object]:
    from pilotage.hooks import _commun, boite, cycle

    session = _session(payload)
    cwd = _cwd(payload)
    if session is None or cwd is None:
        return {}, None
    ctx = _commun.contexte({"session_id": session, "cwd": cwd})
    if ctx is None:
        return {}, None
    try:
        cycle.ecrire_etat_de_demarrage(ctx, _pid_session())
    except BaseException as erreur:  # noqa: BLE001 - l'injection reste émise
        _commun.journaliser("SessionStart", erreur)
    contexte, retenus = cycle.composer(ctx)

    def apres_emission() -> None:
        try:
            boite.acquitter(ctx, retenus)
        except BaseException as erreur:  # noqa: BLE001 - réémis à la session suivante
            _commun.journaliser("SessionStart", erreur)
        _commun.declencher_sync("SessionStart")

    if not contexte:
        return {}, apres_emission
    return {"injectSteps": [{"systemMessage": {"systemMessage": contexte}}]}, apres_emission


def traiter(payload: dict, evenement: str | None = None) -> tuple[dict, object]:
    """`(objet à émettre, suite à appeler une fois l'objet émis, ou None)`."""
    from pilotage.hooks import tour

    evenement = evenement or str(payload.get("hookEventName") or "")
    if evenement == "SessionStart":
        return _demarrer(payload)
    session = _session(payload)
    if session is None:
        return {}, None
    if evenement == "PreInvocation":
        # Champ absent : protojson omet les zéros.
        if not payload.get("invocationNum") and _ouvert_par_utilisateur(payload):
            tour.prompt_utilisateur({"session_id": session})
    elif evenement == "Stop":
        tour.fin_de_tour(
            {"session_id": session, "last_assistant_message": _dernier_message(payload)}
        )
    return {}, None


def _evenement_cli(argv: list[str]) -> str | None:
    if len(argv) >= 2 and argv[0] == "--event":
        return argv[1]
    return None


def main(argv: list[str] | None = None, flux=None) -> int:
    evenement = _evenement_cli(sys.argv[1:] if argv is None else argv)
    sortie: dict = {}
    suite = None
    _commun = None
    try:
        if not _est_desactive():
            racine = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            if racine not in sys.path:
                sys.path.insert(0, racine)  # `-I` n'ajoute pas le dossier du script
            from pilotage.hooks import _commun

            sortie, suite = traiter(_commun.lire_payload(flux), evenement)
    except BaseException as erreur:  # noqa: BLE001 - jamais bloquant
        if _commun is not None:
            _commun.journaliser(evenement or EVENEMENT_DEFAUT, erreur)
    try:
        sys.stdout.buffer.write(json.dumps(sortie).encode("ascii") if sortie else VIDE)
        sys.stdout.buffer.flush()
    except BaseException as erreur:  # noqa: BLE001 - rien d'émis : rien d'acquitté
        if _commun is not None:
            _commun.journaliser(evenement or EVENEMENT_DEFAUT, erreur)
        return 0
    if suite is not None:
        suite()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
