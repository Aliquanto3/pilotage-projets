"""CLI `lancer.py memoire` et API métier de la mémoire (P1.6)."""

import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

import lancer
from pilotage import chemins
from pilotage.memoire import api, cli, stockage, sync_git
from tests import test_memoire_sync as _fixtures_sync

# Fixtures de `test_memoire_sync` : dépôt nu joignable, `gh` doublé, horloge et pause de git.
environnement = _fixtures_sync.environnement
gh = _fixtures_sync.gh
nu = _fixtures_sync.nu

PROJET = "proprio-test--demo"
LONG = "proprio-test/demo"  # forme `<org>/<nom>` de la même clé
NONCE = re.compile(r"nonce=([0-9a-f]{32})>>>")
SECRETS = [
    "ghp_" + "a" * 36,
    "sk-" + "b" * 30,
    "Bearer " + "c" * 30,
]


def lancer_cli(capsys, *arguments: str) -> tuple[int, str, str]:
    code = cli.main(list(arguments))
    sortie = capsys.readouterr()
    return code, sortie.out, sortie.err


def fiche(scope: str, slug: str, titre: str, corps: str):
    lignes = [
        "schema: 1", f"id: {scope}/{slug}", f"scope: {scope}", f"titre: '{titre}'",
        "status: active", "verified_at: '2026-12-01'", "ttl_days: 3650", "trust: curated",
        "evidence:", "  - type: note", "    ref: constat de test",
    ]
    fichier = chemins.memoire() / "records" / scope / f"{slug}.md"
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_text("---\n" + "\n".join(lignes) + "\n---\n" + corps, encoding="utf-8")


def fichiers_memoire() -> list[str]:
    racine = chemins.memoire()
    if not racine.exists():
        return []
    return sorted(p.relative_to(racine).as_posix() for p in racine.rglob("*") if p.is_file())


def ecrire_state(capsys, projet: str = LONG) -> None:
    code, _, err = lancer_cli(
        capsys, "state", projet, "--agent", "claude-code", "--tache", "Écrire la mémoire",
        "--prochaine-action", "Relire les fiches", "--branche", "story/p1-6",
        "--blocage", "aucun", "--fichier", "pilotage/memoire/api.py", "--source", "spec",
        "--ref", "note:cadrage",
    )
    assert (code, err) == (0, "")


def ajouter_history(capsys, titre: str = "Choix du nonce") -> str:
    code, out, err = lancer_cli(
        capsys, "history", LONG, "--agent", "claude-code", "--type", "decision",
        "--titre", titre, "--resume", "Un nonce frais par appel", "--evidence", "commit:abc1234",
        "--raison", "limiter l'injection",
    )
    assert (code, err) == (0, "")
    return re.search(r"History ajoutée : (\S+) ", out).group(1)


# --- init -------------------------------------------------------------------------------------


def test_init_cree_les_quatre_dossiers_et_est_idempotent(capsys):
    for _ in range(2):
        code, out, err = lancer_cli(capsys, "init")
        assert (code, err) == (0, "")
        assert out == (
            "Mémoire initialisée : state/, history/, records/_global/, flags/, .gitattributes.\n"
        )
    racine = chemins.memoire()
    for relatif in ("state", "history", "records/_global", "flags"):
        assert (racine / relatif).is_dir()
    # Audit P1 : `.gitattributes` posé par `init`, sans doublon au second appel.
    assert (racine / ".gitattributes").read_bytes() == (
        b"* text eol=lf\nhistory/*.jsonl merge=union\n"
    )


def test_init_complete_un_gitattributes_existant(capsys):
    racine = chemins.memoire()
    racine.mkdir(parents=True)
    (racine / ".gitattributes").write_bytes(b"*.png binary\n")
    assert lancer_cli(capsys, "init")[0] == 0
    assert (racine / ".gitattributes").read_bytes() == (
        b"*.png binary\n* text eol=lf\nhistory/*.jsonl merge=union\n"
    )


def test_sync_apres_init_clone_par_dessus_le_squelette(tmp_path, capsys, nu, gh):
    _fixtures_sync.amorcer(tmp_path, nu)
    assert lancer_cli(capsys, "init")[0] == 0
    code, out, err = lancer_cli(capsys, "sync", "--pull-seul")
    assert (code, err) == (0, "")
    assert out.startswith("Synchronisation de la mémoire : clone mémoire créé, dépôt mémoire tiré")
    assert (chemins.memoire() / ".git").is_dir()
    assert (chemins.memoire() / "state" / "p.json").read_text(encoding="utf-8") == '{"v": 0}\n'
    assert lancer_cli(capsys, "init")[0] == 0  # `init` sur le clone fraîchement posé
    assert (chemins.memoire() / "flags").is_dir()


