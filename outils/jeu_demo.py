"""Jeu de démo de l'appli (story 6.4, partie A) : un état fictif et reproductible pour la recette.

Usage : `uv run python outils/jeu_demo.py <dossier> [--variante accueil|echecs]`.
Construit sous `<dossier>` (racine locale de démo) tout ce que `lancer.py appli` lit : dépôts
fictifs (`github/`), états de session, instantanés des PC `pc-a` (ce PC) et `pc-b`, messages,
`projets.yaml`, `table-dossiers.json`, et `corrige.md` (réponses attendues du chronomètre). Puis
affiche la commande PowerShell de lancement (`PILOTAGE_DEMO=1`, valeurs fictives).

Refuse un dossier existant non vide, et tout dossier sous la racine locale par défaut (ou celle de
`config.json`) ou sous `~/.claude`. Les horodatages partent de l'heure de construction : à
construire juste avant la recette. Aucun processus lancé, aucun réseau, aucun nom de projet réel :
projets `projet-a` à `projet-q`, PC `pc-a` et `pc-b`.

Variantes : `accueil` (Flux 1, aucun bandeau) ; `echecs` = `accueil` plus deux alertes, un dépôt « à
classer », un chantier sans projet et des textes piégés (balisage, `javascript:`, chaînes longues
sans espace) à afficher tels quels.
"""

import argparse
import contextlib
import json
import os
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

DEPOT = Path(__file__).resolve().parent.parent
if str(DEPOT) not in sys.path:
    sys.path.insert(0, str(DEPOT))

from pilotage import chemins  # noqa: E402
from pilotage.noyau import alertes as catalogue  # noqa: E402
from pilotage.noyau import ids, schemas  # noqa: E402
from pilotage.noyau.schemas import ErreurValidation  # noqa: E402

VARIANTES = ("accueil", "echecs")
CE_PC = "pc-a"
AUTRE_PC = "pc-b"
PROPRIETAIRE = "demo-proprio"
DEPOT_DONNEES = "demo-proprio/donnees-demo"
PORT = 47616  # distinct du port par défaut : la démo ne coupe pas l'appli réelle
VIVANTE = "1"  # `pid_cree` des sessions vivantes en démo (voir `scan.processus.VIVANTE_DEMO`)
SEUIL_ATTENTE = timedelta(hours=9)  # l'attente « de la veille » dépasse toujours les 8 h

QUOI_PIEGES = (
    "<img src=x onerror=\"document.title='XSS'\">",
    "javascript:document.title='XSS'",
    "\"><svg onload=\"document.title='XSS'\">",
)
QUOI_LONG = "ABCDEFGHIJ" * 20  # 200 points de code, sans espace (borne d'un *quoi*)
NOTE_LONGUE = "0123456789" * 30  # 300 points de code, sans espace (borne d'une note)
NOTE_BRIEF = "Terminé : le module d'export.\nReste : brancher l'écran des réglages."


class ErreurJeuDemo(ValueError):
    """Dossier refusé ou variante inconnue."""


def _iso(instant: datetime) -> str:
    return instant.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _local(jour: date, heure: int, minute: int) -> datetime:
    """Heure murale du PC (fuseau du système, heure d'été comprise), en UTC."""
    return datetime(jour.year, jour.month, jour.day, heure, minute).astimezone(UTC)


def _uuid(n: int) -> str:
    return f"{n:08x}-1111-4222-8333-{n:012x}"


def _id_message(instant: datetime, n: int) -> str:
    return ids.valider_id(f"{instant.astimezone(UTC):%Y%m%dT%H%M%SZ}-{n:08x}")


def _depot(**champs) -> dict:
    """Faits de dépôt d'un projet stable, modifiés par `champs`."""
    faits = {
        "tag": "v1.2.0", "commits": {"docs": 1}, "prs_ouvertes": 0, "ci": "verte",
        "topics": ["status-deployed"], "stories_ouvertes": 0, "sprint_status": "present",
        "run": "aucun",
    }
    return {**faits, **champs}


