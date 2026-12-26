"""Adaptateur de hooks Antigravity et installation du plugin (payloads relevés sur la CLI 1.6.4)."""

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from pilotage import chemins
from pilotage.hooks import _commun, antigravity, boite, cycle
from pilotage.installation import antigravity as installation
from pilotage.installation import cli, fusion

SESSION_ID = "11111111-2222-3333-4444-555555555555"
SOUS_AGENT = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
RACINE_DEPOT = Path(__file__).resolve().parent.parent
SCRIPT = RACINE_DEPOT / "pilotage" / "hooks" / "antigravity.py"
ATTENTE = '<!-- pilotage: action=attend-utilisateur | type=choix | quoi="Choisir la suite" -->'
UTILISATEUR = {"type": "USER_INPUT", "content": "bonjour"}
SYSTEME = {"type": "SYSTEM_MESSAGE", "content": "contexte"}
OUTILS = {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command"}]}


def _reponse(texte: str) -> dict:
    return {"type": "PLANNER_RESPONSE", "content": texte}


@pytest.fixture
def projet():
    dossier = chemins.racine_github() / "demo"
    (dossier / ".git").mkdir(parents=True)
    (dossier / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    chemins.racine_installation().mkdir(parents=True, exist_ok=True)
    table = chemins.table_dossiers()
    table.parent.mkdir(parents=True, exist_ok=True)
    table.write_text(json.dumps({"schema": 1, "dossiers": {"demo": "demo"}}), encoding="utf-8")
    return dossier


@pytest.fixture
def transcription(tmp_path):
    chemin = tmp_path / "transcript_full.jsonl"

    def ecrire(*pas: dict) -> str:
        chemin.write_text("".join(json.dumps(p) + "\n" for p in pas), encoding="utf-8")
        return str(chemin)

    return ecrire


def _jouer(evenement: str, projet: Path, session: str = SESSION_ID, **champs) -> dict:
    payload = {
        "hookEventName": evenement, "conversationId": session, "rootConversationId": SESSION_ID,
        "workspacePaths": [str(projet)], "cwd": str(projet), "lastUserInput": "bonjour", **champs,
    }
    sortie, suite = antigravity.traiter(payload)
    if suite is not None:
        suite()
    return sortie


def _etat(session: str = SESSION_ID) -> dict | None:
    return _commun.lire_etat(
        chemins.attente() / "etat" / "demo" / _commun.nom_pc() / f"{session}.json"
    )


def test_session_start_cree_l_etat_et_injecte_la_regle(projet):
    (chemins.racine_installation() / "regle-marqueur.md").write_text(
        "Consigne test\n", encoding="utf-8", newline="\n"
    )
    sortie = _jouer("SessionStart", projet)
    etat = _etat()
    assert (etat["projet"], etat["statut"], etat["branche"]) == ("demo", "active", "main")
    assert sortie == {"injectSteps": [{"systemMessage": {"systemMessage": "Consigne test\n"}}]}


@pytest.mark.parametrize("evenement", ["SessionStart", "PreInvocation", "Stop"])
def test_sous_agent_sans_effet(projet, evenement):
    assert _jouer(evenement, projet, session=SOUS_AGENT) == {}
    assert _etat(SOUS_AGENT) is None


def test_stop_lit_l_attente_dans_la_transcription(projet, transcription):
    _jouer("SessionStart", projet)
    chemin = transcription(UTILISATEUR, OUTILS, _reponse(f"Fait.\n{ATTENTE}"))
    assert _jouer("Stop", projet, transcriptPath=chemin, terminationReason="NO_TOOL_CALL") == {}
    etat = _etat()
    assert etat["statut"] == "attente"
    assert (etat["attente"]["type"], etat["attente"]["quoi"]) == ("choix", "Choisir la suite")
    assert "dernier_tour" in etat


@pytest.mark.parametrize("pas", [
    [_reponse(ATTENTE), UTILISATEUR],  # message d'un tour précédent
    [UTILISATEUR, _reponse(ATTENTE), OUTILS],  # tour coupé pendant un appel d'outil
    [],
])
def test_stop_ignore_un_message_qui_n_est_pas_la_reponse_finale(projet, transcription, pas):
    _jouer("SessionStart", projet)
    _jouer("Stop", projet, transcriptPath=transcription(*pas))
    assert _etat()["statut"] == "active" and "dernier_tour" in _etat()


def test_stop_sans_transcription_et_champ_direct(projet, tmp_path):
    _jouer("SessionStart", projet)
    _jouer("Stop", projet, transcriptPath=str(tmp_path / "absent.jsonl"))
    assert _etat()["statut"] == "active"
    _jouer("Stop", projet, finalModelOutput=ATTENTE)
    assert _etat()["statut"] == "attente"


def test_transcription_longue_lue_par_la_fin(projet, transcription, monkeypatch):
    monkeypatch.setattr(antigravity, "BORNE_TRANSCRIPTION", 400)
    _jouer("SessionStart", projet)
    chemin = transcription(UTILISATEUR, _reponse("é" * 2000), _reponse(ATTENTE))
    _jouer("Stop", projet, transcriptPath=chemin)
    assert _etat()["statut"] == "attente"


def test_pre_invocation_efface_l_attente_sur_un_message_de_la_personne(projet, transcription):
    _jouer("SessionStart", projet)
    pose = transcription(UTILISATEUR, _reponse(ATTENTE))
    _jouer("Stop", projet, transcriptPath=pose)
    # appel intermédiaire du même tour
    nouveau = [UTILISATEUR, _reponse(ATTENTE), UTILISATEUR, SYSTEME]
    _jouer("PreInvocation", projet, invocationNum=2, transcriptPath=transcription(*nouveau))
    assert _etat()["statut"] == "attente"
    # tour relancé par une tâche de fond : aucun message depuis la réponse
    relance = transcription(UTILISATEUR, _reponse(ATTENTE), SYSTEME)
    _jouer("PreInvocation", projet, invocationNum=0, transcriptPath=relance)
    assert _etat()["statut"] == "attente"
    _jouer("PreInvocation", projet, invocationNum=0, transcriptPath=transcription(*nouveau))
    assert _etat()["statut"] == "active" and "dernier_prompt" in _etat()


def test_messages_acquittes_apres_l_emission_seulement(projet, monkeypatch, capsysbinary):
    monkeypatch.setattr(cycle, "composer", lambda ctx: ("message", ["id-1"]))
    acquittes = []
    monkeypatch.setattr(boite, "acquitter", lambda ctx, ids: acquittes.extend(ids))
    octets = json.dumps({"conversationId": SESSION_ID, "cwd": str(projet)}).encode()

    class Fermee:
        def write(self, _octets):
            raise OSError("fermé")

    with monkeypatch.context() as m:
        m.setattr(sys, "stdout", type("Sortie", (), {"buffer": Fermee()})())
        assert antigravity.main(["--event", "SessionStart"], io.BytesIO(octets)) == 0
    assert acquittes == []
    assert antigravity.main(["--event", "SessionStart"], io.BytesIO(octets)) == 0
    assert acquittes == ["id-1"]
    assert b"message" in capsysbinary.readouterr().out


def test_pid_de_session_saute_les_shells(monkeypatch):
    monkeypatch.setattr(antigravity.sys, "platform", "win32")
    monkeypatch.setattr(antigravity.os, "getppid", lambda: 30)
    table = {30: (20, "CMD.EXE"), 20: (10, "agy.exe"), 10: (1, "explorer.exe")}
    monkeypatch.setattr(antigravity, "_processus", lambda: table)
    assert antigravity._pid_session() == 20
    venv = {30: (25, "python.exe"), 25: (20, "cmd.exe"), 20: (10, "python.exe"), 10: (1, "x")}
    monkeypatch.setattr(antigravity, "_processus", lambda: venv)
    assert antigravity._pid_session() == 20
    monkeypatch.setattr(antigravity, "_processus", lambda: {30: (20, "agy.exe")})
    assert antigravity._pid_session() == 30
    monkeypatch.setattr(antigravity, "_processus", lambda: 1 / 0)
    assert antigravity._pid_session() == 30


@pytest.mark.skipif(sys.platform != "win32", reason="cliché des processus : Windows")
def test_cliche_des_processus_reels():
    assert antigravity._processus()[os.getpid()][0] == os.getppid()


def _installer(tmp_path, dossier: Path, racine: Path = RACINE_DEPOT) -> int:
    return cli.main([
        "--settings", str(tmp_path / "settings.json"), "--python", sys.executable,
        "--racine", str(racine), "--antigravity", str(dossier),
    ])


def test_installation_du_plugin(tmp_path, capsys):
    dossier = tmp_path / "config"
    assert _installer(tmp_path, dossier) == 0  # Antigravity absent : rien créé
    assert not dossier.exists()
    (dossier / "plugins" / "autre").mkdir(parents=True)
    assert _installer(tmp_path, dossier) == 0
    plugin = dossier / "plugins" / "pilotage-projets"
    assert json.loads((plugin / "plugin.json").read_text("utf-8"))["name"] == "pilotage-projets"
    hooks = json.loads((plugin / "hooks.json").read_text("utf-8"))["pilotage-projets"]
    assert list(hooks) == ["SessionStart", "PreInvocation", "Stop"]
    for evenement, (entree,) in hooks.items():
        assert "{{" not in entree["command"]
        assert entree["command"].endswith(f'antigravity.py" --event {evenement}')
    capsys.readouterr()
    assert _installer(tmp_path, dossier) == 0
    assert "pilotage-projets : déjà à jour" in capsys.readouterr().out
    assert installation.installer(dossier, sys.executable, str(RACINE_DEPOT), desactive=True)
    assert json.loads((plugin / "hooks.json").read_text("utf-8")) == {}


def test_installation_refusee_sans_script(tmp_path):
    (tmp_path / "config").mkdir()
    with pytest.raises(fusion.ErreurInstallation, match="runtime incomplet"):
        installation.installer(tmp_path / "config", sys.executable, str(tmp_path))
    assert not (tmp_path / "config" / "plugins").exists()


@pytest.mark.skipif(sys.platform != "win32", reason="cmd.exe")
def test_commandes_installees_sous_cmd(tmp_path, projet, transcription):
    """Forme relevée sur Antigravity : `cmd /s /c "<commande>"` ; l'état écrit fait foi."""
    dossier = tmp_path / "config"
    dossier.mkdir()
    installation.installer(dossier, sys.executable, str(RACINE_DEPOT))
    hooks = json.loads(
        (dossier / "plugins" / "pilotage-projets" / "hooks.json").read_text("utf-8")
    )
    payload = json.dumps({
        "conversationId": SESSION_ID, "rootConversationId": SESSION_ID, "cwd": str(projet),
        "transcriptPath": transcription(UTILISATEUR, _reponse(ATTENTE)),
    }).encode("utf-8")
    for evenement, statut in (("SessionStart", "active"), ("Stop", "attente")):
        commande = hooks["pilotage-projets"][evenement][0]["command"]
        res = subprocess.run(
            f'cmd /s /c "{commande}"', input=payload, capture_output=True, check=False, timeout=30
        )
        assert (res.returncode, res.stdout, res.stderr) == (0, b"{}", b"")
        assert _etat()["statut"] == statut
    assert _etat()["pid"] == os.getpid()  # le processus qui a lancé cmd, pas cmd


def test_script_toujours_ouvert(tmp_path):
    def lancer(octets: bytes, *args: str) -> dict:
        res = subprocess.run([sys.executable, "-I", "-S", str(SCRIPT), *args], input=octets,
                             capture_output=True, check=False, timeout=30)
        assert (res.returncode, res.stderr) == (0, b"")
        return json.loads(res.stdout)

    assert lancer(b"not-json") == {}
    assert lancer(b'{"hookEventName": "Inconnu", "conversationId": "x"}') == {}
    marqueur = chemins.fichier_desactive()
    marqueur.parent.mkdir(parents=True, exist_ok=True)
    marqueur.write_text("", encoding="utf-8")
    assert lancer(b"{}", "--event", "SessionStart") == {}