@pytest.mark.parametrize("extra", [".cache", "state/vide.json", "records/x/note.md", "dossier/f"])
def test_sync_apres_init_plus_un_fichier_refus_sans_suppression(capsys, nu, gh, extra):
    assert lancer_cli(capsys, "init")[0] == 0
    fichier = chemins.memoire() / extra
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_bytes(b"")  # même un fichier vide est du contenu
    avant = fichiers_memoire()
    code, out, err = lancer_cli(capsys, "sync")
    assert (code, out) == (1, "")
    assert err.startswith("memoire sync : le dossier mémoire existe sans être un clone git : ")
    assert fichiers_memoire() == avant
    assert not (chemins.memoire() / ".git").exists()


def test_sync_apres_init_gitattributes_modifie_refus(capsys, nu, gh):
    assert lancer_cli(capsys, "init")[0] == 0
    attributs = chemins.memoire() / ".gitattributes"
    attributs.write_bytes(attributs.read_bytes() + b"*.png binary\n")
    code, _, err = lancer_cli(capsys, "sync")
    assert code == 1 and "déplacez son contenu" in err
    assert attributs.read_bytes().endswith(b"*.png binary\n")


def test_sync_apres_init_puis_ecriture_message_sans_suppression(capsys, nu, gh):
    assert lancer_cli(capsys, "init")[0] == 0
    ecrire_state(capsys)  # du contenu : supprimer le dossier le perdrait
    code, out, err = lancer_cli(capsys, "sync")
    assert (code, out) == (1, "")
    assert err == (
        "memoire sync : le dossier mémoire existe sans être un clone git : déplacez son contenu "
        "hors du dossier mémoire, lancez « memoire sync », puis remettez-le (sur un poste neuf, "
        "« memoire sync » se lance avant « memoire init »)\n"
    )
    assert any((chemins.memoire() / "state").iterdir())


def test_init_gitattributes_non_utf8_code_1_sans_trace(capsys):
    racine = chemins.memoire()
    racine.mkdir(parents=True)
    (racine / ".gitattributes").write_bytes(b"\xff\xfe*.png binary\n")
    code, out, err = lancer_cli(capsys, "init")
    assert (code, out) == (1, "")
    assert err == (
        "memoire init : .gitattributes du clone mémoire illisible : encodage non UTF-8\n"
    )


@pytest.mark.parametrize("action", ["sync", "init"])
def test_config_illisible_message_sans_chemin(monkeypatch, capsys, gh, action):
    monkeypatch.delenv(chemins.VARIABLE_RACINE)
    chemins.chemin_config().mkdir(parents=True)  # un dossier à la place de config.json
    code, out, err = lancer_cli(capsys, action)
    assert (code, out) == (1, "")
    assert "Traceback" not in err and err.count("\n") == 1
    assert not re.search(r"[A-Za-z]:[\\/]|(?<![\w.])/(?:home|tmp|Users|var)/", err), err
    assert str(chemins.chemin_config().parent) not in err
    if action == "sync":
        assert err.startswith("memoire sync : config.json : illisible (")


@pytest.mark.parametrize(
    "clone",
    [
        r"C:\Program Files (x86)\memoire",
        r"\\serveur\partage (b)\memoire",
        "/home/a (b)/memoire",
    ],
)
def test_message_configuration_chemin_avec_parentheses(clone):
    exc = chemins.ErreurConfiguration(f"'memoire' ({clone}) contient la racine locale : x")
    assert stockage.message_configuration(exc) == "'memoire' contient la racine locale : x"


def test_squelette_init_dossier_illisible_jamais_vide(tmp_path):
    # Parcours en échec (ici un fichier à la place du dossier) : contenu inconnu, jamais « vide ».
    (tmp_path / "memoire").write_text("donnée", encoding="utf-8")
    assert sync_git._squelette_init(tmp_path / "memoire") is False


def test_sync_memoire_contenant_la_racine_message_sans_chemin(monkeypatch, tmp_path, capsys, gh):
    monkeypatch.delenv(chemins.VARIABLE_RACINE)
    chemins.chemin_config().parent.mkdir(parents=True)
    chemins.chemin_config().write_text(
        json.dumps({"memoire": str(tmp_path), "depot_memoire": "proprio-test/memoire-test"}),
        encoding="utf-8",
    )
    code, out, err = lancer_cli(capsys, "sync")
    assert (code, out) == (1, "")
    assert err == (
        "memoire sync : 'memoire' contient la racine locale : choisissez un dossier dédié\n"
    )
    assert gh.appels == []


def test_sync_puis_init_sur_un_poste_neuf(capsys, nu, gh):
    assert lancer_cli(capsys, "sync", "--pull-seul")[0] == 0
    code, out, err = lancer_cli(capsys, "init")
    assert (code, err) == (0, "")
    assert (chemins.memoire() / ".git").is_dir()
    assert (chemins.memoire() / ".gitattributes").read_bytes() == (
        b"* text eol=lf\nhistory/*.jsonl merge=union\n"
    )