def _session(projet: str, pc: str, n: int, debut: datetime, *, vivante: bool = False,
             tour: datetime | None = None, prompt: datetime | None = None,
             fin: datetime | None = None, attente: dict | None = None,
             reprise: str | None = None, branche: str = "main") -> dict:
    objet = {
        "schema": 1, "projet": projet, "pc": pc, "session": _uuid(n), "pid": 1000 + n,
        "pid_cree": VIVANTE if vivante else None, "dossier": projet, "branche": branche,
        "debut": _iso(debut),
        "statut": "finie" if fin else "attente" if attente else "active",
    }
    for cle, instant in (("dernier_tour", tour), ("dernier_prompt", prompt), ("fin", fin)):
        if instant is not None:
            objet[cle] = _iso(instant)
    if attente is not None:
        objet["attente"] = attente
    if reprise is not None:
        objet["reprise"] = reprise
    return objet


def _attente(quoi: str, depuis: datetime, type_: str | None = None,
             source: str | None = None) -> dict:
    objet = {"quoi": quoi, "depuis": _iso(depuis)}
    if type_ is not None:
        objet["type"] = type_
    if source is not None:
        objet["source"] = source
    return objet


def _en_attente(projet: str, n: int, depuis: datetime, quoi: str, type_: str | None = None,
                source: str | None = None) -> dict:
    """Session de ce PC, vivante, en attente de l'utilisateur depuis `depuis`."""
    return _session(
        projet, CE_PC, n, depuis - timedelta(hours=2), vivante=True, tour=depuis,
        prompt=depuis - timedelta(minutes=2), attente=_attente(quoi, depuis, type_, source),
    )


