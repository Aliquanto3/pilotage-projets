"""Index SQLite FTS5 de la mémoire et recherche (P1.4)."""

import os
import re
import sqlite3
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

import pytest

from pilotage import chemins
from pilotage.memoire import index, records, stockage

RACINE_DEPOT = Path(__file__).resolve().parent.parent
PROJET = "proprio--demo"
AUTRE = "proprio--autre"
EVIDENCE = [{"type": "note", "ref": "constat de test"}]
JETON = "ghp_" + "a" * 36
NONCE = re.compile(r"nonce=([0-9a-f]{32})>>>")


def test_sqlite_a_fts5():
    """Échoue (pas de saut) si cette build de SQLite n'a pas FTS5 : la CI le dira."""
    conn = sqlite3.connect(":memory:")
    try:
        options = {ligne[0] for ligne in conn.execute("PRAGMA compile_options")}
        assert "ENABLE_FTS5" in options
        conn.execute(
            "CREATE VIRTUAL TABLE t USING fts5(x, tokenize='unicode61 remove_diacritics 2')"
        )
        conn.execute("INSERT INTO t VALUES ('mémoire')")
        assert conn.execute("SELECT count(*) FROM t WHERE t MATCH 'memoire'").fetchone()[0] == 1
    finally:
        conn.close()


def _fiche(scope: str, slug: str, titre: str, corps: str, **champs) -> Path:
    front = {
        "schema": 1, "id": f"{scope}/{slug}", "scope": scope, "titre": titre, "status": "active",
        "verified_at": "2026-12-01", "ttl_days": 365, "trust": "curated", **champs,
    }
    lignes = [f"{cle}: {valeur!r}" for cle, valeur in front.items() if cle != "evidence"]
    lignes += ["evidence:", "  - type: note", "    ref: constat de test"]
    fichier = chemins.memoire() / "records" / scope / f"{slug}.md"
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_text("---\n" + "\n".join(lignes) + "\n---\n" + corps, encoding="utf-8")
    return fichier


def _state(projet: str = PROJET, **champs) -> dict:
    objet = {
        "schema": 1, "projet": projet, "maj": "2026-12-01T00:00:00Z", "pc": "pc-test",
        "agent": "claude-code", "tache": "tâche courante", "prochaine_action": "la suite",
    }
    return {**objet, **champs}


def _hist(n: int, projet: str = PROJET, **champs) -> dict:
    objet = {
        "schema": 1, "id": f"20261201T0000{n:02d}Z-0000000a", "projet": projet,
        "date": "2026-12-01T00:00:00Z", "pc": "pc-test", "agent": "claude-code",
        "type": "decision", "titre": f"titre {n}", "resume": "résumé", "evidence": EVIDENCE,
    }
    return {**objet, **champs}


def _flag(n: int, **champs) -> dict:
    objet = {
        "schema": 1, "id": f"20261201T0000{n:02d}Z-0000000b", "projet": PROJET,
        "date": "2026-12-01T00:00:00Z", "pc": "pc-test", "agent": "claude-code",
        "kind": "manque", "detail": "détail du signalement", "evidence": EVIDENCE,
        "statut": "ouvert",
    }
    return {**objet, **champs}


def _decaler(fichier: Path, secondes: int = 10) -> None:
    """Change `mtime_ns` sans dépendre de la finesse de l'horloge du système de fichiers."""
    etat = fichier.stat()
    os.utime(fichier, ns=(etat.st_atime_ns, etat.st_mtime_ns + secondes * 10**9))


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


def _doc_ids(resultat: dict) -> list[str]:
    return [r["doc_id"] for r in resultat["resultats"]]


# --- Recherche, diacritiques, cadrage -------------------------------------------------------


