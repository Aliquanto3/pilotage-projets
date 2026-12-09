"""Stockage de la mémoire (P1.3) : state atomique, history en ajout seul, flags exclusifs."""

import json
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from pilotage import chemins
from pilotage.memoire import stockage
from pilotage.memoire.stockage import ErreurCollision, ErreurStockage, ErreurVerrou

RACINE_DEPOT = Path(__file__).resolve().parent.parent
PROJET = "proprio--demo"
AUTRE = "proprio--autre"
EVIDENCE = [{"type": "note", "ref": "constat de test"}]
JETON = "ghp_" + "a" * 36


def _id(n: int, suffixe: str = "0000000a") -> str:
    return f"20260101T0000{n:02d}Z-{suffixe}"


def _state(**champs) -> dict:
    objet = {
        "schema": 1, "projet": PROJET, "maj": "2026-01-01T00:00:00Z", "pc": "pc-test",
        "agent": "claude-code", "tache": "tâche", "prochaine_action": "suite",
    }
    return {**objet, **champs}


def _hist(n: int, **champs) -> dict:
    objet = {
        "schema": 1, "id": _id(n), "projet": PROJET, "date": "2026-01-01T00:00:00Z",
        "pc": "pc-test", "agent": "claude-code", "type": "decision", "titre": f"titre {n}",
        "resume": "résumé", "evidence": EVIDENCE,
    }
    return {**objet, **champs}


def _flag(n: int, **champs) -> dict:
    objet = {
        "schema": 1, "id": _id(n), "projet": PROJET, "date": "2026-01-01T00:00:00Z",
        "pc": "pc-test", "agent": "claude-code", "kind": "manque", "detail": "il manque x",
        "evidence": EVIDENCE, "statut": "ouvert",
    }
    return {**objet, **champs}


def _record(scope: str, slug: str) -> Path:
    fichier = chemins.memoire() / "records" / scope / f"{slug}.md"
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_text("---\n---\ncorps\n", encoding="utf-8")
    return fichier


def _fichiers() -> list[str]:
    racine = chemins.memoire()
    if not racine.exists():
        return []
    return sorted(p.relative_to(racine).as_posix() for p in racine.rglob("*") if p.is_file())


# --- state ----------------------------------------------------------------------------------


def test_state_ecrit_et_relu_identique():
    objet = _state(branche="main", blocages=["un blocage"], refs=EVIDENCE)
    stockage.ecrire_state(objet)
    assert _fichiers() == [f"state/{PROJET}.json"]
    assert stockage.lire_state(PROJET) == (objet, 0)


def test_state_remplace_sans_laisser_de_tmp():
    stockage.ecrire_state(_state(tache="v1"))
    stockage.ecrire_state(_state(tache="v2"))
    assert stockage.lire_state(PROJET)[0]["tache"] == "v2"
    assert _fichiers() == [f"state/{PROJET}.json"]


def test_state_absent():
    assert stockage.lire_state(PROJET) == (None, 0)


def test_state_avec_secret_refuse_sans_rien_creer():
    with pytest.raises(ErreurStockage, match="secret probable"):
        stockage.ecrire_state(_state(tache=JETON))
    assert _fichiers() == []
    assert not chemins.verrou_memoire().exists()


def test_state_avec_secret_ne_modifie_pas_le_fichier_existant():
    stockage.ecrire_state(_state(tache="sain"))
    avant = (chemins.memoire() / "state" / f"{PROJET}.json").read_bytes()
    with pytest.raises(ErreurStockage):
        stockage.ecrire_state(_state(tache=JETON))
    assert (chemins.memoire() / "state" / f"{PROJET}.json").read_bytes() == avant
    assert _fichiers() == [f"state/{PROJET}.json"]


def test_state_champ_inconnu_refuse():
    with pytest.raises(ErreurStockage, match="champ inconnu : zzz"):
        stockage.ecrire_state(_state(zzz=1))