def plan(variante: str, maintenant: datetime) -> dict:
    """Contenu du jeu (sans écriture) : projets, chantiers, messages, alertes, corrigé."""
    if variante not in VARIANTES:
        raise ErreurJeuDemo(f"variante inconnue : {variante!r} (accueil ou echecs)")
    maintenant = maintenant.astimezone(UTC)
    aujourd_hui = maintenant.astimezone().date()
    veille = aujourd_hui - timedelta(days=1)
    if maintenant - _local(veille, 22, 47) < SEUIL_ATTENTE:
        veille -= timedelta(days=1)  # construit la nuit : l'attente part de l'avant-veille
    debut_attente = _local(veille, 22, 47)
    nouvelles_b = _local(veille, 23, 10)

    def il_y_a(**duree) -> datetime:
        return maintenant - timedelta(**duree)

    # nom -> (chantier, clone ici, faits de dépôt, sessions, pause)
    projets: dict[str, dict] = {}

    def projet(nom, chantier, depot=None, sessions=(), pause=None, clone=True):
        projets[nom] = {"chantier": chantier, "clone": clone, "depot": depot or _depot(),
                        "sessions": list(sessions), "pause": pause}

    n = iter(range(1, 1000))
    # Attend (trois) : un `choix` vieillissant, un `test`, un « à qualifier » sans *quoi*
    projet("projet-a", "chantier-un", _depot(commits={"feat": 3, "docs": 1}, prs_ouvertes=1),
           [_en_attente("projet-a", next(n), debut_attente, "Choisir le schéma de migration",
                        "choix")])
    projet("projet-b", "chantier-un", _depot(ci="rouge"),
           [_en_attente("projet-b", next(n), il_y_a(hours=3),
                        "Lancer la suite sous Windows et dire ce qui échoue", "test")])
    projet("projet-c", "chantier-un", _depot(tag=None),
           [_en_attente("projet-c", next(n), il_y_a(minutes=40), "", source="permission")])
    # Tourne (un)
    projet("projet-d", "chantier-un", _depot(stories_ouvertes=2),
           [_session("projet-d", CE_PC, next(n), il_y_a(hours=1), vivante=True,
                     tour=il_y_a(minutes=4), prompt=il_y_a(minutes=5), branche="feature/ecran")])
    # À relancer (trois) : arrêtée (plusieurs sessions), sans nouvelles de pc-b, pause à revoir
    projet("projet-e", "chantier-un", _depot(stories_ouvertes=1), [
        # plus anciennes que le dernier tour de `projet-f` (au plus ~50 h) : ordre stable
        _session("projet-e", CE_PC, next(n), il_y_a(hours=64), tour=il_y_a(hours=60)),
        _session("projet-e", CE_PC, next(n), il_y_a(hours=120), tour=il_y_a(hours=115)),
        _session("projet-e", AUTRE_PC, next(n), il_y_a(hours=100), tour=il_y_a(hours=98),
                 branche="feature/export"),
    ])
    projet("projet-f", "chantier-deux", _depot(ci="en_cours"), [
        _session("projet-f", AUTRE_PC, next(n), nouvelles_b - timedelta(hours=3),
                 tour=nouvelles_b - timedelta(minutes=20), reprise=NOTE_BRIEF,
                 branche="feature/export"),
    ])
    projet("projet-g", "chantier-deux",
           pause={"revue": (aujourd_hui - timedelta(days=2)).isoformat()})
    # Rien à faire (cinq) : quatre stables (dont un non cloné ici), une pause
    projet("projet-h", "chantier-deux", sessions=[
        _session("projet-h", CE_PC, next(n), il_y_a(hours=100), tour=il_y_a(hours=99),
                 fin=il_y_a(hours=98)),
    ])
    projet("projet-i", "chantier-deux")
    projet("projet-j", "chantier-trois")
    projet("projet-k", "chantier-trois", clone=False)
    projet("projet-l", "chantier-trois",
           pause={"revue": (aujourd_hui + timedelta(days=20)).isoformat()})
    chantiers = {"chantier-un": [], "chantier-deux": [], "chantier-trois": []}

    corrige = {
        "Attend": [
            ("projet-a", f"{_attente_quoi(projets, 'projet-a')} (choix), attente vieillissante"
                         f" commencée le {debut_attente.astimezone():%d/%m à %H:%M}"),
            ("projet-b", f"{_attente_quoi(projets, 'projet-b')} (test), commencée il y a 3 h"),
            ("projet-c", "à qualifier, sans texte"),
        ],
        "À relancer": [
            ("projet-e", "session arrêtée sans fin propre (ce PC), plusieurs sessions reprenables"),
            ("projet-f", f"sans nouvelles de {AUTRE_PC} depuis le"
                         f" {nouvelles_b.astimezone():%d/%m à %H:%M} ; reprise par brief"),
            ("projet-g", "pause à revoir, aucune session"),
        ],
        "Tourne": [("projet-d", f"session vivante sur {CE_PC}")],
        "Rien à faire": [
            ("projet-h", "stable"), ("projet-i", "stable"), ("projet-j", "stable"),
            ("projet-k", f"stable, pas cloné sur {CE_PC}"), ("projet-l", "en pause"),
        ],
    }

    messages = _messages(maintenant, aujourd_hui)
    alertes: list[dict] = []
    pieges: list[str] = []
    if variante == "echecs":
        n = iter(range(100, 1000))
        for nom, quoi, type_ in (
            ("projet-m", QUOI_PIEGES[0], "choix"), ("projet-n", QUOI_PIEGES[1], "test"),
            ("projet-o", QUOI_PIEGES[2], "donnees"), ("projet-p", QUOI_LONG, "choix"),
        ):
            sessions = [_en_attente(nom, next(n), il_y_a(minutes=20), quoi, type_)]
            if nom == "projet-p":
                sessions.append(_session(nom, AUTRE_PC, next(n), il_y_a(hours=60),
                                         tour=il_y_a(hours=59), reprise=NOTE_LONGUE))
            projet(nom, "chantier-un", sessions=sessions)
            corrige["Attend"].append((nom, f"{quoi} (affiché tel quel)"))
        projet("projet-q", None)  # cloné, hors de tout chantier : « à classer »
        corrige["Rien à faire"].append(("projet-q", "à classer (dépôt découvert)"))
        chantiers["chantier-vide"] = []
        alertes = [
            {"source": "sync", "code": catalogue.SYNC_CONFLIT,
             "params": {"instant": _iso(il_y_a(hours=1)), "motif": catalogue.MOTIF_REBASE}},
            {"source": "operation", "code": "operation-valeur-differente",
             "params": {"champ": "pause", "projet": "projet-l"}},
        ]
        pieges = [
            "Trois *quoi* piégés (projet-m, -n, -o) : texte affiché tel quel, titre de l'onglet"
            " inchangé, aucun lien.",
            "projet-p : *quoi* de 200 caractères sans espace ; note de reprise de 300 caractères"
            " sans espace sur la session de pc-b.",
            "Bandeaux : « synchro abandonnée (conflit de rebase) » et « opération rejetée (champ"
            " pause) » (projet-l).",
            "projet-q : dépôt « à classer » ; chantier-vide : chantier sans projet.",
        ]
    for nom, donnees in projets.items():
        if donnees["chantier"]:
            chantiers[donnees["chantier"]].append(nom)
    return {
        "variante": variante, "maintenant": maintenant, "projets": projets,
        "chantiers": chantiers, "messages": messages, "alertes": alertes,
        "corrige": corrige, "pieges": pieges,
        "genere_a": {CE_PC: il_y_a(minutes=2), AUTRE_PC: nouvelles_b},
    }


