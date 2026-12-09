"""`memoire/sync_git.py` : synchro du clone mémoire contre un dépôt nu local, `gh` doublé (P1.5).

Aucun test ne contacte GitHub : `https://github.com/proprio-test/memoire-test.git` est réécrit
vers un dépôt nu sous `tmp_path` par `url.<…>.insteadOf` d'une configuration git isolée, et la
frontière `gh` (`sync_git._executeur`) est remplacée par un faux. Seuls l'horloge, la pause
aléatoire, `git` (dépôts locaux) et `gh` sont doublés.
"""

import json
import os
import shutil
import stat
import subprocess
import sys
from datetime import datetime

import pytest

from pilotage import chemins
from pilotage.memoire import stockage, sync_git
from tests.test_memoire_stockage import _TENIR, _jonction, _lancer

DEPOT = "proprio-test/memoire-test"
MESSAGE = "memoire(pc-test): 2026-12-08 09:05"
ATTRIBUTS = "* text eol=lf\nhistory/*.jsonl merge=union\n"
_PAUSE_REELLE = sync_git._pause  # avant le doublage de la fixture


def g(args, cwd=None):
    return sync_git.git_ok(args, cwd)


def poser(racine, relatif, texte):
    chemin = racine / relatif
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(texte, encoding="utf-8", newline="")
    return chemin


def arbre(nu, ref="main"):
    return sorted(g(["--git-dir", str(nu), "ls-tree", "-r", "--name-only", ref]).split())


def lire(nu, chemin, ref="main"):
    return g(["--git-dir", str(nu), "show", f"{ref}:{chemin}"])


def nb_commits(nu, ref="main"):
    resultat = sync_git.git(["--git-dir", str(nu), "rev-list", "--count", ref])
    return int(resultat.stdout) if resultat.returncode == 0 else 0


@pytest.fixture(autouse=True)
def environnement(monkeypatch):
    monkeypatch.setenv("COMPUTERNAME", "PC-Test")
    monkeypatch.setattr(sync_git, "_maintenant", lambda: datetime(2026, 12, 8, 9, 5))
    attentes: list[float] = []
    monkeypatch.setattr(sync_git, "_attendre", attentes.append)
    monkeypatch.setattr(sync_git, "_pause", lambda: 0.25)
    return attentes