def test_state_relu_revalide_et_omet_sans_masquer():
    chemin = chemins.memoire() / "state" / f"{PROJET}.json"
    chemin.parent.mkdir(parents=True)
    chemin.write_text(json.dumps(_state(tache=JETON)), encoding="utf-8")
    assert stockage.lire_state(PROJET) == (None, 1)
    chemin.write_text("{pas du json", encoding="utf-8")
    assert stockage.lire_state(PROJET) == (None, 1)
    chemin.write_text(json.dumps(_state(projet=AUTRE)), encoding="utf-8")
    assert stockage.lire_state(PROJET) == (None, 1)


# --- history --------------------------------------------------------------------------------


def test_history_ajout_seul_une_ligne_par_entree():
    stockage.ajouter_history(_hist(1))
    stockage.ajouter_history(_hist(2, titre="é accentué"))
    chemin = chemins.memoire() / "history" / f"{PROJET}.jsonl"
    lignes = chemin.read_bytes().split(b"\n")
    assert len(lignes) == 3 and lignes[2] == b""
    assert json.loads(lignes[1])["titre"] == "é accentué"
    lecture = stockage.lire_history(PROJET)
    assert [e["id"] for e in lecture.valeurs] == [_id(1), _id(2)]
    assert lecture.omis == 0
    assert _fichiers() == [f"history/{PROJET}.jsonl"]


def test_history_id_deja_present_est_une_collision():
    stockage.ajouter_history(_hist(1))
    with pytest.raises(ErreurCollision, match="id déjà présent"):
        stockage.ajouter_history(_hist(1, titre="autre"))
    assert len(stockage.lire_history(PROJET).valeurs) == 1


def test_history_secret_refuse_avant_ecriture():
    with pytest.raises(ErreurStockage, match="secret probable"):
        stockage.ajouter_history(_hist(1, resume=JETON))
    assert _fichiers() == []
    assert not chemins.verrou_memoire().exists()


def test_history_annule_valide():
    stockage.ajouter_history(_hist(1))
    stockage.ajouter_history(_hist(2, annule=_id(1)))
    assert stockage.lire_history(PROJET).valeurs[1]["annule"] == _id(1)


def test_history_annule_refuse_avant_ecriture():
    stockage.ajouter_history(_hist(5))
    stockage.ajouter_history(_hist(6, annule=_id(5)))
    avant = (chemins.memoire() / "history" / f"{PROJET}.jsonl").read_bytes()
    cas = [
        (_hist(7, annule=_id(1)), "id inexistant"),
        (_hist(8, annule=_id(6)), "vise une annulation"),
    ]
    for objet, message in cas:
        with pytest.raises(ErreurStockage, match=message):
            stockage.ajouter_history(objet)
    assert (chemins.memoire() / "history" / f"{PROJET}.jsonl").read_bytes() == avant


def test_history_annule_suit_l_ordre_du_fichier_pas_celui_des_ids():
    # Même seconde : le suffixe aléatoire de la cible peut être plus grand que celui de
    # l'annulation ; horloge décalée entre PC : l'annulation peut porter un id plus petit.
    stockage.ajouter_history(_hist(5, id=_id(5, "ffffffff")))
    stockage.ajouter_history(_hist(5, id=_id(5, "00000001"), annule=_id(5, "ffffffff")))
    stockage.ajouter_history(_hist(9))
    stockage.ajouter_history(_hist(3, annule=_id(9)))
    assert [e.get("annule") for e in stockage.lire_history(PROJET).valeurs] == [
        None, _id(5, "ffffffff"), None, _id(9),
    ]


def test_history_annule_ne_vise_pas_une_ligne_omise():
    chemin = chemins.memoire() / "history" / f"{PROJET}.jsonl"
    chemin.parent.mkdir(parents=True)
    chemin.write_text(json.dumps(_hist(1, resume=JETON)) + "\n", encoding="utf-8")
    with pytest.raises(ErreurStockage, match="id inexistant"):
        stockage.ajouter_history(_hist(2, annule=_id(1)))
    with pytest.raises(ErreurCollision):  # l'id reste pris, même par une ligne omise
        stockage.ajouter_history(_hist(1))