def _attente_quoi(projets: dict, nom: str) -> str:
    return projets[nom]["sessions"][0]["attente"]["quoi"]


def _messages(maintenant: datetime, aujourd_hui: date) -> dict:
    """Trois messages : en attente de synchro, déposé, lu par pc-b à 08:12 (heure du PC)."""
    lu = _local(aujourd_hui, 8, 12)
    if lu > maintenant:
        lu = _local(aujourd_hui - timedelta(days=1), 8, 12)
    return {
        "en_attente": {"id": _id_message(maintenant - timedelta(minutes=5), 1),
                       "projet": "projet-a", "texte": "Je préfère la première option."},
        "depose": {"id": _id_message(maintenant - timedelta(hours=1), 2), "projet": "projet-b",
                   "texte": "Relance la suite après le correctif.", "pc": AUTRE_PC},
        "lu": {"id": _id_message(lu - timedelta(hours=3), 3), "projet": "projet-c",
               "texte": "Prends la branche principale.", "heure": lu},
    }


# --- Écriture -------------------------------------------------------------------------------


def _ecrire_json(chemin: Path, objet: dict, schema: str | None = None) -> None:
    if schema is not None:
        schemas.valider(schema, objet)
    chemins.ecrire_atomique(chemin, json.dumps(objet, ensure_ascii=False, indent=2) + "\n")


def _yaml_projets(chantiers: dict, pauses: dict) -> tuple[str, dict]:
    """(texte de `projets.yaml` en YAML de bloc, objet à valider) ; sans PyYAML."""
    objet = {
        "schema": 1,
        "chantiers": {nom: {"projets": sorted(liste)} for nom, liste in chantiers.items()},
        "pauses": {nom: {"revue": revue} for nom, revue in pauses.items()},
    }
    lignes = ["schema: 1", "chantiers:"]
    for nom, liste in objet["chantiers"].items():
        lignes.append(f"  {json.dumps(nom, ensure_ascii=False)}:")
        lignes.append("    projets: [" + ", ".join(json.dumps(p) for p in liste["projets"]) + "]")
    lignes.append("pauses:")
    for nom, pause in objet["pauses"].items():
        lignes += [f"  {json.dumps(nom)}:", f"    revue: {json.dumps(pause['revue'])}"]
    return "\n".join(lignes) + "\n", objet


def _ecrire_depot_git(nom: str) -> None:
    git = chemins.racine_github() / nom / ".git"
    chemins.ecrire_atomique(
        git / "config",
        f'[remote "origin"]\n\turl = https://github.com/{PROPRIETAIRE}/{nom}.git\n',
    )
    chemins.ecrire_atomique(git / "HEAD", "ref: refs/heads/main\n")