def test_recherche_francais_accentue_et_cadrage():
    _fiche(PROJET, "a", "La mémoire des agents", "Texte sur la mémoire partagée.\n")
    _fiche(PROJET, "b", "Autre sujet", "Rien à voir.\n")
    _fiche(PROJET, "c", "Ma Memoire", "")
    res = index.chercher("memoire", projet=PROJET)
    assert sorted(_doc_ids(res)) == [f"records/{PROJET}/a", f"records/{PROJET}/c"]
    assert res["tokens_estimes"] <= 1200
    assert res["omis"] == {}
    assert res["texte"].startswith("## Mémoire des agents (pilotage-projets)")
    assert f"<<<PILOTAGE-MEMOIRE-DEBUT id=records/{PROJET}/a trust=curated nonce=" in res["texte"]
    assert "Titre : La mémoire des agents" in res["texte"]
    assert {r["scope"] for r in res["resultats"]} == {PROJET}
    assert all(r["couche"] == "records" and r["score"] > 0 for r in res["resultats"])
    # Requête accentuée sur texte sans accent, majuscules.
    assert _doc_ids(index.chercher("MÉMOIRE", projet=PROJET)) == _doc_ids(res)


def test_nonce_frais_a_chaque_appel():
    _fiche(PROJET, "a", "mémoire", "x\n")
    nonces = []
    for _ in range(3):
        texte = index.chercher("memoire", projet=PROJET)["texte"]
        trouves = set(NONCE.findall(texte))
        assert len(trouves) == 1
        nonces.append(trouves.pop())
    assert len(set(nonces)) == 3


def test_aucun_resultat_texte_vide():
    _fiche(PROJET, "a", "mémoire", "x\n")
    assert index.chercher("inexistant", projet=PROJET) == {
        "texte": "", "tokens_estimes": 0, "resultats": [], "omis": {},
    }
    assert index.chercher("   ", projet=PROJET)["resultats"] == []
    assert index.chercher("---", projet=PROJET)["texte"] == ""


def test_trois_couches_trouvees_et_filtre_couche():
    stockage.ecrire_state(_state(tache="migrer la mémoire"))
    stockage.ajouter_history(_hist(1, titre="décision mémoire"))
    _fiche(PROJET, "a", "fiche mémoire", "")
    res = index.chercher("memoire", projet=PROJET)
    assert sorted(_doc_ids(res)) == sorted(
        [f"state/{PROJET}", f"history/{_hist(1)['id']}", f"records/{PROJET}/a"]
    )
    assert "trust=agent_state" in res["texte"] and "trust=agent_history" in res["texte"]
    for couche in ("state", "history", "records"):
        seul = index.chercher("memoire", projet=PROJET, couche=couche)
        assert {r["couche"] for r in seul["resultats"]} == {couche}


def test_budget_borne_et_blocs_sautes():
    for i in range(12):
        _fiche(PROJET, f"f{i:02d}", f"mémoire {i}", "mémoire " * 400)
    res = index.chercher("memoire", projet=PROJET, max_tokens=400)
    assert 0 < len(res["resultats"]) < 12
    assert res["tokens_estimes"] <= 400
    assert res["omis"] == {"budget": 12 - len(res["resultats"])}


@pytest.mark.parametrize("valeur", [399, 4001, 1200.0, True, "1200", None])
def test_max_tokens_hors_bornes_refuse(valeur):
    with pytest.raises(ValueError, match="max_tokens : entier de 400 à 4000"):
        index.chercher("x", projet=PROJET, max_tokens=valeur)


def test_arguments_refuses():
    with pytest.raises(TypeError):
        index.chercher(3, projet=PROJET)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="couche"):
        index.chercher("x", projet=PROJET, couche="autre")
    with pytest.raises(ValueError, match="inclure_flags=True requis"):
        index.chercher("x", projet=PROJET, couche="flags")
    with pytest.raises(ValueError):
        index.chercher("x", projet="../evil")


# --- Requête FTS5 ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "requete",
    ['"', 'mém*', "NEAR(a b)", "a OR b", "titre:mémoire", "-mémoire", "(mémoire", "))((",
     '"mémoire', "mémoire AND", "^mémoire", "a:b:c", "mémoire'; DROP TABLE documents; --"],
)
def test_syntaxe_fts5_traitee_comme_texte(requete):
    _fiche(PROJET, "a", "mémoire", "")
    res = index.chercher(requete, projet=PROJET)  # aucune erreur
    assert isinstance(res["resultats"], list)