def test_lancer_delegue_la_sous_commande_memoire(capsys):
    assert lancer.main(["memoire", "init"]) == 0
    assert (chemins.memoire() / "flags").is_dir()
    assert "Mémoire initialisée" in capsys.readouterr().out


# --- state, history, context ------------------------------------------------------------------


def test_context_deux_appels_nonce_different_et_contenu(capsys):
    fiche("_global", "convention", "Convention de nommage", "Toujours nommer en français.")
    ecrire_state(capsys)
    id_history = ajouter_history(capsys)
    code, premier, _ = lancer_cli(capsys, "context", LONG, "--max-tokens", "1500")
    code2, second, _ = lancer_cli(capsys, "context", PROJET)
    assert (code, code2) == (0, 0)
    for texte in (premier, second):
        assert "Écrire la mémoire" in texte
        assert "Relire les fiches" in texte
        assert "Toujours nommer en français." in texte
        assert "Choix du nonce" in texte
        assert "Signalements ouverts pour ce projet : 0." in texte
    n1, n2 = set(NONCE.findall(premier)), set(NONCE.findall(second))
    assert len(n1) == len(n2) == 1
    assert n1 != n2
    assert id_history in premier


def test_context_json_est_un_json_sous_max_tokens(capsys):
    ecrire_state(capsys)
    code, out, _ = lancer_cli(capsys, "context", LONG, "--max-tokens", "400", "--json")
    assert code == 0
    donnees = json.loads(out)
    assert donnees["tokens_estimes"] <= 400
    assert donnees["inclus"] == [f"state/{PROJET}"]
    assert donnees["omis"] == {}
    assert donnees["flags_ouverts"] == 0
    assert donnees["tronque"] is False


def test_context_resume_les_omis_par_raison(capsys):
    ecrire_state(capsys)
    ajouter_history(capsys)
    h = ajouter_history(capsys, "Autre choix")
    lancer_cli(
        capsys, "history", LONG, "--agent", "humain", "--type", "abandon", "--titre", "Annule",
        "--resume", "retour arrière", "--evidence", "note:x", "--annule", h,
    )
    donnees = api.context_pack(LONG)
    assert donnees["omis"] == {"annulation": 1, "annulee": 1}


def test_context_compte_les_flags_ouverts_sans_leur_texte(capsys):
    ecrire_state(capsys)
    code, out, err = lancer_cli(
        capsys, "flag", LONG, "--agent", "claude-code", "--kind", "manque",
        "--detail", "Texte libre du signalement", "--evidence", "note:x",
    )
    assert (code, err) == (0, "") and out.startswith("Flag créé : ")
    code, out, _ = lancer_cli(capsys, "context", LONG)
    assert "Signalements ouverts pour ce projet : 1." in out
    assert "Texte libre du signalement" not in out


def test_context_sur_un_projet_vide_ne_rend_que_le_compte_des_flags(capsys):
    code, out, _ = lancer_cli(capsys, "context", LONG)
    assert code == 0
    assert out == "Signalements ouverts pour ce projet : 0.\n"


def test_context_de_global(capsys):
    fiche("_global", "convention", "Convention", "Règle commune.")
    donnees = api.context_pack("_global")
    assert donnees["inclus"] == ["records/_global/convention"]


@pytest.mark.parametrize("borne", [399, 4001, 0, -5])
def test_max_tokens_hors_borne_erreur_typee_et_code_2(capsys, borne):
    with pytest.raises(api.ArgumentInvalide, match="max_tokens : entier de 400 à 4000"):
        api.context_pack(LONG, max_tokens=borne)
    code, out, err = lancer_cli(capsys, "context", LONG, "--max-tokens", str(borne))
    assert code == 2 and out == ""
    assert err == "memoire : argument invalide : max_tokens : entier de 400 à 4000 attendu\n"
    code, _, err = lancer_cli(capsys, "search", "x", "--max-tokens", str(borne))
    assert code == 2 and "max_tokens" in err


def test_max_tokens_bornes_incluses_acceptees():
    assert api.context_pack(LONG, max_tokens=400)["tokens_estimes"] <= 400
    assert api.search("x", projet=LONG, max_tokens=4000)["tokens_estimes"] <= 4000


def test_max_tokens_non_entier_refuse():
    with pytest.raises(api.ArgumentInvalide):
        api.context_pack(LONG, max_tokens="1500")  # type: ignore[arg-type]


# --- refus fail-closed ------------------------------------------------------------------------