def _ecrire_corrige(plan_: dict, chemin: Path) -> None:
    construit = plan_["maintenant"].astimezone()
    lignes = [
        f"# Corrigé du jeu de démo « {plan_['variante']} »",
        "",
        f"Construit le {construit:%d/%m/%Y à %H:%M} (heure du PC). Chronomètre : dire à voix haute"
        " qui attend et son *quoi*, qui relancer, qui est stable.",
        "",
    ]
    for colonne, entrees in plan_["corrige"].items():
        lignes += [f"## {colonne} ({len(entrees)})", ""]
        lignes += [f"- {nom} : {texte}" for nom, texte in entrees]
        lignes.append("")
    if plan_["pieges"]:
        lignes += ["## Pièges", ""] + [f"* {p}" for p in plan_["pieges"]] + [""]
    chemin.write_text("\n".join(lignes), encoding="utf-8", newline="\n")


def _ecrire(plan_: dict) -> None:
    """Écrit le jeu sous la racine locale courante (`PILOTAGE_RACINE_LOCALE`, posée avant)."""
    projets, genere = plan_["projets"], plan_["genere_a"]
    clones = sorted(nom for nom, p in projets.items() if p["clone"])
    for nom in clones:
        _ecrire_depot_git(nom)
    _ecrire_json(
        chemins.table_dossiers(),
        {"schema": 1, "dossiers": {ids.cle_dossier(nom): nom for nom in clones}},
        "table_dossiers",
    )
    pauses = {nom: p["pause"]["revue"] for nom, p in projets.items() if p["pause"]}
    texte, objet = _yaml_projets(plan_["chantiers"], pauses)
    schemas.valider("projets", objet)
    chemins.ecrire_atomique(chemins.donnees() / "projets.yaml", texte)
    for nom, p in projets.items():
        for session in p["sessions"]:
            racine = chemins.attente() if session["pc"] == CE_PC else chemins.donnees()
            _ecrire_json(racine / "etat" / nom / session["pc"] / f"{session['session']}.json",
                         session, "session")
    for pc in (CE_PC, AUTRE_PC):
        entrees = {}
        for nom, p in projets.items():
            vues = p["clone"] if pc == CE_PC else nom in ("projet-e", "projet-f", "projet-k")
            if vues:
                entrees[nom] = {
                    "faits_depot": p["depot"],
                    "sessions_vivantes": [s["session"] for s in p["sessions"]
                                          if s["pc"] == pc and s["pid_cree"] == VIVANTE],
                }
        dossier = chemins.instantanes() if pc == CE_PC else chemins.donnees() / "instantanes"
        _ecrire_json(dossier / f"{pc}.json",
                     {"schema": 1, "genere_a": _iso(genere[pc]), "projets": entrees}, "instantane")
    _ecrire_messages(plan_["messages"])
    if plan_["alertes"]:
        _ecrire_json(chemins.alertes_json(), {"schema": 1, "alertes": plan_["alertes"]}, "alertes")


def _ecrire_messages(messages: dict) -> None:
    attente = messages["en_attente"]
    _ecrire_json(chemins.operations() / f"{attente['id']}.json", {
        "schema": 1, "id": attente["id"], "verbe": "deposer_message", "projet": attente["projet"],
        "texte": attente["texte"],
    }, "operation")
    depose = messages["depose"]
    _ecrire_json(chemins.boite_donnees() / depose["projet"] / f"{depose['id']}.json", {
        "schema": 1, "id": depose["id"], "projet": depose["projet"], "texte": depose["texte"],
        "pc": depose["pc"],
    }, "message")
    lu = messages["lu"]
    dossier = chemins.boite_donnees() / lu["projet"]
    _ecrire_json(dossier / f"{lu['id']}.json", {
        "schema": 1, "id": lu["id"], "projet": lu["projet"], "texte": lu["texte"],
    }, "message")
    _ecrire_json(dossier / f"{lu['id']}.lu.{AUTRE_PC}", {
        "schema": 1, "id": lu["id"], "projet": lu["projet"], "pc": AUTRE_PC,
        "session": _uuid(900), "heure": _iso(lu["heure"]),
    }, "acquittement")


# --- Dossier et commande --------------------------------------------------------------------