def test_history_annule_ne_traverse_pas_les_projets():
    stockage.ajouter_history(_hist(1, projet=AUTRE))
    with pytest.raises(ErreurStockage, match="id inexistant"):
        stockage.ajouter_history(_hist(2, annule=_id(1)))


def test_history_lecture_omet_ligne_corrompue_et_ligne_secrete():
    chemin = chemins.memoire() / "history" / f"{PROJET}.jsonl"
    chemin.parent.mkdir(parents=True)
    lignes = [
        json.dumps(_hist(1)),
        "{ceci n'est pas du json",
        json.dumps(_hist(2, resume=JETON)),
        "",
        json.dumps(_hist(3)),
        json.dumps(_hist(4, projet=AUTRE)),
    ]
    chemin.write_bytes("\n".join(lignes).encode("utf-8") + b"\n\xff\xfe\n")
    lecture = stockage.lire_history(PROJET)
    assert [e["id"] for e in lecture.valeurs] == [_id(1), _id(3)]
    assert lecture.omis == 4  # corrompue, secrète, autre projet, octets invalides


def test_history_apres_ligne_tronquee_ne_soude_pas():
    chemin = chemins.memoire() / "history" / f"{PROJET}.jsonl"
    chemin.parent.mkdir(parents=True)
    chemin.write_bytes(json.dumps(_hist(1)).encode() + b"\n" + b'{"schema": 1, "id"')
    stockage.ajouter_history(_hist(2))
    lecture = stockage.lire_history(PROJET)
    assert [e["id"] for e in lecture.valeurs] == [_id(1), _id(2)]
    assert lecture.omis == 1


# --- records --------------------------------------------------------------------------------


def test_record_existe():
    assert stockage.record_existe("_global/convention") is False
    _record("_global", "convention")
    _record(PROJET, "archi")
    assert stockage.record_existe("_global/convention") is True
    assert stockage.record_existe(f"{PROJET}/archi") is True
    assert stockage.record_existe(f"{PROJET}/absent") is False
    assert stockage.record_existe(f"{AUTRE}/archi") is False


def test_record_dossier_n_est_pas_un_record():
    (chemins.memoire() / "records" / "_global" / "dossier.md").mkdir(parents=True)
    assert stockage.record_existe("_global/dossier") is False


def test_record_lien_ignore(tmp_path):
    cible = tmp_path / "ailleurs.md"
    cible.write_text("x", encoding="utf-8")
    dossier = chemins.memoire() / "records" / "_global"
    dossier.mkdir(parents=True)
    try:
        (dossier / "lien.md").symlink_to(cible)
    except OSError:
        pytest.skip("liens symboliques non permis sur ce poste")
    assert stockage.record_existe("_global/lien") is False


def test_flag_lien_omis_et_compte(tmp_path):
    stockage.creer_flag(_flag(1))
    cible = tmp_path / "ailleurs.json"
    cible.write_text(json.dumps(_flag(2)), encoding="utf-8")
    try:
        (chemins.memoire() / "flags" / f"{_id(2)}.json").symlink_to(cible)
    except OSError:
        pytest.skip("liens symboliques non permis sur ce poste")
    lecture = stockage.lister_flags()
    assert ([f["id"] for f in lecture.valeurs], lecture.omis) == ([_id(1)], 1)


# --- flags ----------------------------------------------------------------------------------


def test_flag_cree_puis_liste():
    stockage.creer_flag(_flag(2))
    stockage.creer_flag(_flag(1, projet=AUTRE, kind="piege"))
    assert _fichiers() == [f"flags/{_id(1)}.json", f"flags/{_id(2)}.json"]
    tous = stockage.lister_flags()
    assert [f["id"] for f in tous.valeurs] == [_id(1), _id(2)]
    assert tous.omis == 0
    assert [f["id"] for f in stockage.lister_flags(PROJET).valeurs] == [_id(2)]
    assert stockage.lister_flags(AUTRE).valeurs[0]["kind"] == "piege"