@pytest.mark.parametrize("secret", SECRETS)
@pytest.mark.parametrize("commande", ["state", "history", "flag"])
def test_secret_refuse_avant_toute_ecriture(capsys, secret, commande):
    base = {
        "state": ["state", LONG, "--agent", "claude-code", "--tache", f"tâche {secret}",
                  "--prochaine-action", "suite"],
        "history": ["history", LONG, "--agent", "claude-code", "--type", "decision",
                    "--titre", "t", "--resume", f"résumé {secret}", "--evidence", "note:x"],
        "flag": ["flag", LONG, "--agent", "claude-code", "--kind", "manque",
                 "--detail", f"détail {secret}", "--evidence", "note:x"],
    }[commande]
    code, out, err = lancer_cli(capsys, *base)
    assert code == 1 and out == ""
    assert err.startswith("memoire : ") and "secret probable" in err
    assert secret not in err and "Traceback" not in err
    assert fichiers_memoire() == []


def test_secret_dans_une_preuve_refuse(capsys):
    code, _, err = lancer_cli(
        capsys, "flag", LONG, "--agent", "claude-code", "--kind", "manque", "--detail", "d",
        "--evidence", "note:" + SECRETS[0],
    )
    assert code == 1 and SECRETS[0] not in err
    assert fichiers_memoire() == []


def test_history_sans_evidence_refusee_par_la_cli_et_par_l_api(capsys):
    code, _, err = lancer_cli(
        capsys, "history", LONG, "--agent", "claude-code", "--type", "decision", "--titre", "t",
        "--resume", "r",
    )
    assert code == 2 and "--evidence" in err
    assert fichiers_memoire() == []
    with pytest.raises(api.MutationRefusee, match="evidence"):
        api.history_append(LONG, type="decision", titre="t", resume="r", evidence=[])
    assert fichiers_memoire() == []


@pytest.mark.parametrize("preuve", ["sansdeuxpoints", ":ref", "note:"])
def test_preuve_mal_formee_code_2(capsys, preuve):
    code, _, err = lancer_cli(
        capsys, "history", LONG, "--agent", "claude-code", "--type", "decision", "--titre", "t",
        "--resume", "r", "--evidence", preuve,
    )
    assert code == 2 and "type:ref" in err
    assert fichiers_memoire() == []


def test_type_de_preuve_inconnu_refuse(capsys):
    code, _, err = lancer_cli(
        capsys, "flag", LONG, "--agent", "claude-code", "--kind", "manque", "--detail", "d",
        "--evidence", "magie:x",
    )
    assert code == 1 and "evidence[0].type" in err
    assert fichiers_memoire() == []


def test_champs_hors_schema_refuses_par_l_api():
    with pytest.raises(api.MutationRefusee, match="agent"):
        api.state_update(LONG, tache="t", prochaine_action="a", agent="inconnu")
    with pytest.raises(api.MutationRefusee, match="kind"):
        api.flag(LONG, kind="autre-chose", detail="d", evidence=[{"type": "note", "ref": "x"}])
    with pytest.raises(api.MutationRefusee, match="type"):
        api.history_append(
            LONG, type="roman", titre="t", resume="r", evidence=[{"type": "note", "ref": "x"}]
        )
    assert fichiers_memoire() == []


MAUVAIS_PROJETS = ["..", "../x", "C:", "c:\\x", "a\\b", "proprio-test/..", "proprio-test/c:"]


@pytest.mark.parametrize("projet", MAUVAIS_PROJETS)
def test_projet_dangereux_erreur_propre_rien_d_ecrit(capsys, projet):
    for commande in (
        ["state", projet, "--agent", "claude-code", "--tache", "t", "--prochaine-action", "a"],
        ["history", projet, "--agent", "claude-code", "--type", "decision", "--titre", "t",
         "--resume", "r", "--evidence", "note:x"],
        ["flag", projet, "--agent", "claude-code", "--kind", "manque", "--detail", "d",
         "--evidence", "note:x"],
        ["context", projet],
        ["search", "x", "--projet", projet],
    ):
        code, out, err = lancer_cli(capsys, *commande)
        assert code == 2 and out == ""
        assert err.startswith("memoire : argument invalide : ") and err.count("\n") == 1
        assert "Traceback" not in err
    assert fichiers_memoire() == []


@pytest.mark.parametrize("projet", MAUVAIS_PROJETS)
def test_projet_dangereux_leve_argument_invalide_cote_api(projet):
    with pytest.raises(api.ArgumentInvalide):
        api.state_update(projet, tache="t", prochaine_action="a")
    with pytest.raises(api.ArgumentInvalide):
        api.context_pack(projet)
    assert fichiers_memoire() == []


@pytest.mark.parametrize("cible", ["../x/y", "C:/y", "_global/..", "_global\\x", "_global/a/b"])
def test_cible_dangereuse_refusee_rien_d_ecrit(capsys, cible):
    code, out, err = lancer_cli(
        capsys, "flag", LONG, "--agent", "claude-code", "--kind", "perime", "--detail", "d",
        "--evidence", "note:x", "--cible", cible,
    )
    assert code == 1 and out == "" and "Traceback" not in err
    with pytest.raises(api.MutationRefusee):
        api.flag(
            LONG, kind="perime", detail="d", evidence=[{"type": "note", "ref": "x"}], cible=cible
        )
    assert fichiers_memoire() == []


