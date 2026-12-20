"""Jeu de démo (`outils/jeu_demo.py`) et mode démo du serveur (story 6.4, partie A).

Tout sous `tmp_path` : le jeu est construit, lu par le vrai `GET /api/etat`, jamais par un
processus. Les processus (`Popen`, `subprocess`) sont remplacés par des doubles qui échouent.
"""

import http.client
import importlib.util
import json
import os
import re
import socket
import subprocess
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest

from pilotage import chemins
from pilotage.noyau import schemas
from pilotage.scan import inventaire, processus
from pilotage.scan import verrou as impl_verrou
from pilotage.serveur import cli, enfants, mutations, rapport, relance, routes, suivi
from pilotage.serveur import etat as serveur_etat

CHEMIN = Path(__file__).resolve().parent.parent / "outils" / "jeu_demo.py"
_spec = importlib.util.spec_from_file_location("jeu_demo", CHEMIN)
outil = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(outil)

QUOI_PIEGES = (
    "<img src=x onerror=\"document.title='XSS'\">",
    "javascript:document.title='XSS'",
    "\"><svg onload=\"document.title='XSS'\">",
)


@pytest.fixture(autouse=True)
def reinitialise(monkeypatch, tmp_path):
    # mutex propre au test : un vrai scan ou une vraie synchro du poste ne fausse rien
    monkeypatch.setenv(
        impl_verrou.VARIABLE_NOM, rf"Local\pilotage-test-demo-{abs(hash(str(tmp_path)))}"
    )
    enfants.reinitialiser()
    relance.reinitialiser()
    yield
    enfants.reinitialiser()
    relance.reinitialiser()


@pytest.fixture
def aucun_processus(monkeypatch):
    """Tout lancement échoue : `enfants.popen`, `subprocess.Popen`, `subprocess.run`."""
    appels = []

    def interdit(*args, **options):
        appels.append((args, options))
        raise AssertionError("processus lancé en mode démo")

    monkeypatch.setattr(enfants, "popen", interdit)
    monkeypatch.setattr(subprocess, "Popen", interdit)
    monkeypatch.setattr(subprocess, "run", interdit)
    return appels


def _demo(tmp_path, monkeypatch, variante="accueil", mode_demo=True):
    """Construit le jeu sous `tmp_path/demo` puis pointe l'environnement dessus (pc-a)."""
    dossier = tmp_path / "demo"
    outil.construire(dossier, variante)
    monkeypatch.setenv(chemins.VARIABLE_RACINE, str(dossier))
    monkeypatch.setenv("COMPUTERNAME", "pc-a")
    monkeypatch.setenv(chemins.VARIABLE_PROPRIETAIRE, outil.PROPRIETAIRE)
    monkeypatch.setenv(chemins.VARIABLE_DEPOT_DONNEES, outil.DEPOT_DONNEES)
    if mode_demo:
        monkeypatch.setenv(chemins.VARIABLE_DEMO, "1")
    else:
        monkeypatch.delenv(chemins.VARIABLE_DEMO, raising=False)
    return dossier


@pytest.fixture
def accueil(tmp_path, monkeypatch):
    return _demo(tmp_path, monkeypatch)


@pytest.fixture
def echecs(tmp_path, monkeypatch):
    return _demo(tmp_path, monkeypatch, "echecs")


def _donnees():
    reponse = serveur_etat.etat({}, b"")
    assert reponse.statut == 200
    return reponse.donnees


def _noms(donnees, action):
    return [c["nom"] for c in donnees["colonnes"][action]]


def _corrige(dossier):
    """`{section: [projets]}` lu dans `corrige.md` (lignes `- projet-x : …` des sections `##`)."""
    sections, courante = {}, None
    for ligne in (dossier / "corrige.md").read_text(encoding="utf-8").splitlines():
        titre = re.match(r"## (.+?)(?: \(\d+\))?$", ligne)
        if titre:
            courante = titre.group(1)
            sections[courante] = []
        elif courante and (projet := re.match(r"- (projet-[a-z]) : ", ligne)):
            sections[courante].append(projet.group(1))
    return sections


# --- mode_demo ------------------------------------------------------------------------------


def test_mode_demo_faux_sans_racine_surchargee(monkeypatch):
    monkeypatch.setenv(chemins.VARIABLE_DEMO, "1")
    monkeypatch.delenv(chemins.VARIABLE_RACINE)
    assert chemins.mode_demo() is False  # ignorée sans erreur