def test_mots_de_syntaxe_sont_du_texte():
    _fiche(PROJET, "a", "near and or", "")
    _fiche(PROJET, "b", "mémoire seule", "")
    assert _doc_ids(index.chercher("NEAR", projet=PROJET)) == [f"records/{PROJET}/a"]
    assert _doc_ids(index.chercher("mémoire*", projet=PROJET)) == [f"records/{PROJET}/b"]
    assert _doc_ids(index.chercher("titre:mémoire", projet=PROJET)) == [f"records/{PROJET}/b"]


def test_requete_tronquee_a_16_mots():
    _fiche(PROJET, "a", "seul17 mot", "")
    seize = " ".join(f"zz{i}" for i in range(16))
    assert index._requete_fts(f"{seize} seul17") == " OR ".join(f'"zz{i}"' for i in range(16))
    assert index._requete_fts("a:b -c (d) \"e\"") == '"a" OR "b" OR "c" OR "d" OR "e"'
    # Le 17e mot ne compte pas.
    assert index.chercher(f"{seize} seul17", projet=PROJET)["resultats"] == []
    assert _doc_ids(index.chercher(f"seul17 {seize}", projet=PROJET)) == [f"records/{PROJET}/a"]


# --- Portée et flags ------------------------------------------------------------------------


def test_portee_projet_et_global_puis_toutes_cles():
    _fiche(PROJET, "a", "mémoire projet", "")
    _fiche("_global", "g", "mémoire globale", "")
    _fiche(AUTRE, "o", "mémoire autre projet", "")
    stockage.ecrire_state(_state(AUTRE, tache="mémoire autre"))
    defaut = index.chercher("memoire", projet=PROJET)
    assert sorted(_doc_ids(defaut)) == sorted([f"records/{PROJET}/a", "records/_global/g"])
    assert _doc_ids(index.chercher("memoire", projet=None)) == ["records/_global/g"]
    tout = index.chercher("memoire", projet=PROJET, toutes_cles=True)
    assert sorted(_doc_ids(tout)) == sorted([
        f"records/{PROJET}/a", "records/_global/g", f"records/{AUTRE}/o", f"state/{AUTRE}",
    ])


def test_flags_absents_par_defaut_presents_avec_option():
    stockage.creer_flag(_flag(1, detail="il manque la mémoire"))
    assert index.chercher("memoire", projet=PROJET)["resultats"] == []
    assert index.reindexer() == {
        "ajoutes": 0, "modifies": 0, "supprimes": 0, "inchanges": 0, "illisibles": 0,
        "doublons": 0,
    }
    avec = index.chercher("memoire", projet=PROJET, inclure_flags=True)
    assert _doc_ids(avec) == [f"flags/{_flag(1)['id']}"]
    assert avec["resultats"][0]["couche"] == "flags"
    assert avec["texte"] == ""  # le texte libre d'un flag n'entre jamais dans le texte rendu
    # Redevenu absent par défaut, même une fois indexé.
    assert index.chercher("memoire", projet=PROJET)["resultats"] == []
    assert _doc_ids(index.chercher("memoire", projet=PROJET, couche="flags", inclure_flags=True))


def test_flag_secret_omis_et_compte():
    chemin = chemins.memoire() / "flags" / "20261201T000001Z-0000000b.json"
    chemin.parent.mkdir(parents=True)
    chemin.write_text(
        '{"schema":1,"detail":"' + JETON + '"}', encoding="utf-8"
    )
    res = index.chercher("signalement", projet=PROJET, inclure_flags=True)
    assert res["omis"] == {}  # scope inconnu (fichier illisible) : hors de la portée
    assert index.reindexer(inclure_flags=True)["inchanges"] == 1


# --- Incrémental ----------------------------------------------------------------------------