def test_cible_inexistante_ou_d_un_autre_scope_refusee(capsys):
    fiche("_global", "regle", "Règle", "texte")
    fiche("proprio-test--autre", "voisine", "Voisine", "texte")
    for cible in ("_global/absente", "proprio-test--autre/voisine"):
        code, _, err = lancer_cli(
            capsys, "flag", LONG, "--agent", "claude-code", "--kind", "perime", "--detail", "d",
            "--evidence", "note:x", "--cible", cible,
        )
        assert code == 1 and err.startswith("memoire : flag : cible")
    assert not (chemins.memoire() / "flags").exists()
    code, out, _ = lancer_cli(
        capsys, "flag", LONG, "--agent", "claude-code", "--kind", "perime", "--detail", "d",
        "--evidence", "note:x", "--cible", "_global/regle",
    )
    assert code == 0 and out.startswith("Flag créé : ")


def test_annule_vers_un_id_inexistant_refuse(capsys):
    code, _, err = lancer_cli(
        capsys, "history", LONG, "--agent", "claude-code", "--type", "abandon", "--titre", "t",
        "--resume", "r", "--evidence", "note:x", "--annule", "20260101T000000Z-aaaaaaaa",
    )
    assert code == 1 and "annule vise un id inexistant" in err


# --- API : projet, agent, champs serveur ------------------------------------------------------


def test_projet_nu_prend_le_proprietaire_configure_et_champs_serveur_poses():
    resultat = api.state_update("demo", tache="t", prochaine_action="a")
    assert resultat == {"projet": PROJET, "ecrit": "state"}
    state, omis = stockage.lire_state(PROJET)
    assert omis == 0
    assert state["agent"] == api.AGENT_DEFAUT == "autre"
    assert state["schema"] == 1 and state["pc"] == "pc-test"
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", state["maj"])
    assert set(state) == {"schema", "projet", "maj", "pc", "agent", "tache", "prochaine_action"}


def test_projet_nu_sans_proprietaire_configure_refuse(monkeypatch):
    monkeypatch.delenv(chemins.VARIABLE_PROPRIETAIRE)
    with pytest.raises(api.ArgumentInvalide, match="propriétaire"):
        api.state_update("demo", tache="t", prochaine_action="a")
    assert api.state_update("org/demo", tache="t", prochaine_action="a")["projet"] == "org--demo"


def test_history_et_flag_rendent_un_id_et_champs_serveur():
    preuve = [{"type": "note", "ref": "x"}]
    h = api.history_append(LONG, type="jalon", titre="t", resume="r", evidence=preuve)
    f = api.flag(LONG, kind="piege", detail="d", evidence=preuve, agent="codex")
    assert re.fullmatch(r"\d{8}T\d{6}Z-[0-9a-f]{8}", h["id"])
    assert h["projet"] == f["projet"] == PROJET
    entree = stockage.lire_history(PROJET).valeurs[0]
    assert entree["id"] == h["id"] and entree["agent"] == "autre" and entree["pc"] == "pc-test"
    flag = stockage.lister_flags(PROJET).valeurs[0]
    assert flag["id"] == f["id"] and flag["agent"] == "codex" and flag["statut"] == "ouvert"


class _HorlogeFigee(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 1, 1, tzinfo=UTC)


def test_id_en_collision_reessaye(monkeypatch):
    # Horloge figée et aléatoire doublé (frontières stdlib) : deux fois le même suffixe.
    suffixes = iter([b"\xaa" * 4, b"\xaa" * 4, b"\xbb" * 4])
    monkeypatch.setattr(api, "datetime", _HorlogeFigee)
    monkeypatch.setattr(api.os, "urandom", lambda n: next(suffixes)[:n])
    preuve = [{"type": "note", "ref": "x"}]
    api.history_append(LONG, type="jalon", titre="un", resume="r", evidence=preuve)
    second = api.history_append(LONG, type="jalon", titre="deux", resume="r", evidence=preuve)
    assert second["id"] == "20260101T000000Z-bbbbbbbb"
    assert next(suffixes, None) is None  # trois tirages : un essai en collision, puis un neuf
    assert len(stockage.lire_history(PROJET).valeurs) == 2


def test_verrou_tenu_donne_indisponible_et_code_1_rien_d_ecrit(capsys):
    # Vrai verrou tenu (non réentrant) : l'écriture attend `DELAI_VERROU` (5 s) puis renonce.
    with stockage.verrou():
        with pytest.raises(api.Indisponible, match="verrou"):
            api.state_update(LONG, tache="t", prochaine_action="a")
        code, out, err = lancer_cli(
            capsys, "history", LONG, "--agent", "humain", "--type", "jalon", "--titre", "t",
            "--resume", "r", "--evidence", "note:x",
        )
    assert code == 1 and out == ""
    assert err.startswith("memoire : verrou de la mémoire tenu") and err.count("\n") == 1
    assert [f for f in fichiers_memoire() if not f.endswith(".lock")] == []