def test_mode_demo_vrai_seulement_avec_demo_1_et_racine(monkeypatch):
    monkeypatch.delenv(chemins.VARIABLE_DEMO, raising=False)
    assert chemins.mode_demo() is False
    for valeur in ("0", "", "true", "11", " 1"):
        monkeypatch.setenv(chemins.VARIABLE_DEMO, valeur)
        assert chemins.mode_demo() is False, valeur
    monkeypatch.setenv(chemins.VARIABLE_DEMO, "1")
    assert chemins.mode_demo() is True


# --- Contenu de l'accueil -------------------------------------------------------------------


def test_colonnes_de_l_accueil_conformes_au_corrige(accueil):
    donnees = _donnees()
    assert {a: len(c) for a, c in donnees["colonnes"].items()} == {
        "attend-utilisateur": 3, "a-relancer": 3, "tourne": 1, "rien-a-faire": 5,
    }
    # Attend : plus ancienne attente d'abord ; À relancer : plus ancien dernier tour d'abord
    assert _noms(donnees, "attend-utilisateur") == ["projet-a", "projet-b", "projet-c"]
    assert _noms(donnees, "a-relancer") == ["projet-e", "projet-f", "projet-g"]
    assert _noms(donnees, "tourne") == ["projet-d"]
    assert sorted(_noms(donnees, "rien-a-faire")) == [
        "projet-h", "projet-i", "projet-j", "projet-k", "projet-l",
    ]
    corrige = _corrige(accueil)
    assert corrige["Attend"] == _noms(donnees, "attend-utilisateur")
    assert sorted(corrige["À relancer"]) == sorted(_noms(donnees, "a-relancer"))
    assert corrige["Tourne"] == _noms(donnees, "tourne")
    assert sorted(corrige["Rien à faire"]) == sorted(_noms(donnees, "rien-a-faire"))


def test_cartes_de_l_accueil_attentes_familles_et_comptes(accueil):
    donnees = _donnees()
    cartes = {c["nom"]: c for c in donnees["cartes"]}
    assert len(cartes) == 12
    a, b, c = cartes["projet-a"], cartes["projet-b"], cartes["projet-c"]
    assert (a["type"], a["quoi"]) == ("choix", "Choisir le schéma de migration")
    assert a["vieillissante"] is True  # commencée la veille (plus de 8 h)
    assert (b["type"], b["quoi"], b["vieillissante"]) == (
        "test", "Lancer la suite sous Windows et dire ce qui échoue", False,
    )
    assert (c["type"], c["quoi"]) == ("a-qualifier", "")  # « à qualifier », sans *quoi*
    assert a["pc"] == b["pc"] == c["pc"] == "pc-a"
    assert {n: cartes[n]["famille"] for n in ("projet-e", "projet-f", "projet-g")} == {
        "projet-e": "arretee", "projet-f": "sans-nouvelles", "projet-g": "pause-a-revoir",
    }
    assert [cartes[n]["famille"] for n in ("projet-h", "projet-i", "projet-j", "projet-k")] == [
        "stable"] * 4
    assert cartes["projet-l"]["famille"] == "pause"
    assert cartes["projet-k"]["clone_ici"] is False
    assert cartes["projet-k"]["depot_de"]["pc"] == "pc-b"
    assert donnees["comptes"]["stables"] == 4
    assert donnees["comptes"]["pcs_tourne"] == {"pc-a": 1}
    assert donnees["alertes"] == []  # variante accueil : aucun bandeau
    assert donnees["comptes"]["types"] == {"a-qualifier": 1, "choix": 1, "test": 1}
    assert [f["pc"] for f in donnees["fraicheur"]] == ["pc-a", "pc-b"]
    assert donnees["chantiers_connus"] == ["chantier-deux", "chantier-trois", "chantier-un"]


def test_sessions_de_l_accueil(accueil):
    detail = _donnees()["details"]
    e = [(s["pc"], s["statut"]["code"]) for s in detail["projet-e"]["sessions"]]
    assert sorted(e) == [("pc-a", "arretee"), ("pc-a", "arretee"), ("pc-b", "sans-nouvelles")]
    (f,) = detail["projet-f"]["sessions"]
    assert (f["pc"], f["note"]) == (
        "pc-b", "Terminé : le module d'export.\nReste : brancher l'écran des réglages.",
    )
    assert detail["projet-g"]["sessions"] == []  # un projet sans session
    assert detail["projet-k"]["sessions"] == []  # non cloné ici
    assert detail["projet-l"]["pause"] is not None