@pytest.fixture
def nu(tmp_path, monkeypatch):
    """Dépôt nu vide, joignable par l'URL GitHub de `depot_memoire`."""
    depot = tmp_path / "distant.git"
    config = tmp_path / "gitconfig"
    config.write_text(
        "[user]\n\tname = Test\n\temail = test@example.invalid\n"
        "[init]\n\tdefaultBranch = main\n[commit]\n\tgpgsign = false\n"
        f'[url "{depot.as_uri()}"]\n\tinsteadOf = {sync_git.url_distant(DEPOT)}\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    # Le dépôt nu tient lieu de github.com : son URL effective est admise comme `depot_memoire`.
    vrai = sync_git.depot_de_url
    monkeypatch.setattr(
        sync_git, "depot_de_url", lambda url: DEPOT if url.strip() == depot.as_uri() else vrai(url)
    )
    g(["init", "--quiet", "--bare", str(depot)])
    return depot


def autre_clone(tmp_path, nu, nom="autre"):
    """Clone d'un autre PC, sur `main`, qui pousse directement dans le dépôt nu."""
    chemin = tmp_path / nom
    g(["clone", "--quiet", str(nu), str(chemin)])
    return chemin


def pousser_depuis(clone, relatif, texte, message="autre pc"):
    poser(clone, relatif, texte)
    g(["add", "--", relatif], clone)
    g(["commit", "--quiet", "-m", message], clone)
    g(["pull", "--quiet", "--rebase", "origin", "main"], clone)
    g(["push", "--quiet", "origin", "HEAD:main"], clone)


def amorcer(tmp_path, nu):
    """Dépôt nu avec `main` : `.gitattributes`, un state et un history d'un autre PC."""
    graine = tmp_path / "graine"
    g(["init", "--quiet", "-b", "main", str(graine)])
    poser(graine, ".gitattributes", ATTRIBUTS)
    poser(graine, "state/p.json", '{"v": 0}\n')
    poser(graine, "history/p.jsonl", '{"n": 0}\n')
    g(["add", "--", ".gitattributes", "state", "history"], graine)
    g(["commit", "--quiet", "-m", "graine"], graine)
    g(["push", "--quiet", str(nu), "main"], graine)


@pytest.fixture
def gh(monkeypatch):
    """`gh` doublé : `isPrivate` répond, dans l'ordre, `etat.reponses` (vrai ensuite) ;
    `etat.pendant(n)` est appelé à chaque appel (geste d'un autre PC)."""
    etat = type("EtatGh", (), {})()
    etat.reponses, etat.appels, etat.pendant = [], [], None

    def executeur(args, delai):
        assert args == ["repo", "view", f"github.com/{DEPOT}", "--json", "isPrivate"]
        assert delai == sync_git.DELAI_GH_S
        etat.appels.append(args)
        if etat.pendant is not None:
            etat.pendant(len(etat.appels))
        reponse = etat.reponses.pop(0) if etat.reponses else True
        if reponse == "delai":
            raise subprocess.TimeoutExpired(["gh"], delai)
        if reponse == "absent":
            return None  # `gh` introuvable : ce que rend le vrai exécuteur
        if reponse == "echec":
            return subprocess.CompletedProcess(args, 1, "", "HTTP 401")
        if isinstance(reponse, str):
            return subprocess.CompletedProcess(args, 0, reponse, "")
        return subprocess.CompletedProcess(args, 0, json.dumps({"isPrivate": reponse}), "")

    monkeypatch.setattr(sync_git, "_executeur", executeur)
    return etat


def clone():
    return chemins.memoire()


REFUS = [
    False, "echec", "delai", "absent", "pas du json", "{}", '{"isPrivate": "true"}',
    '[{"isPrivate": true}]', '{"visibility": "PRIVATE"}',
]


# --- Clone initial et .gitattributes -------------------------------------------------------------


def test_premier_sync_sur_depot_vide_clone_ecrit_gitattributes_et_pousse(nu, gh):
    resultat = sync_git.synchroniser()
    assert (resultat.clone, resultat.tire, resultat.commit, resultat.pousse, resultat.essais) == (
        True, False, True, True, 1)
    assert resultat.message == (
        "Synchronisation de la mémoire : clone mémoire créé, dépôt mémoire encore vide, "
        "modifications commitées, poussé (1 essai)."
    )
    assert arbre(nu) == [".gitattributes"]
    assert lire(nu, ".gitattributes") == ATTRIBUTS
    assert g(["--git-dir", str(nu), "log", "-1", "--format=%s", "main"]).strip() == MESSAGE
    assert len(gh.appels) == 3  # avant clone, avant pull, avant push
    assert g(["symbolic-ref", "--short", "HEAD"], clone()).strip() == "main"


def test_clone_initial_d_un_depot_rempli_sans_rien_pousser(tmp_path, nu, gh):
    amorcer(tmp_path, nu)
    resultat = sync_git.synchroniser()
    assert (resultat.clone, resultat.tire, resultat.commit, resultat.pousse, resultat.essais) == (
        True, True, False, False, 0)
    assert (clone() / "state" / "p.json").read_text(encoding="utf-8") == '{"v": 0}\n'
    assert nb_commits(nu) == 1
    assert len(gh.appels) == 2


def test_clone_refuse_si_le_dossier_memoire_existe_sans_etre_un_clone(nu, gh):
    poser(clone(), "state/x.json", "{}\n")
    with pytest.raises(sync_git.ErreurGit, match="existe sans être un clone"):
        sync_git.synchroniser()
    assert nb_commits(nu) == 0


def test_gitattributes_complete_un_fichier_existant_sans_doublon(tmp_path):
    clone().mkdir(parents=True)
    poser(clone(), ".gitattributes", "*.png binary")
    assert sync_git.initialiser_depot() is True
    assert (clone() / ".gitattributes").read_text(encoding="utf-8") == "*.png binary\n" + ATTRIBUTS
    assert sync_git.initialiser_depot() is False


def test_initialiser_depot_ecrit_le_contenu_exact():
    clone().mkdir(parents=True)
    assert sync_git.initialiser_depot() is True
    assert (clone() / ".gitattributes").read_bytes() == ATTRIBUTS.encode()


def test_initialiser_depot_sans_dossier_memoire():
    with pytest.raises(sync_git.ErreurSync, match="dossier mémoire absent"):
        sync_git.initialiser_depot()


# --- isPrivate en échec fermé --------------------------------------------------------------------


@pytest.mark.parametrize("reponse", REFUS)
def test_is_private_non_confirme_refuse_avant_clone(nu, gh, reponse):
    gh.reponses = [reponse]
    with pytest.raises(sync_git.DepotNonPrive, match="n'est pas confirmé privé"):
        sync_git.synchroniser()
    assert not (clone() / ".git").exists()
    assert len(gh.appels) == 1


@pytest.mark.parametrize("reponse", REFUS)
def test_is_private_non_confirme_refuse_avant_pull(tmp_path, nu, gh, reponse):
    sync_git.synchroniser()
    autre = autre_clone(tmp_path, nu)
    pousser_depuis(autre, "state/q.json", "{}\n")
    tete = g(["rev-parse", "HEAD"], clone())
    poser(clone(), "state/p.json", "{}\n")
    gh.reponses = [reponse]
    with pytest.raises(sync_git.DepotNonPrive):
        sync_git.synchroniser()
    assert g(["rev-parse", "HEAD"], clone()) == tete  # ni commit ni pull
    assert not (clone() / "state" / "q.json").exists()


@pytest.mark.parametrize("reponse", REFUS)
def test_is_private_non_confirme_refuse_avant_push(nu, gh, reponse):
    sync_git.synchroniser()
    avant = nb_commits(nu)
    poser(clone(), "state/p.json", "{}\n")
    gh.reponses = [True, reponse]
    with pytest.raises(sync_git.DepotNonPrive):
        sync_git.synchroniser()
    assert nb_commits(nu) == avant
    assert len(gh.appels) == 3 + 2


def test_depot_non_configure_refuse_sans_git_ni_gh(monkeypatch, gh):
    monkeypatch.delenv(chemins.VARIABLE_DEPOT_MEMOIRE)
    with pytest.raises(sync_git.ConfigurationMemoire, match="'depot_memoire' absent"):
        sync_git.synchroniser()
    assert gh.appels == []
    assert not clone().exists()


def test_memoire_contenant_la_racine_locale_refusee(monkeypatch, tmp_path, gh):
    monkeypatch.delenv(chemins.VARIABLE_RACINE)
    chemins.chemin_config().parent.mkdir(parents=True)
    chemins.chemin_config().write_text(
        json.dumps({"memoire": str(tmp_path), "depot_memoire": DEPOT}), encoding="utf-8"
    )
    with pytest.raises(sync_git.ConfigurationMemoire, match="contient la racine locale"):
        sync_git.synchroniser()
    assert gh.appels == []


# --- URL effective d'origin ----------------------------------------------------------------------


@pytest.mark.parametrize("cle", ["remote.origin.url", "remote.origin.pushurl"])
def test_origine_d_un_autre_depot_refusee_sans_gh(nu, gh, cle):
    sync_git.synchroniser()
    avant = nb_commits(nu)
    g(["config", cle, "https://github.com/proprio-test/public.git"], clone())
    poser(clone(), "state/p.json", "{}\n")
    gh.appels.clear()
    with pytest.raises(sync_git.DepotNonPrive, match="ne désigne pas proprio-test/memoire-test"):
        sync_git.synchroniser()
    assert gh.appels == []
    assert nb_commits(nu) == avant


def test_push_insteadof_vers_un_autre_depot_refuse(tmp_path, nu, gh):
    sync_git.synchroniser()
    autre = tmp_path / "autre.git"
    g(["init", "--quiet", "--bare", str(autre)])
    config = tmp_path / "gitconfig"
    config.write_text(
        config.read_text("utf-8")
        + f'[url "{autre.as_uri()}"]\n\tpushInsteadOf = {sync_git.url_distant(DEPOT)}\n',
        encoding="utf-8",
    )
    poser(clone(), "state/p.json", "{}\n")
    gh.appels.clear()
    with pytest.raises(sync_git.DepotNonPrive):
        sync_git.synchroniser()
    assert gh.appels == []
    assert g(["--git-dir", str(autre), "for-each-ref"]) == ""


def test_insteadof_avant_clone_vers_un_autre_depot_refuse(tmp_path, nu, gh):
    autre = tmp_path / "autre.git"
    g(["init", "--quiet", "--bare", str(autre)])
    config = tmp_path / "gitconfig"
    config.write_text(
        config.read_text("utf-8").replace(nu.as_uri(), autre.as_uri()), encoding="utf-8"
    )
    with pytest.raises(sync_git.DepotNonPrive, match="ne désigne pas"):
        sync_git.synchroniser()
    assert gh.appels == []
    assert not (clone() / ".git").exists()
    assert g(["--git-dir", str(autre), "for-each-ref"]) == ""


# --- Commit limité -------------------------------------------------------------------------------


def test_commit_limite_a_state_history_flags_sans_tmp_ni_records(nu, gh):
    sync_git.synchroniser()
    m = clone()
    poser(m, "state/p.json", '{"v": 1}\n')
    poser(m, "history/p.jsonl", '{"n": 1}\n')
    poser(m, "flags/f1.json", "{}\n")
    poser(m, "state/p.json.tmp", "partiel")
    poser(m, "flags/f2.json.tmp", "partiel")
    poser(m, "flags/F3.JSON.TMP", "partiel")  # casse indifférente (Windows)
    poser(m, "records/_global/regle.md", "# humain\n")
    poser(m, "notes.txt", "hors couches\n")
    g(["add", "--", "records/_global/regle.md"], m)  # indexé à la main : jamais commité
    resultat = sync_git.synchroniser()
    assert (resultat.commit, resultat.pousse, resultat.essais) == (True, True, 1)
    assert arbre(nu) == [".gitattributes", "flags/f1.json", "history/p.jsonl", "state/p.json"]
    assert g(["--git-dir", str(nu), "log", "-1", "--format=%s", "main"]).strip() == MESSAGE
    assert (m / "records" / "_global" / "regle.md").is_file()
    assert (m / "state" / "p.json.tmp").is_file()


def test_flag_vide_orphelin_retire_et_jamais_commite(nu, gh):
    sync_git.synchroniser()
    m = clone()
    poser(m, "flags/vide.json", "")
    poser(m, "flags/plein.json", "{}\n")
    resultat = sync_git.synchroniser()
    assert (resultat.commit, resultat.pousse) == (True, True)
    assert not (m / "flags" / "vide.json").exists()
    assert arbre(nu) == [".gitattributes", "flags/plein.json"]


def test_suppression_d_un_fichier_suivi_est_commitee(nu, gh):
    sync_git.synchroniser()
    poser(clone(), "flags/f1.json", "{}\n")
    sync_git.synchroniser()
    (clone() / "flags" / "f1.json").unlink()
    (clone() / "flags").rmdir()
    assert sync_git.synchroniser().commit is True
    assert arbre(nu) == [".gitattributes"]


def test_rien_a_commiter_rien_a_pousser(nu, gh):
    sync_git.synchroniser()
    avant = nb_commits(nu)
    resultat = sync_git.synchroniser()
    assert (resultat.clone, resultat.tire, resultat.commit, resultat.pousse) == (
        False, True, False, False)
    assert resultat.message == (
        "Synchronisation de la mémoire : dépôt mémoire tiré, rien à commiter, rien à pousser."
    )
    assert nb_commits(nu) == avant


def test_jonction_sous_state_refusee_sans_commit(tmp_path, nu, gh):
    sync_git.synchroniser()
    avant = nb_commits(nu)
    dehors = tmp_path / "dehors"
    poser(dehors, "secret.json", "{}\n")
    (clone() / "state").mkdir()
    _jonction(dehors, clone() / "state" / "lien")
    with pytest.raises(sync_git.LienRefuse, match="state/lien"):
        sync_git.synchroniser()
    assert nb_commits(nu) == avant
    assert g(["status", "--porcelain", "--", "state"], clone()) == "?? state/\n"


def test_dossier_flags_lien_refuse(tmp_path, nu, gh):
    sync_git.synchroniser()
    dehors = tmp_path / "dehors"
    dehors.mkdir()
    _jonction(dehors, clone() / "flags")
    with pytest.raises(sync_git.LienRefuse, match="flags$"):
        sync_git.synchroniser()


# --- pull --rebase, conflits, union --------------------------------------------------------------


def test_pull_rebase_garde_un_historique_lineaire(tmp_path, nu, gh):
    sync_git.synchroniser()
    autre = autre_clone(tmp_path, nu)
    pousser_depuis(autre, "state/q.json", '{"q": 1}\n')
    poser(clone(), "state/p.json", '{"p": 1}\n')
    resultat = sync_git.synchroniser()
    assert (resultat.tire, resultat.commit, resultat.pousse) == (True, True, True)
    assert arbre(nu) == [".gitattributes", "state/p.json", "state/q.json"]
    assert g(["--git-dir", str(nu), "rev-list", "--merges", "--count", "main"]).strip() == "0"
    assert nb_commits(nu) == 3


def test_pull_seul_tire_sans_commit_ni_push(tmp_path, nu, gh):
    sync_git.synchroniser()
    autre = autre_clone(tmp_path, nu)
    pousser_depuis(autre, "state/q.json", '{"q": 1}\n')
    poser(clone(), "state/p.json", '{"p": 1}\n')
    gh.appels.clear()
    resultat = sync_git.synchroniser(pull_seul=True)
    assert (resultat.tire, resultat.commit, resultat.pousse, resultat.essais) == (
        True, False, False, 0)
    assert resultat.message == "Synchronisation de la mémoire : dépôt mémoire tiré."
    assert (clone() / "state" / "q.json").is_file()
    assert (clone() / "state" / "p.json").read_text(encoding="utf-8") == '{"p": 1}\n'
    assert arbre(nu) == [".gitattributes", "state/q.json"]
    assert len(gh.appels) == 1


def test_conflit_de_rebase_abandonne_clone_propre(tmp_path, nu, gh):
    amorcer(tmp_path, nu)
    sync_git.synchroniser()
    autre = autre_clone(tmp_path, nu)
    pousser_depuis(autre, "state/p.json", '{"v": "autre"}\n')
    distant = nb_commits(nu)
    poser(clone(), "state/p.json", '{"v": "local"}\n')
    with pytest.raises(sync_git.ConflitSync, match="rebase abandonné") as erreur:
        sync_git.synchroniser()
    assert "file:" not in str(erreur.value) and "CONFLICT" not in str(erreur.value)
    m = clone()
    assert not (m / ".git" / "rebase-merge").exists()
    assert not (m / ".git" / "rebase-apply").exists()
    assert g(["status", "--porcelain"], m) == ""
    assert g(["log", "-1", "--format=%s"], m).strip() == MESSAGE  # commit local conservé
    assert (m / "state" / "p.json").read_text(encoding="utf-8") == '{"v": "local"}\n'
    assert nb_commits(nu) == distant


def test_conflit_d_autostash_garde_les_modifications_dans_le_stash(tmp_path, nu, gh):
    amorcer(tmp_path, nu)
    sync_git.synchroniser()
    autre = autre_clone(tmp_path, nu)
    pousser_depuis(autre, "records/_global/r.md", "distant\n")
    sync_git.synchroniser(pull_seul=True)
    pousser_depuis(autre, "records/_global/r.md", "distant 2\n")
    poser(clone(), "records/_global/r.md", "édition humaine\n")
    with pytest.raises(sync_git.ConflitSync, match="stash"):
        sync_git.synchroniser(pull_seul=True)
    m = clone()
    assert g(["diff", "--name-only", "--diff-filter=U"], m) == ""
    assert (m / "records" / "_global" / "r.md").read_text(encoding="utf-8") == "distant 2\n"
    assert "édition humaine" in g(["stash", "show", "-p"], m)


def test_conflit_d_autostash_avec_code_non_nul_garde_le_stash(monkeypatch, tmp_path, nu, gh):
    """Audit P1 : un Git récent sort en code non nul (hors rebase) quand l'autostash laisse des
    marqueurs ; le conflit est reconnu quand même. Frontière `git` doublée : le vrai rebase
    tourne, seul son code de sortie est forcé à 1."""
    amorcer(tmp_path, nu)
    sync_git.synchroniser()
    autre = autre_clone(tmp_path, nu)
    pousser_depuis(autre, "records/_global/r.md", "distant\n")
    sync_git.synchroniser(pull_seul=True)
    pousser_depuis(autre, "records/_global/r.md", "distant 2\n")
    poser(clone(), "records/_global/r.md", "édition humaine\n")
    vrai_git = sync_git.git
    forces = []

    def git_recent(args, cwd=None):
        resultat = vrai_git(args, cwd)
        if args[:3] == ["rebase", "--quiet", "--autostash"]:
            forces.append(resultat.returncode)
            return subprocess.CompletedProcess(resultat.args, 1, resultat.stdout, "")
        return resultat

    monkeypatch.setattr(sync_git, "git", git_recent)
    with pytest.raises(sync_git.ConflitSync, match="stash"):
        sync_git.synchroniser(pull_seul=True)
    assert len(forces) == 1
    m = clone()
    assert g(["diff", "--name-only", "--diff-filter=U"], m) == ""
    assert (m / "records" / "_global" / "r.md").read_text(encoding="utf-8") == "distant 2\n"
    assert "édition humaine" in g(["stash", "show", "-p"], m)


def test_rebase_en_echec_sans_conflit_reste_une_erreur_git(monkeypatch, tmp_path, nu, gh):
    amorcer(tmp_path, nu)
    sync_git.synchroniser()
    autre = autre_clone(tmp_path, nu)
    pousser_depuis(autre, "state/q.json", "{}\n")
    vrai_git = sync_git.git

    def git_en_echec(args, cwd=None):
        if args[:3] == ["rebase", "--quiet", "--autostash"]:
            return subprocess.CompletedProcess(args, 1, "", "fatal")
        return vrai_git(args, cwd)

    monkeypatch.setattr(sync_git, "git", git_en_echec)
    with pytest.raises(sync_git.ErreurGit, match="git rebase a échoué : clone mémoire invalide"):
        sync_git.synchroniser(pull_seul=True)


def test_history_modifie_des_deux_cotes_fusionne_par_union(tmp_path, nu, gh):
    amorcer(tmp_path, nu)
    sync_git.synchroniser()
    autre = autre_clone(tmp_path, nu)
    pousser_depuis(autre, "history/p.jsonl", '{"n": 0}\n{"n": "autre"}\n')
    poser(clone(), "history/p.jsonl", '{"n": 0}\n{"n": "local"}\n')
    resultat = sync_git.synchroniser()
    assert resultat.pousse is True
    lignes = lire(nu, "history/p.jsonl").splitlines()
    assert lignes[0] == '{"n": 0}'
    assert sorted(lignes[1:]) == ['{"n": "autre"}', '{"n": "local"}']


# --- push : essais non-fast-forward --------------------------------------------------------------


def test_push_non_fast_forward_reessaie_apres_pull(tmp_path, nu, gh, environnement):
    sync_git.synchroniser()
    autre = autre_clone(tmp_path, nu)
    poser(clone(), "state/p.json", "{}\n")

    def concurrent(n):
        if n == 2:  # appel juste avant le premier push : un autre PC pousse entre-temps
            pousser_depuis(autre, "state/q.json", "{}\n")

    gh.appels.clear()
    gh.pendant = concurrent
    resultat = sync_git.synchroniser()
    assert (resultat.pousse, resultat.essais) == (True, 2)
    assert environnement == [0.25]
    assert arbre(nu) == [".gitattributes", "state/p.json", "state/q.json"]
    assert len(gh.appels) == 4  # avant pull, avant push, avant pull de reprise, avant push


def test_push_refuse_apres_trois_essais(tmp_path, nu, gh, environnement):
    sync_git.synchroniser()
    autre = autre_clone(tmp_path, nu)
    poser(clone(), "state/p.json", "{}\n")
    compteur = iter(range(100))

    def concurrent(n):
        if n >= 2:
            pousser_depuis(autre, f"state/q{next(compteur)}.json", "{}\n")

    gh.appels.clear()
    gh.pendant = concurrent
    with pytest.raises(sync_git.PushRefuse, match="push refusé 3 fois"):
        sync_git.synchroniser()
    assert environnement == [0.25, 0.25]
    assert "state/p.json" not in arbre(nu)
    assert len(gh.appels) == 1 + 3 + 2


def test_pause_aleatoire_dans_ses_bornes(monkeypatch):
    vus = []
    monkeypatch.setattr(sync_git.random, "uniform", lambda a, b: vus.append((a, b)) or 2.5)
    assert _PAUSE_REELLE() == 2.5
    assert vus == [(1.0, 4.0)]
    assert sync_git.ESSAIS_PUSH == 3


def test_distant_injoignable_message_sans_sortie_git(tmp_path, nu, gh):
    sync_git.synchroniser()
    shutil.rmtree(nu, onexc=lambda f, chemin, _e: (os.chmod(chemin, stat.S_IWRITE), f(chemin)))
    with pytest.raises(sync_git.ErreurGit, match="dépôt mémoire injoignable") as erreur:
        sync_git.synchroniser()
    assert "file:" not in str(erreur.value)
    assert str(tmp_path) not in str(erreur.value)


# --- verrou --------------------------------------------------------------------------------------


def test_verrou_tenu_par_un_autre_processus(monkeypatch, nu, gh):
    sync_git.synchroniser()
    avant = nb_commits(nu)
    poser(clone(), "state/p.json", "{}\n")
    monkeypatch.setattr(sync_git, "DELAI_VERROU", 0.5)
    enfant = _lancer(_TENIR, "60")
    try:
        assert enfant.stdout.readline().strip() == "pris"
        with pytest.raises(sync_git.VerrouOccupe, match="plus de 0.5 s") as erreur:
            sync_git.synchroniser()
        assert isinstance(erreur.value, stockage.ErreurVerrou)
    finally:
        enfant.kill()
        enfant.wait()
    assert nb_commits(nu) == avant
    assert sync_git.synchroniser().pousse is True


def test_verrou_libre_pendant_le_reseau_tenu_pendant_le_rebase(monkeypatch, tmp_path, nu, gh):
    """Réseau (ls-remote, fetch, push) hors verrou : une écriture d'agent passe ; commit et
    rebase sous verrou : elle attend."""
    amorcer(tmp_path, nu)
    sync_git.synchroniser()
    autre = autre_clone(tmp_path, nu)
    pousser_depuis(autre, "state/q.json", "{}\n")
    poser(clone(), "state/p.json", "{}\n")
    vrai = sync_git.git
    vus = {}

    def git_espion(args, cwd=None):
        commande = next(a for a in args if not a.startswith("-"))
        if commande in ("ls-remote", "fetch", "push", "commit", "rebase"):
            try:
                with stockage.verrou(delai=0.2):
                    vus[commande] = "libre"
            except stockage.ErreurVerrou:
                vus[commande] = "tenu"
        return vrai(args, cwd)

    monkeypatch.setattr(sync_git, "git", git_espion)
    resultat = sync_git.synchroniser()
    assert resultat.pousse is True
    assert vus == {
        "ls-remote": "libre", "fetch": "libre", "push": "libre",
        "commit": "tenu", "rebase": "tenu",
    }
    assert arbre(nu) == [
        ".gitattributes", "history/p.jsonl", "state/p.json", "state/q.json",
    ]


def test_rebase_en_cours_signale_sans_etre_abandonne(tmp_path, nu, gh):
    """Rebase laissé en cours (résolution manuelle) : refus clair, rien n'est jeté."""
    amorcer(tmp_path, nu)
    sync_git.synchroniser()
    autre = autre_clone(tmp_path, nu)
    pousser_depuis(autre, "state/p.json", '{"v": "autre"}\n')
    m = clone()
    poser(m, "state/p.json", '{"v": "local"}\n')
    g(["commit", "--quiet", "-am", "local"], m)
    g(["fetch", "--quiet", "origin"], m)
    assert sync_git.git(["rebase", "origin/main"], m).returncode != 0
    poser(m, "state/p.json", '{"v": "résolu"}\n')  # résolution manuelle en cours
    avant = nb_commits(nu)
    distant = g(["rev-parse", "refs/remotes/origin/main"], m)
    gh.appels.clear()
    with pytest.raises(sync_git.ConflitSync, match="rebase en cours") as erreur:
        sync_git.synchroniser()
    assert "CONFLICT" not in str(erreur.value)
    assert gh.appels == []  # refus avant isPrivate et avant tout fetch
    assert g(["rev-parse", "refs/remotes/origin/main"], m) == distant
    assert (m / ".git" / "rebase-merge").is_dir()
    assert (m / "state" / "p.json").read_text(encoding="utf-8") == '{"v": "résolu"}\n'
    assert nb_commits(nu) == avant


@pytest.mark.skipif(sys.platform != "win32", reason="option de lancement propre à Windows")
def test_sous_processus_sans_fenetre(monkeypatch):
    vus = []

    def faux_run(args, **options):
        vus.append(options)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(sync_git.subprocess, "run", faux_run)
    sync_git.git(["status"])
    sync_git._executeur(["repo", "view"], 1.0)
    assert all(o["creationflags"] == chemins.CREATE_NO_WINDOW for o in vus)
    assert vus[0]["env"]["GIT_TERMINAL_PROMPT"] == "0"
    assert vus[0]["timeout"] == sync_git.DELAI_GIT_S


def _etendre_resolve_si(monkeypatch, condition):
    from pathlib import Path

    reel = Path.resolve

    def etendu(self, *args, **kwargs):
        resolu = reel(self, *args, **kwargs)
        return Path(chr(92) * 2 + "?" + chr(92) + str(resolu)) if condition(self) else resolu

    monkeypatch.setattr(Path, "resolve", etendu)


@pytest.mark.skipif(os.name != "nt", reason="préfixe étendu propre à Windows")
def test_verifier_clone_tolere_la_forme_etendue(tmp_path, monkeypatch):
    clone = tmp_path / "clone"
    g(["init", "--quiet", "-b", "main", str(clone)])
    (clone / "x").mkdir()
    # Seul le clone (écrit avec `..`) se résout en forme étendue, pas la racine rendue par git.
    _etendre_resolve_si(monkeypatch, lambda p: ".." in p.parts)
    sync_git.verifier_clone(clone / "x" / "..")  # pas de faux refus


def test_verifier_clone_refuse_un_sous_dossier_du_depot(tmp_path):
    parent = tmp_path / "parent"
    g(["init", "--quiet", "-b", "main", str(parent)])
    (parent / "sous").mkdir()
    with pytest.raises(sync_git.ErreurGit, match="racine de son clone git"):
        sync_git.verifier_clone(parent / "sous")