_CHEMIN_ABSOLU = re.compile(r"[A-Za-z]:[\\/]|(?<![\w.])/(?:home|tmp|Users|var|private)/")


def test_erreur_disque_donne_indisponible_sans_chemin_et_code_1(capsys):
    """Audit P1 : `stockage.ErreurIO` devient `Indisponible` (pas `MutationRefusee`)."""
    racine = chemins.memoire()
    (racine / "state" / f"{PROJET}.json").mkdir(parents=True)  # un dossier à la place
    (racine / "history" / f"{PROJET}.jsonl").mkdir(parents=True)
    (racine / "flags").write_text("pas un dossier", encoding="utf-8")
    preuve = [{"type": "note", "ref": "x"}]
    appels = (
        ("state", lambda: api.state_update(LONG, tache="t", prochaine_action="a")),
        ("history", lambda: api.history_append(
            LONG, type="jalon", titre="t", resume="r", evidence=preuve)),
        ("flag", lambda: api.flag(LONG, kind="manque", detail="d", evidence=preuve)),
    )
    for prefixe, appel in appels:
        with pytest.raises(api.Indisponible) as erreur:
            appel()
        assert str(erreur.value).startswith(f"{prefixe} : écriture impossible : ")
        assert not _CHEMIN_ABSOLU.search(str(erreur.value))
    code, out, err = lancer_cli(
        capsys, "flag", LONG, "--agent", "humain", "--kind", "manque", "--detail", "d",
        "--evidence", "note:x",
    )
    assert code == 1 and out == ""
    assert err.startswith("memoire : flag : écriture impossible : ") and err.count("\n") == 1
    assert not _CHEMIN_ABSOLU.search(err) and "Traceback" not in err


def test_index_sqlite_verrouille_donne_indisponible_et_code_1(capsys):
    fiche("_global", "journal", "Journal", "mémoire")
    assert lancer_cli(capsys, "search", "memoire")[0] == 0  # crée l'index
    autre = sqlite3.connect(str(chemins.index_memoire()), isolation_level=None)
    try:
        autre.execute("BEGIN EXCLUSIVE")
        with pytest.raises(api.Indisponible, match="index"):
            api.search("memoire")
        code, out, err = lancer_cli(capsys, "search", "memoire")
    finally:
        autre.close()
    assert code == 1 and out == ""
    assert err.startswith("memoire : index") and "Traceback" not in err


def test_context_omet_une_fiche_expiree():
    fiche("_global", "vieille", "Vieille", "texte")
    chemin = chemins.memoire() / "records" / "_global" / "vieille.md"
    texte = chemin.read_text(encoding="utf-8")
    chemin.write_text(
        texte.replace("verified_at: '2026-12-01'", "verified_at: '2020-01-01'")
        .replace("ttl_days: 3650", "ttl_days: 30"),
        encoding="utf-8",
    )
    donnees = api.context_pack(LONG)
    assert donnees["omis"] == {"expire": 1} and "Vieille" not in donnees["texte"]


def test_json_redirige_en_utf8_hors_cp1252(tmp_path):
    fiche("_global", "fleche", "Flèche → 漢字", "mémoire")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
    env["PYTHONUTF8"] = "0"
    resultat = subprocess.run(
        [sys.executable, "lancer.py", "memoire", "context", PROJET, "--json"],
        cwd=Path(lancer.__file__).parent, env=env, capture_output=True, timeout=60,
    )
    assert resultat.returncode == 0, resultat.stderr.decode("utf-8", "replace")
    assert "Flèche → 漢字" in json.loads(resultat.stdout.decode("utf-8"))["texte"]


# --- search -----------------------------------------------------------------------------------


def test_search_trouve_les_fiches_accentuees_sous_max_tokens(capsys):
    fiche("_global", "journal", "Journal de bord", "La mémoire partagée des agents.")
    fiche(PROJET, "plan", "Plan du projet", "Notes sur la mémoire locale.")
    fiche(PROJET, "autre", "Sans rapport", "Rien à voir avec le sujet.")
    code, out, err = lancer_cli(capsys, "search", "memoire", "--projet", LONG,
                                "--max-tokens", "800")
    assert code == 0
    assert "La mémoire partagée des agents." in out and "Notes sur la mémoire locale." in out
    assert "Rien à voir" not in out
    assert len(NONCE.findall(out)) >= 2 and len(set(NONCE.findall(out))) == 1
    assert re.match(r"\[\d+ tokens estimés\]", err)
    donnees = api.search("mémoire", projet=LONG, max_tokens=800)
    assert donnees["tokens_estimes"] <= 800
    assert sorted(r["doc_id"] for r in donnees["resultats"]) == [
        "records/_global/journal", f"records/{PROJET}/plan",
    ]


