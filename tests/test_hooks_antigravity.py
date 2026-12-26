"""Tests de l'adaptateur de hooks Antigravity (`pilotage/hooks/antigravity.py`)."""

import io
import json
import os
import subprocess
import sys
from pathlib import Path

from pilotage import chemins
from pilotage.hooks import _commun, antigravity

SESSION_ID = "11111111-2222-3333-4444-555555555555"
SUB_ID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
RACINE_DEPOT = Path(__file__).resolve().parent.parent


def _preparer_projet(tmp_path: Path, nom: str = "demo") -> Path:
    github = chemins.racine_github()
    projet = github / nom
    projet.mkdir(parents=True, exist_ok=True)
    (projet / ".git").mkdir(exist_ok=True)
    (projet / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    chemins.racine_installation().mkdir(parents=True, exist_ok=True)
    table = chemins.table_dossiers()
    table.parent.mkdir(parents=True, exist_ok=True)
    table.write_text(
        json.dumps({"schema": 1, "dossiers": {nom: nom}}),
        encoding="utf-8",
    )
    return projet


def _etat_session(nom: str = "demo", session: str = SESSION_ID) -> dict | None:
    chemin = chemins.attente() / "etat" / nom / _commun.nom_pc() / f"{session}.json"
    return _commun.lire_etat(chemin)


def test_session_start_cree_etat_et_injecte_regle(tmp_path):
    projet = _preparer_projet(tmp_path)
    (chemins.racine_installation() / "regle-marqueur.md").write_text(
        "Consigne test\n", encoding="utf-8", newline="\n"
    )
    sortie = antigravity.traiter(
        {
            "hookEventName": "SessionStart",
            "conversationId": SESSION_ID,
            "workspacePaths": [str(projet)],
            "cwd": str(projet),
        }
    )
    etat = _etat_session()
    assert etat is not None
    assert etat["projet"] == "demo"
    assert etat["statut"] == "active"
    assert etat["branche"] == "main"
    assert sortie == {
        "injectSteps": [{"systemMessage": {"systemMessage": "Consigne test\n"}}]
    }


def test_session_start_ignore_sous_agent(tmp_path):
    projet = _preparer_projet(tmp_path)
    sortie = antigravity.traiter(
        {
            "hookEventName": "SessionStart",
            "conversationId": SUB_ID,
            "rootConversationId": SESSION_ID,
            "cwd": str(projet),
        }
    )
    assert sortie == {}
    assert _etat_session(session=SUB_ID) is None


def test_pre_invocation_uniquement_au_debut_du_tour(tmp_path):
    projet = _preparer_projet(tmp_path)
    antigravity.traiter(
        {"hookEventName": "SessionStart", "conversationId": SESSION_ID, "cwd": str(projet)}
    )
    # Appel intermédiaire (invocationNum > 0) : ignoré
    assert (
        antigravity.traiter(
            {
                "hookEventName": "PreInvocation",
                "conversationId": SESSION_ID,
                "invocationNum": 2,
                "lastUserInput": "suite",
            }
        )
        == {}
    )
    assert "dernier_prompt" not in _etat_session()

    # Début du tour (invocationNum == 0) : met à jour dernier_prompt
    assert (
        antigravity.traiter(
            {
                "hookEventName": "PreInvocation",
                "conversationId": SESSION_ID,
                "invocationNum": 0,
                "lastUserInput": "bonjour",
            }
        )
        == {}
    )
    etat = _etat_session()
    assert etat is not None and "dernier_prompt" in etat and etat["statut"] == "active"


def test_stop_met_a_jour_dernier_tour_et_renvoie_objet_vide(tmp_path):
    projet = _preparer_projet(tmp_path)
    antigravity.traiter(
        {"hookEventName": "SessionStart", "conversationId": SESSION_ID, "cwd": str(projet)}
    )
    sortie = antigravity.traiter(
        {
            "hookEventName": "Stop",
            "conversationId": SESSION_ID,
            "terminationReason": "NO_TOOL_CALL",
            "fullyIdle": True,
        }
    )
    assert sortie == {}
    etat = _etat_session()
    assert etat is not None and "dernier_tour" in etat


def test_execution_cli_isolee_et_desactive(tmp_path):
    script = RACINE_DEPOT / "pilotage" / "hooks" / "antigravity.py"
    env = os.environ.copy()
    env["PILOTAGE_RACINE_LOCALE"] = str(tmp_path / "locale")

    # Payload invalide : échoue ouvert avec {} et code 0
    res = subprocess.run(
        [sys.executable, "-I", "-S", str(script)],
        input=b"not-json",
        capture_output=True,
        env=env,
        check=False,
    )
    assert res.returncode == 0
    assert json.loads(res.stdout.decode("utf-8")) == {}

    # Interrupteur `desactive` : sort immédiatement avec {} et code 0
    marqueur = tmp_path / "locale" / "installation" / "desactive"
    marqueur.parent.mkdir(parents=True, exist_ok=True)
    marqueur.write_text("", encoding="utf-8")
    res2 = subprocess.run(
        [sys.executable, "-I", "-S", str(script), "--event", "SessionStart"],
        input=json.dumps({"conversationId": SESSION_ID, "cwd": str(tmp_path)}).encode("utf-8"),
        capture_output=True,
        env=env,
        check=False,
    )
    assert res2.returncode == 0
    assert json.loads(res2.stdout.decode("utf-8")) == {}


def test_main_flux_in_process():
    buf = io.BytesIO(b'{"hookEventName": "Inconnu"}')
    assert antigravity.main(argv=[], flux=buf) == 0