def test_reindexation_incrementale_compteurs():
    zero = dict.fromkeys(
        ("ajoutes", "modifies", "supprimes", "inchanges", "illisibles", "doublons"), 0
    )
    a = _fiche(PROJET, "a", "mémoire", "")
    _fiche(PROJET, "b", "autre", "")
    stockage.ecrire_state(_state())
    assert index.reindexer() == {**zero, "ajoutes": 3}
    assert index.reindexer() == {**zero, "inchanges": 3}
    # Modification de a seul (taille différente).
    texte = a.read_text(encoding="utf-8").replace("mémoire", "mémoire modifiée")
    a.write_text(texte, encoding="utf-8")
    assert index.reindexer() == {**zero, "modifies": 1, "inchanges": 2}
    assert _doc_ids(index.chercher("modifiée", projet=PROJET)) == [f"records/{PROJET}/a"]
    # Ajout.
    _fiche(PROJET, "c", "nouveau", "")
    assert index.reindexer() == {**zero, "ajoutes": 1, "inchanges": 3}
    # Suppression.
    a.unlink()
    assert index.reindexer() == {**zero, "supprimes": 1, "inchanges": 3}
    assert index.chercher("modifiée", projet=PROJET)["resultats"] == []


def test_modification_a_taille_egale_detectee_par_mtime():
    zero = dict.fromkeys(("ajoutes", "supprimes", "illisibles", "doublons"), 0)
    f = _fiche(PROJET, "a", "alpha", "")
    index.reindexer()
    f.write_text(f.read_text(encoding="utf-8").replace("alpha", "gamma"), encoding="utf-8")
    _decaler(f)
    assert index.reindexer() == {**zero, "modifies": 1, "inchanges": 0}
    assert _doc_ids(index.chercher("gamma", projet=PROJET)) == [f"records/{PROJET}/a"]
    assert index.chercher("alpha", projet=PROJET)["resultats"] == []


def test_history_une_ligne_ajoutee_ne_relit_que_ce_fichier():
    stockage.ajouter_history(_hist(1, titre="premier"))
    stockage.ecrire_state(_state())
    index.reindexer()
    stockage.ajouter_history(_hist(2, titre="deuxieme"))
    compteurs = index.reindexer()
    assert (compteurs["modifies"], compteurs["inchanges"], compteurs["ajoutes"]) == (1, 1, 0)
    assert len(index.chercher("premier deuxieme", projet=PROJET)["resultats"]) == 2


def test_history_annulee_et_annulation_ne_sont_pas_rendues():
    stockage.ajouter_history(_hist(1, titre="trompeur"))
    stockage.ajouter_history(_hist(2, titre="correctif", annule=_hist(1)["id"], raison="erreur"))
    res = index.chercher("trompeur correctif", projet=PROJET)
    assert res["resultats"] == []
    assert res["omis"] == {"annulee": 1, "annulation": 1}


def test_fiche_expiree_traitee_comme_stale_en_recherche():
    # verified_at 2026-12-01 + 365 jours : valide jusqu'au 2027-12-01 inclus.
    _fiche(PROJET, "a", "mémoire datée", "")
    _fiche(PROJET, "b", "mémoire longue", "", ttl_days=3650)
    _fiche(PROJET, "c", "mémoire sans fin", "", verified_at="9999-12-01", ttl_days=3650)
    res = index.chercher("memoire", projet=PROJET, aujourd_hui="2027-12-01")
    assert sorted(_doc_ids(res)) == [f"records/{PROJET}/{s}" for s in "abc"]
    assert res["omis"] == {}
    res = index.chercher("memoire", projet=PROJET, aujourd_hui=date(2027, 12, 2))
    assert sorted(_doc_ids(res)) == [f"records/{PROJET}/b", f"records/{PROJET}/c"]
    assert res["omis"] == {"expire": 1}
    assert "mémoire datée" not in res["texte"]
    with pytest.raises(ValueError):
        index.chercher("memoire", projet=PROJET, aujourd_hui="hier")
    with pytest.raises(TypeError):
        index.chercher("memoire", projet=PROJET, aujourd_hui=20271202)