def test_search_nonce_frais_a_chaque_appel(capsys):
    fiche("_global", "journal", "Journal", "mémoire")
    _, premier, _ = lancer_cli(capsys, "search", "memoire")
    _, second, _ = lancer_cli(capsys, "search", "memoire")
    assert NONCE.findall(premier) and NONCE.findall(second)
    assert set(NONCE.findall(premier)).isdisjoint(NONCE.findall(second))


def test_search_json_portee_et_couche(capsys):
    fiche("_global", "global", "Global", "mémoire commune")
    fiche(PROJET, "local", "Local", "mémoire du projet")
    fiche("proprio-test--autre", "voisin", "Voisin", "mémoire voisine")
    ecrire_state(capsys)

    def doc_ids(*options):
        code, out, _ = lancer_cli(capsys, "search", "memoire", "--json", *options)
        assert code == 0
        return sorted(r["doc_id"] for r in json.loads(out)["resultats"])

    assert doc_ids() == ["records/_global/global"]  # sans projet : _global seul
    assert doc_ids("--projet", LONG) == [
        "records/_global/global", f"records/{PROJET}/local", f"state/{PROJET}",
    ]
    assert "records/proprio-test--autre/voisin" in doc_ids("--toutes-cles")
    assert doc_ids("--projet", LONG, "--couche", "records") == [
        "records/_global/global", f"records/{PROJET}/local",
    ]
    assert doc_ids("--projet", LONG, "--couche", "state") == [f"state/{PROJET}"]


def test_search_couche_inconnue_refusee_par_l_api_et_la_cli(capsys):
    with pytest.raises(api.ArgumentInvalide, match="couche"):
        api.search("x", couche="bidon")
    code, _, err = lancer_cli(capsys, "search", "x", "--couche", "bidon")
    assert code == 2 and "invalid choice" in err


def _flag_girafe() -> str:
    return api.flag(
        LONG, kind="manque", detail="Documenter la girafe violette",
        evidence=[{"type": "note", "ref": "revue"}],
    )["id"]


def test_search_flags_exclus_par_defaut_inclus_sur_option_jamais_dans_le_texte(capsys):
    id_flag = _flag_girafe()
    fiche(PROJET, "girafe", "Girafe", "une girafe dans la fiche")

    def chercher(*options):
        code, out, err = lancer_cli(
            capsys, "search", "girafe", "--projet", LONG, "--json", *options
        )
        assert (code, err) == (0, "")
        return json.loads(out)

    defaut = chercher()
    assert [r["doc_id"] for r in defaut["resultats"]] == [f"records/{PROJET}/girafe"]
    inclus = chercher("--inclure-flags")
    assert sorted(r["doc_id"] for r in inclus["resultats"]) == [
        f"flags/{id_flag}", f"records/{PROJET}/girafe",
    ]
    assert "violette" not in inclus["texte"] and "Documenter" not in inclus["texte"]
    seuls = chercher("--couche", "flags")
    assert [r["doc_id"] for r in seuls["resultats"]] == [f"flags/{id_flag}"]
    assert seuls["texte"].count("PILOTAGE-MEMOIRE-DEBUT") == 0
    assert "violette" not in seuls["texte"]


def test_search_couche_flags_cote_api_sans_option():
    id_flag = _flag_girafe()
    resultat = api.search("girafe", projet=LONG, couche="flags")
    assert [r["doc_id"] for r in resultat["resultats"]] == [f"flags/{id_flag}"]
    assert [r["doc_id"] for r in api.search("girafe", projet=LONG)["resultats"]] == []
    assert [
        r["doc_id"] for r in api.search("girafe", projet=LONG, inclure_flags=True)["resultats"]
    ] == [f"flags/{id_flag}"]


def test_search_requete_non_chaine_refusee():
    with pytest.raises(api.ArgumentInvalide, match="requete"):
        api.search(12)  # type: ignore[arg-type]


def test_search_ne_rend_jamais_une_fiche_avec_secret(capsys):
    fiche("_global", "piege", "Piège", "mémoire " + SECRETS[0])
    code, out, err = lancer_cli(capsys, "search", "memoire", "--json")
    assert code == 0 and SECRETS[0] not in out
    assert json.loads(out)["omis"] == {"secret": 1}


# --- sync -------------------------------------------------------------------------------------


def test_sync_reel_sur_depot_nu_premier_push(capsys, nu, gh):
    code, out, err = lancer_cli(capsys, "sync", "--pull-seul")  # clone d'abord (dépôt vide)
    assert (code, err) == (0, "")
    assert out == (
        "Synchronisation de la mémoire : clone mémoire créé, dépôt mémoire encore vide.\n"
    )
    ecrire_state(capsys)
    code, out, err = lancer_cli(capsys, "sync")
    assert (code, err) == (0, "")
    assert out == (
        "Synchronisation de la mémoire : dépôt mémoire encore vide, "
        "modifications commitées, poussé (1 essai).\n"
    )
    contenu = sync_git.git_ok(["ls-tree", "-r", "--name-only", "main"], nu)
    assert f"state/{PROJET}.json" in contenu.split()