def test_flag_meme_id_collision_et_fichier_intact():
    stockage.creer_flag(_flag(1, detail="premier"))
    with pytest.raises(ErreurCollision, match="id déjà présent"):
        stockage.creer_flag(_flag(1, detail="second"))
    assert stockage.lister_flags().valeurs[0]["detail"] == "premier"
    assert _fichiers() == [f"flags/{_id(1)}.json"]  # aucun .tmp


def test_flag_vide_orphelin_retire_a_la_creation_meme_id_compris():
    dossier = chemins.memoire() / "flags"
    dossier.mkdir(parents=True)
    (dossier / f"{_id(1)}.json").write_bytes(b"")  # réservation d'un processus mort
    (dossier / f"{_id(2)}.json").write_bytes(b"")
    (dossier / "note.txt").write_bytes(b"")  # pas un flag : intact
    stockage.creer_flag(_flag(1, detail="neuf"))
    assert _fichiers() == [f"flags/{_id(1)}.json", "flags/note.txt"]
    assert stockage.lister_flags().valeurs[0]["detail"] == "neuf"


def test_flag_non_vide_jamais_retire_par_la_purge():
    stockage.creer_flag(_flag(1))
    (chemins.memoire() / "flags" / f"{_id(2)}.json").write_text("{cassé", encoding="utf-8")
    with stockage.verrou():
        assert stockage.retirer_flags_vides() == 0
    assert _fichiers() == [f"flags/{_id(1)}.json", f"flags/{_id(2)}.json"]


def test_flag_secret_refuse_sans_rien_creer():
    with pytest.raises(ErreurStockage, match="secret probable"):
        stockage.creer_flag(_flag(1, detail=JETON))
    assert _fichiers() == []


def test_flag_illisible_ou_suspect_ignore_et_compte():
    stockage.creer_flag(_flag(1))
    dossier = chemins.memoire() / "flags"
    (dossier / f"{_id(2)}.json").write_text("{cassé", encoding="utf-8")
    (dossier / f"{_id(3)}.json").write_text(json.dumps(_flag(3, detail=JETON)), encoding="utf-8")
    (dossier / f"{_id(4)}.json").write_text(json.dumps(_flag(5)), encoding="utf-8")  # id ≠ nom
    (dossier / "bruit.txt").write_text("x", encoding="utf-8")
    lecture = stockage.lister_flags()
    assert [f["id"] for f in lecture.valeurs] == [_id(1)]
    assert lecture.omis == 3


def test_flag_cible_record_existant_du_bon_scope():
    _record("_global", "convention")
    _record(PROJET, "archi")
    stockage.creer_flag(_flag(1, cible="_global/convention"))
    stockage.creer_flag(_flag(2, cible=f"{PROJET}/archi"))
    assert len(stockage.lister_flags().valeurs) == 2


def test_flag_cible_refusee_inexistante_ou_autre_scope():
    _record(AUTRE, "archi")
    with pytest.raises(ErreurStockage, match="cible inexistante"):
        stockage.creer_flag(_flag(1, cible=f"{PROJET}/absente"))
    with pytest.raises(ErreurStockage, match="cible d'un autre scope"):
        stockage.creer_flag(_flag(2, cible=f"{AUTRE}/archi"))
    assert _fichiers() == [f"records/{AUTRE}/archi.md"]


def test_flag_cible_null_accepte():
    stockage.creer_flag(_flag(1, cible=None))
    assert len(stockage.lister_flags().valeurs) == 1


# --- gardes de chemin -----------------------------------------------------------------------


@pytest.mark.parametrize("cle", ["../x", "C:x", "a\\b", "", "x/y", "..", "_global/../x"])
def test_cle_hostile_refusee_sans_toucher_le_disque(cle):
    with pytest.raises(ErreurStockage):
        stockage.lire_state(cle)
    with pytest.raises(ErreurStockage):
        stockage.lire_history(cle)
    with pytest.raises(ErreurStockage):
        stockage.ecrire_state(_state(projet=cle))
    with pytest.raises(ErreurStockage):
        stockage.ajouter_history(_hist(1, projet=cle))
    with pytest.raises(ErreurStockage):
        stockage.lister_flags(cle)
    assert _fichiers() == []
    assert not chemins.verrou_memoire().exists()