def test_expiration_suit_la_modification_de_la_fiche():
    _fiche(PROJET, "a", "mémoire datée", "")
    assert index.chercher("memoire", projet=PROJET, aujourd_hui="2027-12-02")["omis"] == {
        "expire": 1
    }
    _fiche(PROJET, "a", "mémoire datée", "", ttl_days=3650)  # taille changée : réindexée
    res = index.chercher("memoire", projet=PROJET, aujourd_hui="2027-12-02")
    assert _doc_ids(res) == [f"records/{PROJET}/a"] and res["omis"] == {}


def test_correspondances_au_dela_de_la_limite_comptees():
    for i in range(60):
        _fiche(PROJET, f"f{i:02d}", f"mémoire {i}", "")
    res = index.chercher("memoire", projet=PROJET, max_tokens=4000)
    assert res["omis"]["limite"] == 10
    assert len(res["resultats"]) + res["omis"].get("budget", 0) == 50


def test_dossier_state_en_jonction_compte_en_portee_par_defaut(tmp_path):
    ailleurs = tmp_path / "ailleurs"
    ailleurs.mkdir()
    chemins.memoire().mkdir(parents=True, exist_ok=True)
    _jonction(ailleurs, chemins.memoire() / "state")
    _fiche(PROJET, "ok", "mémoire", "")
    res = index.chercher("memoire", projet=PROJET)
    assert _doc_ids(res) == [f"records/{PROJET}/ok"]
    assert res["omis"] == {"lien": 1}


def test_fiche_stale_et_deprecated_non_rendues_mais_comptees():
    _fiche(PROJET, "a", "mémoire ancienne", "", status="stale")
    _fiche(PROJET, "b", "mémoire morte", "", status="deprecated")
    res = index.chercher("memoire", projet=PROJET)
    assert res["resultats"] == [] and res["omis"] == {"stale": 1, "deprecated": 1}


# --- Re-filtrage à la lecture ---------------------------------------------------------------


def test_fiche_avec_secret_ou_invalide_omise_et_comptee():
    _fiche(PROJET, "ok", "mémoire valide", "")
    _fiche(PROJET, "secret", "mémoire", f"le jeton {JETON}\n")
    _fiche(PROJET, "inconnu", "mémoire", "", champ_inconnu="x")
    sans = chemins.memoire() / "records" / PROJET / "sans.md"
    sans.write_text("pas de frontmatter mémoire\n", encoding="utf-8")
    mauvais_id = _fiche(PROJET, "mauvais", "mémoire", "", id=f"{PROJET}/ailleurs")
    assert mauvais_id.exists()
    res = index.chercher("memoire", projet=PROJET)
    assert _doc_ids(res) == [f"records/{PROJET}/ok"]
    assert res["omis"] == {"secret": 1, "invalide": 3}
    assert JETON not in res["texte"]


def test_state_et_history_avec_secret_omis(tmp_path):
    racine = chemins.memoire()
    (racine / "state").mkdir(parents=True)
    (racine / "history").mkdir(parents=True)
    (racine / "state" / f"{PROJET}.json").write_text(
        f'{{"schema":1,"projet":"{PROJET}","tache":"mémoire {JETON}"}}', encoding="utf-8"
    )
    stockage.ajouter_history(_hist(1, titre="mémoire saine"))
    with open(racine / "history" / f"{PROJET}.jsonl", "a", encoding="utf-8") as f:
        f.write('{"schema":1,"titre":"mémoire ' + JETON + '"}\n')
        f.write("pas du json mémoire\n")
    res = index.chercher("memoire", projet=PROJET)
    assert _doc_ids(res) == [f"history/{_hist(1)['id']}"]
    assert res["omis"] == {"secret": 2, "invalide": 1}


def test_contenu_indexe_refiltre_a_la_lecture():
    _fiche(PROJET, "a", "mémoire", "")
    index.reindexer()
    conn = sqlite3.connect(chemins.index_memoire())
    conn.execute("UPDATE documents SET contenu = ?", (f"mémoire {JETON}",))
    conn.commit()
    conn.close()
    res = index.chercher("memoire", projet=PROJET)
    assert res["resultats"] == [] and res["omis"] == {"secret": 1}