def test_sync_pull_seul_ne_commite_ni_ne_pousse(capsys, nu, gh):
    assert lancer_cli(capsys, "sync", "--pull-seul")[0] == 0
    ecrire_state(capsys)
    code, out, err = lancer_cli(capsys, "sync", "--pull-seul")
    assert (code, err) == (0, "")
    assert "poussé" not in out and "commitées" not in out
    assert _fixtures_sync.nb_commits(nu) == 0
    assert lancer_cli(capsys, "sync")[0] == 0
    assert _fixtures_sync.nb_commits(nu) == 1


def _sans_trace(capsys, attendu: str) -> None:
    code, out, err = lancer_cli(capsys, "sync")
    assert (code, out) == (1, "")
    assert err == f"memoire sync : {attendu}\n"
    assert "Traceback" not in err and not _CHEMIN_ABSOLU.search(err)


def test_sync_depot_non_prive_code_1(capsys, nu, gh):
    gh.reponses = ["echec"]  # `gh` en échec : refus fermé
    _sans_trace(
        capsys, "le dépôt mémoire proprio-test/memoire-test n'est pas confirmé privé : "
        "synchronisation refusée",
    )
    assert not (chemins.memoire() / ".git").exists()


def test_sync_depot_non_configure_code_1(monkeypatch, capsys, gh):
    monkeypatch.delenv(chemins.VARIABLE_DEPOT_MEMOIRE)
    code, out, err = lancer_cli(capsys, "sync")
    assert (code, out) == (1, "")
    assert err.startswith("memoire sync : ") and "'depot_memoire' absent" in err
    assert err.count("\n") == 1 and gh.appels == []


def test_sync_distant_injoignable_code_1(capsys, nu, gh):
    assert lancer_cli(capsys, "sync")[0] == 0
    shutil.rmtree(nu, onexc=lambda f, chemin, _e: (os.chmod(chemin, stat.S_IWRITE), f(chemin)))
    _sans_trace(capsys, "git ls-remote a échoué : dépôt mémoire injoignable")


def test_sync_push_refuse_code_1(tmp_path, capsys, nu, gh):
    assert lancer_cli(capsys, "sync")[0] == 0
    autre = _fixtures_sync.autre_clone(tmp_path, nu)
    ecrire_state(capsys)
    compteur = iter(range(100))

    def concurrent(n):  # un autre PC pousse à chaque contrôle `isPrivate` d'avant push
        if n >= 2:
            _fixtures_sync.pousser_depuis(autre, f"state/q{next(compteur)}.json", "{}\n")

    gh.appels.clear()
    gh.pendant = concurrent
    _sans_trace(
        capsys, "push refusé 3 fois : le dépôt mémoire avance plus vite que ce PC, "
        "relancez la synchronisation",
    )


def test_sync_conflit_reel_message_clair(tmp_path, capsys, nu, gh):
    assert lancer_cli(capsys, "sync", "--pull-seul")[0] == 0
    ecrire_state(capsys)
    assert lancer_cli(capsys, "sync")[0] == 0
    autre = tmp_path / "autre"
    sync_git.git_ok(["clone", "--quiet", str(nu), str(autre)])
    cle = f"state/{PROJET}.json"
    (autre / cle).write_text('{"autre": 1}\n', encoding="utf-8")
    sync_git.git_ok(["add", "--", cle], autre)
    sync_git.git_ok(["commit", "--quiet", "-m", "autre pc"], autre)
    sync_git.git_ok(["push", "--quiet", "origin", "HEAD:main"], autre)
    lancer_cli(
        capsys, "state", LONG, "--agent", "claude-code", "--tache", "locale",
        "--prochaine-action", "x",
    )
    code, out, err = lancer_cli(capsys, "sync")
    assert code == 1 and out == ""
    assert err.startswith("memoire sync : conflit") and err.count("\n") == 1
    assert "Traceback" not in err and "CONFLICT" not in err


# --- aide et arguments ------------------------------------------------------------------------


def test_agent_obligatoire_cote_cli(capsys):
    code, _, err = lancer_cli(
        capsys, "state", LONG, "--tache", "t", "--prochaine-action", "a"
    )
    assert code == 2 and "--agent" in err
    assert fichiers_memoire() == []


def test_sous_commande_absente_ou_inconnue(capsys):
    assert lancer_cli(capsys)[0] == 2
    assert lancer_cli(capsys, "inconnue")[0] == 2


def test_aide_retourne_zero(capsys):
    code, out, _ = lancer_cli(capsys, "--help")
    assert code == 0 and "context" in out and "sync" in out