@pytest.mark.parametrize("ref", ["../x/y", "_global/../x", "a\\b/c", "C:x/y", "_global", "a/b/c"])
def test_ref_record_hostile_refusee(ref):
    with pytest.raises(ErreurStockage):
        stockage.record_existe(ref)


def test_id_de_flag_hostile_refuse():
    with pytest.raises(ErreurStockage):
        stockage.creer_flag(_flag(1, id="../x"))
    assert _fichiers() == []


def _jonction(cible: Path, lien: Path) -> None:
    """Jonction Windows (sans privilège) ou lien symbolique de dossier ailleurs."""
    try:
        if sys.platform == "win32":
            import _winapi

            _winapi.CreateJunction(str(cible), str(lien))
        else:
            lien.symlink_to(cible, target_is_directory=True)
    except (OSError, AttributeError):
        pytest.skip("ni jonction ni lien de dossier sur ce poste")


def test_jonction_interne_ne_permet_pas_d_ecrire_dans_records():
    racine = chemins.memoire()
    records = racine / "records" / "_global"
    records.mkdir(parents=True)
    for dossier in ("state", "history", "flags"):
        _jonction(records, racine / dossier)
    with pytest.raises(stockage.ErreurLien):
        stockage.ecrire_state(_state())
    with pytest.raises(stockage.ErreurLien):
        stockage.ajouter_history(_hist(1))
    with pytest.raises(stockage.ErreurLien):
        stockage.creer_flag(_flag(1))
    assert list(records.iterdir()) == []


def test_jonction_ignoree_a_la_lecture_et_comptee():
    racine = chemins.memoire()
    vrai = racine / "records" / "_global"
    vrai.mkdir(parents=True)
    (vrai / "convention.md").write_text("x", encoding="utf-8")
    (vrai / f"{PROJET}.json").write_text(json.dumps(_state()), encoding="utf-8")
    _jonction(vrai, racine / "state")
    _jonction(vrai, racine / "records" / PROJET)
    assert stockage.lire_state(PROJET) == (None, 1)
    assert stockage.record_existe(f"{PROJET}/convention") is False
    assert stockage.record_existe("_global/convention") is True


def test_dossier_lie_hors_du_clone_refuse(tmp_path):
    dehors = tmp_path / "dehors"
    dehors.mkdir()
    racine = chemins.memoire()
    racine.mkdir(parents=True)
    try:
        (racine / "state").symlink_to(dehors, target_is_directory=True)
    except OSError:
        pytest.skip("liens symboliques non permis sur ce poste")
    with pytest.raises(ErreurStockage, match="hors de sa racine"):
        stockage.ecrire_state(_state())
    assert list(dehors.iterdir()) == []


# --- verrou ---------------------------------------------------------------------------------

_TENIR = (
    "import sys, time\n"
    "from pilotage.memoire import stockage\n"
    "with stockage.verrou():\n"
    "    print('pris', flush=True)\n"
    "    time.sleep(float(sys.argv[1]))\n"
)


def _lancer(code: str, *args: str) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-c", code, *args], cwd=RACINE_DEPOT, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )


def test_verrou_libere_a_la_sortie_meme_en_erreur():
    with pytest.raises(RuntimeError), stockage.verrou():
        raise RuntimeError("boum")
    with stockage.verrou(delai=0.2):
        pass


def test_verrou_tenu_par_un_autre_processus_erreur_apres_le_delai():
    enfant = _lancer(_TENIR, "60")  # tué en fin de test : marge large sous charge
    try:
        assert enfant.stdout.readline().strip() == "pris"
        debut = time.monotonic()
        with pytest.raises(ErreurVerrou, match="plus de 0.5 s"), \
                stockage.verrou(delai=0.5):
            pass
        assert 0.4 <= time.monotonic() - debut < 3
        with pytest.raises(ErreurVerrou):
            stockage.ecrire_state(_state())
    finally:
        enfant.kill()
        enfant.wait()
    with stockage.verrou(delai=2):  # libéré à la mort du processus
        pass