def test_messages_en_attente_deposes_et_lus(accueil):
    libelles = {m["projet"]: m["libelle"] for m in suivi.messages(suivi.operations_en_attente())}
    assert libelles == {
        "projet-a": "en attente de synchro",
        "projet-b": "déposé",
        "projet-c": "lu par pc-b à 08:12",
    }


def test_reprise_et_sessions_lisent_le_jeu(accueil):
    sessions = routes_sessions("projet-e")
    assert len(sessions["sessions"]) == 3 and sessions["clone_ici"] is True
    assert sessions["proposee"] is not None
    pc = {s["session"]: s["ce_pc"] for s in sessions["sessions"]}
    assert pc[sessions["proposee"]] is True  # la plus récente de ce PC
    assert routes_sessions("projet-k")["clone_ici"] is False


def routes_sessions(projet):
    from pilotage.serveur import reprise

    reponse = reprise.sessions({"projet": projet}, b"")
    assert reponse.statut == 200
    return reponse.donnees


# --- Chaque fichier écrit est valide ---------------------------------------------------------


def _schema_de(chemin: Path, racine: Path) -> str | None:
    relatif = chemin.relative_to(racine).as_posix()
    if relatif.endswith("alertes.json"):
        return "alertes"
    if "/etat/" in relatif:
        return "session"
    if "/instantanes/" in relatif:
        return "instantane"
    if "/operations/" in relatif:
        return "operation"
    if "/boite/" in relatif:
        return "acquittement" if ".lu." in chemin.name else "message"
    if relatif == "table-dossiers.json":
        return "table_dossiers"
    return None


@pytest.mark.parametrize("variante", ["accueil", "echecs"])
def test_chaque_fichier_ecrit_passe_son_validateur(tmp_path, variante):
    dossier = outil.construire(tmp_path / "demo", variante)
    comptes = {}
    for chemin in sorted(dossier.rglob("*")):
        if not chemin.is_file() or chemin.name in ("corrige.md", "HEAD", "config"):
            continue
        if chemin.name == "projets.yaml":
            config, lecture_seule, alertes = inventaire.lire_projets(chemin)
            assert config is not None and not lecture_seule and alertes == []
            comptes["projets"] = comptes.get("projets", 0) + 1
            continue
        nom = _schema_de(chemin, dossier)
        assert nom is not None, chemin
        schemas.valider(nom, json.loads(chemin.read_text(encoding="utf-8")))
        comptes[nom] = comptes.get(nom, 0) + 1
    attendu = {"session": 9 if variante == "accueil" else 14, "instantane": 2, "operation": 1,
               "message": 2, "acquittement": 1, "table_dossiers": 1, "projets": 1}
    if variante == "echecs":
        attendu["alertes"] = 1
    assert comptes == attendu
    assert (dossier / "corrige.md").is_file()
    # aucun fichier hors de la racine du jeu, aucun nom réel
    git = dossier / "github" / "projet-a" / ".git"
    assert "https://github.com/demo-proprio/projet-a.git" in (git / "config").read_text()
    assert not (dossier / "github" / "projet-k").exists()  # non cloné ici


