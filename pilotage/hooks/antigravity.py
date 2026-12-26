"""Adaptateur de hooks Antigravity (`SessionStart`, `PreInvocation`, `Stop`).

Lancé en `python -I -S pilotage/hooks/antigravity.py [--event <nom>]`, sort toujours avec 0 et
écrit toujours un objet JSON ASCII/UTF-8 valide sur stdout (`{}` par défaut ou `injectSteps` sur
`SessionStart`). Stdlib seule, aucun appel réseau.
"""

from __future__ import annotations

import json
import os
import sys

EVENEMENT_DEFAUT = "Antigravity"
VIDE = b"{}"


def _est_desactive() -> bool:
    surcharge = os.environ.get("PILOTAGE_RACINE_LOCALE", "")
    if surcharge:
        desactive = os.path.join(os.path.abspath(surcharge), "installation", "desactive")
    else:
        desactive = os.path.join(os.path.expanduser("~"), ".claude", "pilotage", "desactive")
    return os.path.exists(desactive)


def _est_sous_agent(payload: dict) -> bool:
    conv = payload.get("conversationId")
    racine = payload.get("rootConversationId")
    return bool(racine and conv and racine != conv)


def _cwd(payload: dict) -> str | None:
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd:
        return cwd
    espaces = payload.get("workspacePaths")
    if isinstance(espaces, list) and espaces and isinstance(espaces[0], str) and espaces[0]:
        return espaces[0]
    return None


def _adapter_session_start(payload: dict) -> dict | None:
    if _est_sous_agent(payload):
        return None
    session_id = payload.get("conversationId")
    cwd = _cwd(payload)
    if not isinstance(session_id, str) or not session_id or not cwd:
        return None
    return {"session_id": session_id, "cwd": cwd}


def _adapter_pre_invocation(payload: dict) -> dict | None:
    if _est_sous_agent(payload):
        return None
    try:
        if int(payload.get("invocationNum") or 0) != 0:
            return None
    except (TypeError, ValueError):
        return None
    session_id = payload.get("conversationId")
    if not isinstance(session_id, str) or not session_id:
        return None
    entree = payload.get("lastUserInput")
    return {"session_id": session_id, "prompt": entree if isinstance(entree, str) else ""}


def _adapter_stop(payload: dict) -> dict | None:
    if _est_sous_agent(payload):
        return None
    session_id = payload.get("conversationId")
    if not isinstance(session_id, str) or not session_id:
        return None
    message = payload.get("lastAssistantMessage")
    if not isinstance(message, str):
        message = payload.get("last_assistant_message")
    return {
        "session_id": session_id,
        "last_assistant_message": message if isinstance(message, str) else "",
    }


def _assembler_injection(ctx) -> tuple[str, list[str]]:
    from pilotage.hooks import cycle
    from pilotage.noyau import cadrage

    regle = cycle.lire_regle()
    blocs = [regle] if regle else []
    nonce_note = cycle._nonce()
    bloc_note = cycle._bloc_note(ctx, nonce_note)
    if bloc_note and cycle._unites_avec_suite(blocs) + cadrage.unites_utf16(bloc_note) <= (
        cycle.BORNE_CONTEXTE
    ):
        blocs.append(bloc_note)
    reste = cycle.BORNE_CONTEXTE - cycle._unites_avec_suite(blocs)
    messages, retenus = cycle._bloc_messages(ctx, cycle._nonce(nonce_note), reste)
    if messages:
        blocs.append(messages)
    return (cycle._assembler(blocs), retenus) if blocs else ("", [])


def traiter(payload: dict, evenement_force: str | None = None) -> dict:
    """Traite un payload Antigravity et renvoie l'objet JSON à émettre sur stdout."""
    from pilotage.hooks import _commun, boite, cycle, tour

    evenement = evenement_force or str(payload.get("hookEventName") or "")
    if evenement == "SessionStart":
        adapte = _adapter_session_start(payload)
        if adapte is None:
            return {}
        ctx = _commun.contexte(adapte)
        if ctx is None:
            return {}
        try:
            cycle._ecrire_etat_de_demarrage(ctx)
        except BaseException as erreur:  # noqa: BLE001 - l'injection reste émise
            _commun.journaliser("SessionStart", erreur)
        contexte, retenus = _assembler_injection(ctx)
        sortie: dict = {}
        if contexte:
            sortie = {
                "injectSteps": [{"systemMessage": {"systemMessage": contexte}}]
            }
            try:
                boite.acquitter(ctx, retenus)
            except BaseException as erreur:  # noqa: BLE001 - réémis à la session suivante
                _commun.journaliser("SessionStart", erreur)
        _commun.declencher_sync("SessionStart")
        return sortie

    if evenement == "PreInvocation":
        adapte = _adapter_pre_invocation(payload)
        if adapte is not None:
            tour.prompt_utilisateur(adapte)
        return {}

    if evenement == "Stop":
        adapte = _adapter_stop(payload)
        if adapte is not None:
            tour.fin_de_tour(adapte)
        return {}

    return {}


def _evenement_cli(argv: list[str]) -> str | None:
    if len(argv) >= 2 and argv[0] == "--event":
        return argv[1]
    return None


def main(argv: list[str] | None = None, flux=None) -> int:
    evenement = _evenement_cli(sys.argv[1:] if argv is None else argv)
    if _est_desactive():
        sys.stdout.buffer.write(VIDE)
        sys.stdout.buffer.flush()
        return 0
    racine = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if racine not in sys.path:
        sys.path.insert(0, racine)  # `-I` n'ajoute pas le dossier du script
    from pilotage.hooks import _commun

    sortie: dict = {}
    try:
        payload = _commun.lire_payload(flux)
        sortie = traiter(payload, evenement_force=evenement)
    except BaseException as erreur:  # noqa: BLE001 - jamais bloquant
        _commun.journaliser(evenement or EVENEMENT_DEFAUT, erreur)
        sortie = {}
    _commun.emettre(json.dumps(sortie, ensure_ascii=True).encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