def test_lien_symbolique_omis(tmp_path):
    cible = tmp_path / "ailleurs.md"
    cible.write_text("---\n---\nmémoire\n", encoding="utf-8")
    dossier = chemins.memoire() / "records" / PROJET
    dossier.mkdir(parents=True)
    try:
        (dossier / "lien.md").symlink_to(cible)
    except OSError:
        pytest.skip("lien symbolique non autorisé")
    _fiche(PROJET, "ok", "mémoire", "")
    res = index.chercher("memoire", projet=PROJET)
    assert _doc_ids(res) == [f"records/{PROJET}/ok"]
    assert res["omis"] == {"lien": 1}


# --- Base corrompue, version, repli mémoire -------------------------------------------------


def test_base_corrompue_reconstruite():
    _fiche(PROJET, "a", "mémoire", "")
    chemin = chemins.index_memoire()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(os.urandom(4096))
    res = index.chercher("memoire", projet=PROJET)
    assert _doc_ids(res) == [f"records/{PROJET}/a"]
    assert index.reindexer()["inchanges"] == 1  # reconstruite sur disque
    conn = sqlite3.connect(chemin)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
    conn.close()


def test_user_version_different_reconstruit():
    _fiche(PROJET, "a", "mémoire", "")
    index.reindexer()
    conn = sqlite3.connect(chemins.index_memoire())
    conn.execute("PRAGMA user_version=7")
    conn.execute("DELETE FROM documents")
    conn.commit()
    conn.close()
    assert index.reindexer()["ajoutes"] == 1
    conn = sqlite3.connect(chemins.index_memoire())
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
    conn.close()


def test_colonnes_anciennes_a_version_egale_reconstruites():
    chemin = chemins.index_memoire()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(chemin)
    conn.execute(
        "CREATE TABLE documents(doc_id TEXT PRIMARY KEY, couche TEXT, scope TEXT, chemin TEXT, "
        "mtime_ns INT, taille INT, status TEXT, verified_at TEXT, trust TEXT, contenu TEXT)"
    )
    conn.execute("PRAGMA user_version=1")
    conn.commit()
    conn.close()
    _fiche(PROJET, "a", "mémoire", "")
    assert _doc_ids(index.chercher("memoire", projet=PROJET)) == [f"records/{PROJET}/a"]


def test_tables_sans_version_reconstruites():
    chemin = chemins.index_memoire()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(chemin)
    conn.execute("CREATE TABLE documents(x)")
    conn.commit()
    conn.close()
    _fiche(PROJET, "a", "mémoire", "")
    assert _doc_ids(index.chercher("memoire", projet=PROJET)) == [f"records/{PROJET}/a"]


def test_index_hors_du_clone_memoire():
    _fiche(PROJET, "a", "mémoire", "")
    index.reindexer()
    assert chemins.index_memoire().exists()
    assert chemins.memoire() not in chemins.index_memoire().parents


def test_base_corrompue_non_supprimable_repli_memoire(monkeypatch):
    _fiche(PROJET, "a", "mémoire", "")
    chemin = chemins.index_memoire()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(os.urandom(4096))
    avant = chemin.read_bytes()
    original = Path.unlink

    def verrouille(self, *args, **kwargs):  # fichier tenu ouvert sous Windows
        if self.name.startswith(chemin.name):
            raise PermissionError("tenu ouvert")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", verrouille)
    res = index.chercher("memoire", projet=PROJET)
    assert _doc_ids(res) == [f"records/{PROJET}/a"]
    assert chemin.read_bytes() == avant  # la base illisible n'a pas été touchée


def test_erreur_de_verrou_non_prise_pour_une_corruption(monkeypatch):
    _fiche(PROJET, "a", "mémoire", "")
    index.reindexer()
    verrou = sqlite3.connect(chemins.index_memoire(), isolation_level=None)
    verrou.execute("BEGIN IMMEDIATE")
    monkeypatch.setattr(index, "_ouvrir", lambda cible: _ouvrir_court(cible))
    try:
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            index.reindexer()
    finally:
        verrou.execute("ROLLBACK")
        verrou.close()
    assert index.reindexer()["inchanges"] == 1  # base intacte, jamais reconstruite