def test_horodatages_calcules_depuis_l_heure_de_construction(tmp_path):
    maintenant = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    dossier = tmp_path / "demo"
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv(chemins.VARIABLE_PROPRIETAIRE, outil.PROPRIETAIRE)
        outil.construire(dossier, "accueil", maintenant)
    instantane = json.loads(
        (dossier / "attente" / "instantanes" / "pc-a.json").read_text(encoding="utf-8")
    )
    assert instantane["genere_a"] == "2026-12-20T11:58:00Z"
    session = json.loads(next((dossier / "attente" / "etat" / "projet-d" / "pc-a").glob("*.json"))
                         .read_text(encoding="utf-8"))
    assert session["dernier_tour"] == "2026-12-20T11:56:00Z"
    attente = json.loads(next((dossier / "attente" / "etat" / "projet-a" / "pc-a").glob("*.json"))
                         .read_text(encoding="utf-8"))["attente"]
    debut = datetime.strptime(attente["depuis"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    assert maintenant - debut > outil.SEUIL_ATTENTE - outil.timedelta(seconds=1)  # vieillissante
    assert debut.astimezone().strftime("%H:%M") == "22:47"
    pc_b = json.loads((dossier / "donnees" / "instantanes" / "pc-b.json").read_text("utf-8"))
    assert datetime.strptime(pc_b["genere_a"], "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=UTC).astimezone().strftime("%H:%M") == "23:10"


# --- Variante echecs ------------------------------------------------------------------------


def test_echecs_bandeaux_et_quoi_pieges_tels_quels(echecs):
    donnees = _donnees()
    assert [a["texte"] for a in donnees["alertes"]][1:] == [
        "Modification refusée : projets.yaml a changé ailleurs (champ pause de projet-l).",
    ]
    conflit = donnees["alertes"][0]
    assert conflit["source"] == "sync"
    assert re.fullmatch(
        r"Synchro abandonnée à \d\d:\d\d : conflit de rebase\. Nouvel essai au prochain cycle\.",
        conflit["texte"],
    )
    cartes = {c["nom"]: c for c in donnees["cartes"]}
    assert [cartes[n]["quoi"] for n in ("projet-m", "projet-n", "projet-o")] == list(QUOI_PIEGES)
    assert [cartes[n]["type"] for n in ("projet-m", "projet-n", "projet-o")] == [
        "choix", "test", "donnees"]
    assert cartes["projet-p"]["quoi"] == "ABCDEFGHIJ" * 20  # 200 caractères sans espace
    notes = [s["note"] for s in donnees["details"]["projet-p"]["sessions"] if s["note"]]
    assert notes == ["0123456789" * 30]
    assert cartes["projet-q"]["famille"] == "a-classer"  # dépôt « à classer »
    assert cartes["projet-q"]["chantier"] is None
    assert "chantier-vide" in donnees["chantiers_connus"]
    assert "chantier-vide" not in [c["nom"] for c in donnees["chantiers"]]  # sans projet
    assert len(donnees["colonnes"]["attend-utilisateur"]) == 7
    assert "XSS" not in json.dumps(_corrige(echecs))  # corrigé : noms seulement


def test_echecs_corrige_liste_les_pieges(echecs):
    texte = (echecs / "corrige.md").read_text(encoding="utf-8")
    assert "## Pièges" in texte and "projet-q" in texte
    assert _corrige(echecs)["Attend"] == ["projet-a", "projet-b", "projet-c", "projet-m",
                                          "projet-n", "projet-o", "projet-p"]


# --- Dossiers refusés -----------------------------------------------------------------------


def test_refuse_un_dossier_non_vide(tmp_path):
    dossier = tmp_path / "plein"
    dossier.mkdir()
    (dossier / "x.txt").write_text("x", encoding="utf-8")
    with pytest.raises(outil.ErreurJeuDemo, match="n'est pas vide"):
        outil.construire(dossier)
    assert [p.name for p in dossier.iterdir()] == ["x.txt"]  # rien n'a été écrit


def test_refuse_un_fichier(tmp_path):
    fichier = tmp_path / "fichier"
    fichier.write_text("x", encoding="utf-8")
    with pytest.raises(outil.ErreurJeuDemo, match="n'est pas vide"):
        outil.construire(fichier)


def test_accepte_un_dossier_vide_existant(tmp_path):
    dossier = tmp_path / "vide"
    dossier.mkdir()
    assert outil.construire(dossier) == chemins.resolu_normalise(dossier)
    assert (dossier / "corrige.md").is_file()


def test_refuse_la_racine_locale_par_defaut_et_claude(tmp_path):
    defaut = chemins._racine_locale_par_defaut()
    claude = Path.home() / ".claude"
    for refuse in (defaut, defaut / "demo", claude, claude / "pilotage" / "demo"):
        with pytest.raises(outil.ErreurJeuDemo, match="racine réelle"):
            outil.construire(refuse)
        assert not refuse.exists()


def test_refuse_la_racine_locale_de_config(tmp_path, monkeypatch):
    configuree = tmp_path / "ma-racine"
    monkeypatch.setenv(chemins.VARIABLE_RACINE, str(configuree))  # `racine_locale()` la rend
    with pytest.raises(outil.ErreurJeuDemo, match="racine réelle"):
        outil.construire(configuree / "demo")


def test_variante_inconnue(tmp_path):
    with pytest.raises(outil.ErreurJeuDemo, match="variante inconnue"):
        outil.construire(tmp_path / "demo", "autre")
    assert not (tmp_path / "demo").exists()


def test_main_ecrit_et_affiche_la_commande(tmp_path, capsys):
    assert outil.main([str(tmp_path / "demo"), "--variante", "echecs"]) == 0
    sortie = capsys.readouterr().out
    ligne = sortie.strip().splitlines()[-1]
    dossier = chemins.resolu_normalise(tmp_path / "demo")
    for fragment in (
        f"$env:PILOTAGE_RACINE_LOCALE = '{dossier}'", "$env:PILOTAGE_DEMO = '1'",
        "$env:COMPUTERNAME = 'pc-a'", "$env:PILOTAGE_PROPRIETAIRE_GITHUB = 'demo-proprio'",
        "$env:PILOTAGE_DEPOT_DONNEES = 'demo-proprio/donnees-demo'",
        "lancer.py appli --port 47616",
    ):
        assert fragment in ligne
    assert "« echecs »" in sortie


def test_main_refus_rend_2(tmp_path, capsys):
    plein = tmp_path / "plein"
    plein.mkdir()
    (plein / "x").write_text("x", encoding="utf-8")
    assert outil.main([str(plein)]) == 2
    assert "n'est pas vide" in capsys.readouterr().err


def test_commande_double_les_apostrophes(tmp_path):
    assert "'C:\\a''b'" in outil.commande(Path("C:\\a'b"))


# --- Mode démo : aucun processus ------------------------------------------------------------


def test_demo_lancer_ne_lance_rien(accueil, aucun_processus):
    assert enfants.lancer("scan") == "desactive_demo"
    assert enfants.lancer("sync") == "desactive_demo"
    assert enfants.lire_cycle() == enfants.CYCLE_NEUTRE | {"dernier": None}
    assert aucun_processus == []
    assert not (chemins.attente() / "journal").exists()  # rien n'est même noté


@pytest.mark.skipif(sys.platform != "win32", reason="mutex nommé : Windows seulement")
def test_demo_cycle_neutre_meme_si_le_mutex_est_pris(accueil):
    with impl_verrou.Verrou() as pris:  # un vrai cycle du poste tient le mutex
        assert pris.acquis
        assert enfants.lire_cycle() == enfants.CYCLE_NEUTRE | {"dernier": None}
    with impl_verrou.Verrou():
        os.environ.pop(chemins.VARIABLE_DEMO)  # hors démo : cycle externe vu comme avant
        try:
            assert enfants.lire_cycle()["origine"] == "externe"
        finally:
            os.environ[chemins.VARIABLE_DEMO] = "1"


def test_demo_type_inconnu_reste_refuse(accueil):
    with pytest.raises(ValueError):
        enfants.lancer("autre")


@pytest.mark.parametrize("type_", ["scan", "sync"])
def test_demo_scan_et_sync_rendent_desactive_en_demo(accueil, aucun_processus, type_):
    route = next(r for r in routes.TABLE if (r.methode, r.motif) == ("POST", f"/api/{type_}"))
    reponse = route.gestionnaire({}, b"")
    assert reponse.statut == 503
    assert reponse.erreur == "Désactivé en démo."
    assert reponse.donnees == {"type": type_, "etat": "desactive_demo"}
    assert aucun_processus == []


def test_demo_rapport_desactive(accueil, aucun_processus, monkeypatch):
    from pilotage.rapport import generation

    monkeypatch.setattr(generation, "generer", lambda *a: pytest.fail("rapport généré"))
    reponse = rapport.rapport({}, b"")
    assert (reponse.statut, reponse.erreur) == (503, "Désactivé en démo.")


def test_demo_message_ecrit_sous_la_racine_sans_synchro(accueil, aucun_processus):
    avant = len(suivi.operations_en_attente())
    corps = json.dumps({"projet": "projet-d", "texte": "Bonjour"}).encode()
    reponse = mutations.message({}, corps)
    assert reponse.statut == 202
    assert reponse.donnees["sync"] == "abandon"  # reste « en attente de synchro »
    assert relance.etat()["en_file"] is False
    assert len(suivi.operations_en_attente()) == avant + 1
    nouveaux = [m for m in suivi.messages(suivi.operations_en_attente())
                if m["projet"] == "projet-d"]
    assert [(m["texte"], m["libelle"]) for m in nouveaux] == [("Bonjour", "en attente de synchro")]
    assert aucun_processus == []


def test_demo_reprise_rend_la_commande_sans_processus(accueil, aucun_processus):
    from pilotage.serveur import reprise

    sessions = routes_sessions("projet-e")
    proposee = next(s for s in sessions["sessions"] if s["session"] == sessions["proposee"])
    corps = json.dumps({"projet": "projet-e", "session": proposee["session"],
                        "pc": proposee["pc"]}).encode()
    reponse = reprise.reprise({}, corps)
    assert reponse.statut == 200 and reponse.donnees["mode"] == "resume"
    assert reponse.donnees["commande"].endswith(f"claude --resume {proposee['session']}")
    assert aucun_processus == []


def _port_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_demo_main_sert_l_etat_sans_synchro_d_ouverture(accueil, aucun_processus, capsys):
    web = accueil / "web"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html>", encoding="utf-8")
    ouvertes, constats = [], {}

    def pret(serveur):
        def verifier():
            try:
                connexion = http.client.HTTPConnection("127.0.0.1", serveur.port, timeout=5)
                connexion.request("GET", "/api/etat",
                                  headers={"Authorization": f"Bearer {serveur.jeton}"})
                reponse = connexion.getresponse()
                constats["statut"] = reponse.status
                constats["colonnes"] = {
                    a: len(c)
                    for a, c in json.loads(reponse.read())["donnees"]["colonnes"].items()
                }
                connexion.close()
            finally:
                serveur.shutdown()

        threading.Thread(target=verifier, daemon=True).start()

    for _ in range(3):
        code = cli.main(["--port", str(_port_libre())], navigateur=ouvertes.append, pret=pret,
                        racine_web=web)
        if code != 1:
            break
    assert code == 0
    assert constats["statut"] == 200
    assert constats["colonnes"] == {
        "attend-utilisateur": 3, "a-relancer": 3, "tourne": 1, "rien-a-faire": 5,
    }
    assert len(ouvertes) == 1
    assert aucun_processus == []  # pas de synchro d'ouverture
    assert "Mode démo : scan, synchro et rapport désactivés." in capsys.readouterr().out


# --- Hors démo : comportement inchangé -------------------------------------------------------


class FauxProcessus:
    pid = 0

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return 0


def test_hors_demo_lancer_lance_toujours(tmp_path, monkeypatch):
    _demo(tmp_path, monkeypatch, mode_demo=False)
    appels = []
    monkeypatch.setattr(enfants, "popen", lambda commande, **o: appels.append(commande)
                        or FauxProcessus())
    assert enfants.lancer("scan") == "lance"
    assert len(appels) == 1 and appels[0][-1] == "scan"


def test_demo_valeur_autre_que_1_lance_toujours(tmp_path, monkeypatch):
    _demo(tmp_path, monkeypatch, mode_demo=False)
    monkeypatch.setenv(chemins.VARIABLE_DEMO, "0")
    appels = []
    monkeypatch.setattr(enfants, "popen", lambda commande, **o: appels.append(commande)
                        or FauxProcessus())
    assert enfants.lancer("sync") == "lance"
    assert appels[0][-1] == "sync"


def test_hors_demo_la_route_scan_rend_202(tmp_path, monkeypatch):
    _demo(tmp_path, monkeypatch, mode_demo=False)
    monkeypatch.setattr(enfants, "popen", lambda commande, **o: FauxProcessus())
    route = next(r for r in routes.TABLE if (r.methode, r.motif) == ("POST", "/api/scan"))
    reponse = route.gestionnaire({}, b"")
    assert (reponse.statut, reponse.donnees) == (202, {"type": "scan", "etat": "lance"})


def test_vivante_demo_selon_l_heure_de_creation_notee(monkeypatch):
    monkeypatch.setenv(chemins.VARIABLE_DEMO, "1")
    assert processus.vivante(1001, "1") is True
    assert processus.vivante(1001, None) is False
    assert processus.vivante(1001, "2") is False
    monkeypatch.delenv(chemins.VARIABLE_DEMO)
    assert processus.vivante(2_000_000_001, "1") is False  # hors démo : vrai test du processus