def test_verrou_delai_par_defaut_est_de_cinq_secondes():
    assert stockage.DELAI_VERROU == 5.0


def test_verrou_attend_puis_obtient():
    enfant = _lancer(_TENIR, "1")
    try:
        assert enfant.stdout.readline().strip() == "pris"
        with stockage.verrou(delai=10):
            pass
    finally:
        enfant.wait(timeout=10)


# --- concurrence ----------------------------------------------------------------------------

_OUVRIER = (
    "import sys\n"
    "from pilotage.memoire import stockage\n"
    "from pilotage.memoire.stockage import ErreurCollision\n"
    "w, n, partage = sys.argv[1], int(sys.argv[2]), sys.argv[3] == '1'\n"
    "ev = [{'type': 'note', 'ref': 'x'}]\n"
    "def base(i):\n"
    "    suf = ('0' if partage else w) + f'{i:07x}'\n"
    "    return f'20260101T0000{i % 60:02d}Z-' + suf\n"
    "perdus = 0\n"
    "for i in range(n):\n"
    "    h = {'schema': 1, 'id': base(i), 'projet': 'proprio--demo',\n"
    "         'date': '2026-01-01T00:00:00Z',\n"
    "         'pc': 'pc-test', 'agent': 'claude-code', 'type': 'decision', 'titre': 'w' + w,\n"
    "         'resume': 'r' * 300, 'evidence': ev}\n"
    "    f = {'schema': 1, 'id': base(i), 'projet': 'proprio--demo', 'date': h['date'],\n"
    "         'pc': 'pc-test', 'agent': 'claude-code', 'kind': 'manque', 'detail': 'w' + w,\n"
    "         'evidence': ev, 'statut': 'ouvert'}\n"
    "    for fonction, objet in ((stockage.ajouter_history, h), (stockage.creer_flag, f)):\n"
    "        try:\n"
    "            fonction(objet)\n"
    "        except ErreurCollision:\n"
    "            perdus += 1\n"
    "print(perdus)\n"
)


def _course(partage: bool, n: int = 25) -> list[int]:
    enfants = [_lancer(_OUVRIER, w, str(n), "1" if partage else "0") for w in ("a", "b")]
    perdus = []
    for enfant in enfants:
        sortie, erreur = enfant.communicate(timeout=120)
        assert enfant.returncode == 0, erreur
        perdus.append(int(sortie.strip()))
    return perdus


def test_concurrence_ids_distincts_rien_perdu_ni_entrelace():
    assert _course(partage=False) == [0, 0]
    brut = (chemins.memoire() / "history" / f"{PROJET}.jsonl").read_bytes()
    lignes = brut.rstrip(b"\n").split(b"\n")
    assert len(lignes) == 50
    assert all(json.loads(ligne)["resume"] == "r" * 300 for ligne in lignes)
    lecture = stockage.lire_history(PROJET)
    assert (len(lecture.valeurs), lecture.omis) == (50, 0)
    assert len({e["id"] for e in lecture.valeurs}) == 50
    flags = stockage.lister_flags()
    assert (len(flags.valeurs), flags.omis) == (50, 0)
    assert len(_fichiers()) == 51  # 50 flags + history, aucun .tmp


def test_concurrence_memes_ids_un_seul_gagnant_par_id():
    perdus = _course(partage=True)
    # 25 ids partagés, deux écrivains, history et flags : 25 + 25 collisions au total.
    assert sum(perdus) == 50
    assert len(stockage.lire_history(PROJET).valeurs) == 25
    assert len(stockage.lister_flags().valeurs) == 25
    assert len(_fichiers()) == 26