def _ouvrir_court(cible):
    conn = sqlite3.connect(str(cible), timeout=0.2, isolation_level=None)
    conn.execute("PRAGMA busy_timeout=200")
    return conn


# --- Lecture des records pour P1.6 ----------------------------------------------------------


def test_lire_records_valides_et_omis():
    _fiche(PROJET, "a", "Titre A", "corps A\n", tags=["x-y"])
    _fiche(PROJET, "b", "Titre B", "corps B\n")
    _fiche(PROJET, "mauvais", "Titre", "", status="inconnu")
    _fiche("_global", "g", "Globale", "g\n")
    lecture = records.lire_records(PROJET)
    assert lecture.omis == 1
    assert [r["id"] for r in lecture.valeurs] == [f"{PROJET}/a", f"{PROJET}/b"]
    a = lecture.valeurs[0]
    assert a["verified_at"] == "2026-12-01" and a["corps"] == "corps A\n" and a["tags"] == ["x-y"]
    assert [r["id"] for r in records.lire_records("_global").valeurs] == ["_global/g"]
    assert records.lire_records(AUTRE) == ([], 0)
    with pytest.raises(ValueError):
        records.lire_records("../x")


def test_lire_records_alimente_empaqueter_contexte():
    from pilotage.noyau import memoire

    _fiche(PROJET, "a", "Titre A", "corps A\n")
    lecture = records.lire_records(PROJET)
    res = memoire.empaqueter_contexte(
        None, lecture.valeurs, [], 0, max_tokens=1500, nonce="0" * 32, aujourd_hui="2026-12-08",
    )
    assert res["inclus"] == [f"records/{PROJET}/a"]


# --- Concurrence ----------------------------------------------------------------------------

_BOUCLE = """
import sys, time
from pilotage.memoire import index
fin = time.monotonic() + float(sys.argv[1])
n = 0
while time.monotonic() < fin:
    index.reindexer()
    index.chercher("memoire", projet="proprio--demo", max_tokens=4000)
    n += 1
print(n)
"""


def test_acces_concurrent_sans_database_is_locked():
    for i in range(5):
        _fiche(PROJET, f"init{i}", f"mémoire {i}", "")
    enfants = [
        subprocess.Popen(
            [sys.executable, "-c", _BOUCLE, "4"], cwd=RACINE_DEPOT, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        for _ in range(2)
    ]
    try:
        fin = time.monotonic() + 3
        n = 0
        while time.monotonic() < fin:  # troisième acteur : écrit des fichiers
            _fiche(PROJET, f"w{n % 20}", f"mémoire écrite {n}", "x" * n)
            stockage.ecrire_state(_state(tache=f"mémoire {n}"))
            n += 1
    finally:
        sorties = [e.communicate(timeout=120) for e in enfants]
    for enfant, (sortie, erreur) in zip(enfants, sorties, strict=True):
        assert enfant.returncode == 0, erreur
        assert "locked" not in erreur
        assert int(sortie.strip()) >= 1
    assert index.reindexer()["illisibles"] == 0
    assert len(index.chercher("memoire", projet=PROJET, max_tokens=4000)["resultats"]) >= 5


@pytest.mark.skipif(os.name != "nt", reason="préfixe étendu propre à Windows")
def test_lire_records_racine_resolue_en_forme_etendue(monkeypatch):
    # `resolve()` peut rendre `\?\C:\...` : la racine et la cible doivent être normalisées pareil.
    _fiche(PROJET, "a", "Titre A", "corps A\n")
    reel = Path.resolve

    def etendu(self, *args, **kwargs):
        resolu = reel(self, *args, **kwargs)
        return Path(chr(92) * 2 + "?" + chr(92) + str(resolu))

    monkeypatch.setattr(Path, "resolve", etendu)
    assert [r["id"] for r in records.lire_records(PROJET).valeurs] == [f"{PROJET}/a"]