def _interdits() -> list[Path]:
    """Racine locale par défaut, racine de `config.json` et `~/.claude` : jamais écrasés."""
    interdits = [chemins._racine_locale_par_defaut(), Path.home() / ".claude"]
    with contextlib.suppress(chemins.ErreurConfiguration):
        interdits.append(chemins.racine_locale())
    return [chemins.resolu_normalise(p) for p in interdits]


def verifier_dossier(dossier: Path | str) -> Path:
    """Dossier résolu s'il est absent ou vide, hors des racines réelles ; sinon `ErreurJeuDemo`."""
    cible = chemins.resolu_normalise(dossier)
    for interdit in _interdits():
        if os.path.normcase(cible) == os.path.normcase(interdit) or any(
            os.path.normcase(parent) == os.path.normcase(interdit) for parent in cible.parents
        ):
            raise ErreurJeuDemo("dossier refusé : sous la racine réelle de l'appli ou ~/.claude")
    if cible.exists() and (not cible.is_dir() or any(cible.iterdir())):
        raise ErreurJeuDemo("dossier refusé : il existe et n'est pas vide")
    return cible


@contextlib.contextmanager
def _racine(dossier: Path):
    """`PILOTAGE_RACINE_LOCALE` posée sur `dossier` le temps de l'écriture (`chemins` en dépend)."""
    ancienne = os.environ.get(chemins.VARIABLE_RACINE)
    os.environ[chemins.VARIABLE_RACINE] = str(dossier)
    try:
        yield
    finally:
        if ancienne is None:
            os.environ.pop(chemins.VARIABLE_RACINE, None)
        else:
            os.environ[chemins.VARIABLE_RACINE] = ancienne


def construire(dossier: Path | str, variante: str = "accueil",
               maintenant: datetime | None = None) -> Path:
    """Écrit le jeu et `corrige.md` sous `dossier` ; rend le dossier résolu.

    Tout fichier soumis à un validateur C2 passe `schemas.valider` avant écriture ; une forme
    invalide lève `ErreurValidation` (un défaut du jeu, jamais de l'utilisateur).
    """
    plan_ = plan(variante, maintenant or datetime.now(UTC))
    cible = verifier_dossier(dossier)
    cible.mkdir(parents=True, exist_ok=True)
    with _racine(cible):
        _ecrire(plan_)
    _ecrire_corrige(plan_, cible / "corrige.md")
    return cible


def commande(dossier: Path) -> str:
    """Commande PowerShell de lancement (valeurs fictives ; `COMPUTERNAME` donne `pc-a`)."""
    def q(valeur) -> str:
        return "'" + str(valeur).replace("'", "''") + "'"

    variables = (
        (chemins.VARIABLE_RACINE, dossier), (chemins.VARIABLE_DEMO, "1"),
        ("COMPUTERNAME", CE_PC), (chemins.VARIABLE_PROPRIETAIRE, PROPRIETAIRE),
        (chemins.VARIABLE_DEPOT_DONNEES, DEPOT_DONNEES), (chemins.VARIABLE_UTILISATEUR, "Demo"),
    )
    affectations = "; ".join(f"$env:{nom} = {q(valeur)}" for nom, valeur in variables)
    return (
        f"Set-Location -LiteralPath {q(DEPOT)}; {affectations}; "
        f"uv run --group outils python lancer.py appli --port {PORT}"
    )


def main(argv: list[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(prog="jeu_demo.py", description=__doc__.split("\n\n")[0])
    analyseur.add_argument("dossier", help="dossier de démo à créer (absent ou vide)")
    analyseur.add_argument("--variante", choices=VARIANTES, default="accueil")
    options = analyseur.parse_args(argv)
    try:
        cible = construire(options.dossier, options.variante)
    except (ErreurJeuDemo, ErreurValidation, OSError) as exc:
        print(f"jeu_demo.py : {exc}", file=sys.stderr)
        return 2
    print(f"Jeu de démo « {options.variante} » écrit sous {cible} (corrigé : corrige.md).")
    print("Commande de lancement (PowerShell) :")
    print(commande(cible))
    return 0


if __name__ == "__main__":
    sys.exit(main())