def test_verrou_non_ouvrable_leve_erreur_verrou():
    # Un dossier à la place du fichier de verrou : l'ouverture échoue (OSError).
    chemin = chemins.verrou_memoire()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.mkdir()
    with pytest.raises(ErreurVerrou, match="inutilisable"), stockage.verrou(delai=0.2):
        pass


# --- Audit P1 : création exclusive sans lien physique, verrou, erreurs disque -----------------

_CHEMIN_ABSOLU = r"[A-Za-z]:[\\/]|(?<![\w.])/(?:home|tmp|Users|var|private)/"


def _sans_lien_physique(monkeypatch) -> list:
    """`os.link` refusé (WinError 5 en terminal cloisonné) : frontière stdlib doublée."""
    appels = []

    def refuse(source, cible):
        appels.append(Path(cible).name)
        raise PermissionError(13, "Accès refusé", str(cible))

    monkeypatch.setattr(stockage.os, "link", refuse)
    return appels


def test_flag_repli_sans_lien_physique_cree_le_fichier_sans_tmp(monkeypatch):
    appels = _sans_lien_physique(monkeypatch)
    stockage.creer_flag(_flag(1, detail="premier"))
    assert appels == [f"{_id(1)}.json"]
    assert _fichiers() == [f"flags/{_id(1)}.json"]
    assert stockage.lister_flags().valeurs[0]["detail"] == "premier"
    assert json.loads(
        (chemins.memoire() / "flags" / f"{_id(1)}.json").read_text(encoding="utf-8")
    ) == _flag(1, detail="premier")


def test_flag_repli_sans_lien_physique_collision_et_fichier_intact(monkeypatch):
    stockage.creer_flag(_flag(1, detail="premier"))
    _sans_lien_physique(monkeypatch)
    with pytest.raises(ErreurCollision, match=f"flag : id déjà présent : {_id(1)}"):
        stockage.creer_flag(_flag(1, detail="second"))
    assert stockage.lister_flags().valeurs[0]["detail"] == "premier"
    assert _fichiers() == [f"flags/{_id(1)}.json"]  # ni .tmp ni réservation


def test_flag_repli_remplacement_impossible_retire_la_reservation(monkeypatch):
    _sans_lien_physique(monkeypatch)

    def echoue(source, cible):
        raise OSError(28, "Plus de place", str(cible))

    monkeypatch.setattr(stockage.os, "replace", echoue)
    with pytest.raises(stockage.ErreurIO) as erreur:
        stockage.creer_flag(_flag(1))
    assert str(erreur.value) == "flag : écriture impossible : OSError"
    assert _fichiers() == []  # ni la réservation vide, ni le temporaire


def test_flag_sous_verrou_rien_ecrit_si_le_verrou_est_tenu():
    _record(PROJET, "fiche")
    with stockage.verrou(), pytest.raises(ErreurVerrou):
        stockage.creer_flag(_flag(1, cible=f"{PROJET}/fiche"))
    assert _fichiers() == [f"records/{PROJET}/fiche.md"]


def test_erreurs_disque_typees_sans_chemin():
    racine = chemins.memoire()
    (racine / "state" / f"{PROJET}.json").mkdir(parents=True)  # un dossier à la place
    (racine / "history" / f"{PROJET}.jsonl").mkdir(parents=True)
    (racine / "flags").parent.mkdir(parents=True, exist_ok=True)
    (racine / "flags").write_text("pas un dossier", encoding="utf-8")
    for ecrire, objet, prefixe in (
        (stockage.ecrire_state, _state(), "state"),
        (stockage.ajouter_history, _hist(1), "history"),
        (stockage.creer_flag, _flag(1), "flag"),
    ):
        with pytest.raises(stockage.ErreurIO) as erreur:
            ecrire(objet)
        message = str(erreur.value)
        assert message.startswith(f"{prefixe} : écriture impossible : ")
        assert message.rsplit(" : ", 1)[1].isidentifier()  # seulement le type de l'erreur
        assert not re.search(_CHEMIN_ABSOLU, message)
        assert isinstance(erreur.value, ErreurStockage)
