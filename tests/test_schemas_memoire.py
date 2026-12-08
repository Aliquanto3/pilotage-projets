"""Schémas fermés de la mémoire (P1.1) : `memoire_state`, `memoire_history`, `memoire_record`,
`memoire_flag`, preuve `{type, ref}` commune, refus des secrets dans tout texte libre."""

import copy

import pytest

from pilotage.noyau import schemas
from pilotage.noyau.schemas import ErreurValidation, memoire_record

# Jetons construits par concaténation : rien qui ressemble à un vrai secret dans l'arbre suivi.
JETON_GH = "ghp_" + "a" * 36
JETON_SK = "sk-" + "b" * 24
PREUVE = {"type": "commit", "ref": "8b07836"}

STATE = {
    "schema": 1,
    "projet": "proprio7--pilotage-projets",
    "maj": "2026-12-08T10:00:00Z",
    "pc": "pc-bureau",
    "agent": "claude-code",
    "tache": "Story P1.1 : schémas de la mémoire",
    "prochaine_action": "Lancer les tests ciblés",
    "branche": "feat/task-list",
    "blocages": ["attente de relecture"],
    "fichiers_touches": ["pilotage/noyau/ids.py", "tests/test_ids.py"],
    "sources_explorees": ["spec p1"],
    "refs": [{"type": "fichier", "ref": "pilotage/noyau/texte.py#L10-L20"}],
}
HISTORY = {
    "schema": 1,
    "id": "20261208T100000Z-0123abcd",
    "projet": "org-2--autre.projet",
    "date": "2026-12-08T10:00:00Z",
    "pc": "pc-bureau",
    "agent": "codex",
    "type": "decision",
    "titre": "Approche risk-based retenue",
    "resume": "The bearer of news : on garde le filtre étroit.",
    "evidence": [PREUVE],
    "raison": "Moins de faux positifs",
    "annule": "20261207T090000Z-ffffffff",
}
RECORD = {
    "schema": 1,
    "id": "_global/convention-commits",
    "scope": "_global",
    "titre": "Messages de commit en français",
    "status": "active",
    "verified_at": "2026-12-01",
    "ttl_days": 90,
    "trust": "curated",
    "evidence": [{"type": "url", "ref": "https://github.com/org/depot/pull/12"}],
    "tags": ["git", "convention-1"],
}
FLAG = {
    "schema": 1,
    "id": "20261208T100000Z-0123abcd",
    "projet": "_global",
    "date": "2026-12-08T10:00:00Z",
    "pc": "pc-bureau",
    "agent": "humain",
    "kind": "perime",
    "detail": "La fiche cite une commande retirée",
    "evidence": [{"type": "note", "ref": "constaté à la main"}],
    "statut": "ouvert",
    "cible": "proprio7--pilotage-projets/convention-commits",
    "resolution": "à traiter",
}
VALIDES = {
    "memoire_state": STATE,
    "memoire_history": HISTORY,
    "memoire_record": RECORD,
    "memoire_flag": FLAG,
}
# Champs texte libre de chaque schéma (chemin d'accès dans l'objet).
TEXTES = [
    ("memoire_state", ("tache",)), ("memoire_state", ("prochaine_action",)),
    ("memoire_state", ("branche",)), ("memoire_state", ("blocages", 0)),
    ("memoire_state", ("sources_explorees", 0)), ("memoire_state", ("fichiers_touches", 0)),
    ("memoire_state", ("refs", 0, "ref")),
    ("memoire_history", ("titre",)), ("memoire_history", ("resume",)),
    ("memoire_history", ("raison",)), ("memoire_history", ("evidence", 0, "ref")),
    ("memoire_record", ("titre",)), ("memoire_record", ("evidence", 0, "ref")),
    ("memoire_flag", ("detail",)), ("memoire_flag", ("resolution",)),
    ("memoire_flag", ("evidence", 0, "ref")),
]


def _avec(nom: str, chemin: tuple, valeur: object) -> dict:
    objet = copy.deepcopy(VALIDES[nom])
    cible = objet
    for cle in chemin[:-1]:
        cible = cible[cle]
    cible[chemin[-1]] = valeur
    return objet


def _sans(nom: str, champ: str) -> dict:
    objet = copy.deepcopy(VALIDES[nom])
    del objet[champ]
    return objet


def _refuse(nom: str, objet: object, fragment: str = "") -> None:
    with pytest.raises(ErreurValidation) as erreur:
        schemas.valider(nom, objet)
    assert str(erreur.value).startswith(f"{nom} : ")
    assert fragment in str(erreur.value)


def test_registre_contient_les_quatre_schemas():
    assert {"memoire_state", "memoire_history", "memoire_record", "memoire_flag"} <= set(
        schemas.REGISTRE
    )


@pytest.mark.parametrize("nom", sorted(VALIDES))
def test_objet_valide_accepte(nom):
    schemas.valider(nom, copy.deepcopy(VALIDES[nom]))


@pytest.mark.parametrize(("nom", "facultatif"), [
    ("memoire_state", "branche"), ("memoire_state", "blocages"),
    ("memoire_state", "fichiers_touches"), ("memoire_state", "sources_explorees"),
    ("memoire_state", "refs"), ("memoire_history", "raison"), ("memoire_history", "annule"),
    ("memoire_record", "tags"), ("memoire_flag", "cible"), ("memoire_flag", "resolution"),
])
def test_facultatif_absent_accepte(nom, facultatif):
    schemas.valider(nom, _sans(nom, facultatif))


@pytest.mark.parametrize(("nom", "champ"), [("memoire_state", "branche"),
                                            ("memoire_flag", "cible")])
def test_null_accepte(nom, champ):
    schemas.valider(nom, _avec(nom, (champ,), None))


@pytest.mark.parametrize("nom", sorted(VALIDES))
def test_champ_inconnu_refuse(nom):
    _refuse(nom, _avec(nom, ("inconnu",), "x"), "champ inconnu : inconnu")


@pytest.mark.parametrize(("nom", "champ"), [
    (nom, champ)
    for nom, module in [("memoire_state", "memoire_state"), ("memoire_history", "memoire_history"),
                        ("memoire_record", "memoire_record"), ("memoire_flag", "memoire_flag")]
    for champ in sorted(getattr(schemas, module).OBLIGATOIRES)
])
def test_champ_obligatoire_absent_refuse(nom, champ):
    _refuse(nom, _sans(nom, champ), f"champ manquant : {champ}")


@pytest.mark.parametrize("nom", sorted(VALIDES))
@pytest.mark.parametrize("schema", [0, 2, "1", True, 1.0, None])
def test_schema_autre_que_1_refuse(nom, schema):
    _refuse(nom, _avec(nom, ("schema",), schema), "schema 1 attendu")


@pytest.mark.parametrize("nom", sorted(VALIDES))
def test_pas_un_objet_refuse(nom):
    _refuse(nom, [VALIDES[nom]], "un objet est attendu")


@pytest.mark.parametrize("nom", ["memoire_state", "memoire_history", "memoire_flag"])
@pytest.mark.parametrize("agent", ["claude", "Claude-Code", "", None, "gemini"])
def test_agent_hors_liste_refuse(nom, agent):
    _refuse(nom, _avec(nom, ("agent",), agent), "agent :")


@pytest.mark.parametrize("agent", ["claude-code", "antigravity", "mistral-vibe", "codex",
                                   "opencode", "humain", "autre"])
def test_agents_permis(agent):
    schemas.valider("memoire_state", _avec("memoire_state", ("agent",), agent))


@pytest.mark.parametrize(("nom", "champ"), [("memoire_state", "maj"), ("memoire_history", "date"),
                                            ("memoire_flag", "date")])
@pytest.mark.parametrize("valeur", ["2026-12-08T10:00:00", "2026-12-08 10:00:00Z",
                                    "2026-12-08T10:00:00.123Z", "2026-02-30T10:00:00Z",
                                    "2026-12-08T10:00:00+00:00", "2026-12-08T10:00:00Z\n", 0])
def test_horodatage_mal_forme_refuse(nom, champ, valeur):
    _refuse(nom, _avec(nom, (champ,), valeur), "horodatage AAAA-MM-JJTHH:MM:SSZ attendu")


# --- Clés de projet -----------------------------------------------------------------------------

@pytest.mark.parametrize("cle", ["proprio7--mon-projet", "org-2--a.b_c", "a--b--c", "_global"])
def test_cle_projet_multi_org_acceptee(cle):
    schemas.valider("memoire_flag", _avec("memoire_flag", ("projet",), cle))


@pytest.mark.parametrize("cle", ["Proprio7--mon-projet", "proprio7/mon-projet", "mon-projet",
                                 "-x--p", "a_b--p", "x--con", "x--nul.txt", "x--com1", "x--..",
                                 "c:--p", "x--a\\b", "_GLOBAL", "_global--x"])
def test_cle_projet_refusee(cle):
    _refuse("memoire_state", _avec("memoire_state", ("projet",), cle))


def test_state_projet_global_accepte():
    schemas.valider("memoire_state", _avec("memoire_state", ("projet",), "_global"))


# --- Preuves ------------------------------------------------------------------------------------

@pytest.mark.parametrize(("nom", "maximum"), [("memoire_history", 5), ("memoire_record", 10),
                                              ("memoire_flag", 5)])
def test_evidence_bornes(nom, maximum):
    schemas.valider(nom, _avec(nom, ("evidence",), [PREUVE] * maximum))
    _refuse(nom, _avec(nom, ("evidence",), [PREUVE] * (maximum + 1)),
            f"evidence : liste de 1 à {maximum} éléments attendue")
    _refuse(nom, _avec(nom, ("evidence",), []), "evidence : liste de 1")
    _refuse(nom, _avec(nom, ("evidence",), PREUVE), "evidence : liste de 1")


def test_refs_state_bornes():
    schemas.valider("memoire_state", _avec("memoire_state", ("refs",), []))
    schemas.valider("memoire_state", _avec("memoire_state", ("refs",), [PREUVE] * 5))
    _refuse("memoire_state", _avec("memoire_state", ("refs",), [PREUVE] * 6),
            "refs : liste de 0 à 5 éléments attendue")


@pytest.mark.parametrize("type_", ["commit", "fichier", "pr", "issue", "url", "test", "note"])
def test_types_de_preuve_permis(type_):
    preuve = {"type": type_, "ref": "docs/a.md"}
    schemas.valider("memoire_history", _avec("memoire_history", ("evidence",), [preuve]))


@pytest.mark.parametrize("preuve", [
    {"type": "lien", "ref": "x"}, {"type": "Commit", "ref": "x"}, {"type": None, "ref": "x"},
    {"type": "commit"}, {"ref": "x"}, {"type": "commit", "ref": "x", "en_plus": 1},
    {"type": "commit", "ref": ""}, {"type": "commit", "ref": "   "},
    {"type": "commit", "ref": 12}, {"type": "commit", "ref": "a" * 241}, "8b07836",
])
def test_preuve_invalide_refusee(preuve):
    _refuse("memoire_history", _avec("memoire_history", ("evidence",), [preuve]), "evidence[0]")


def test_ref_borne_240():
    preuve = {"type": "note", "ref": "a" * 240}
    schemas.valider("memoire_flag", _avec("memoire_flag", ("evidence",), [preuve]))


@pytest.mark.parametrize("ref", ["pilotage/noyau/ids.py", "a.py#L3", "a.py#L3-L40",
                                 "{{RACINE_GITHUB}}/x.md", ".github/workflows/ci.yml"])
def test_ref_fichier_acceptee(ref):
    preuve = {"type": "fichier", "ref": ref}
    schemas.valider("memoire_record", _avec("memoire_record", ("evidence",), [preuve]))


@pytest.mark.parametrize("ref", ["/etc/passwd", "C:/x.py", "C:\\x.py", "c:x.py", "../x.py",
                                 "a/../x.py", "a\\b.py", "a//b.py", "./a.py", "a/", "a.py#L0",
                                 "a.py#3", "a.py#L3-", "a.py#L3-L", "a.py#", "\\\\hote\\p",
                                 "a" * 241])
def test_ref_fichier_refusee(ref):
    preuve = {"type": "fichier", "ref": ref}
    _refuse("memoire_record", _avec("memoire_record", ("evidence",), [preuve]), "evidence[0].ref")


@pytest.mark.parametrize("ref", ["C:\\Users\\x\\a.py", "voir D:/depot", "\\\\serveur\\partage"])
def test_ref_avec_chemin_absolu_refusee_tout_type(ref):
    preuve = {"type": "note", "ref": ref}
    _refuse("memoire_flag", _avec("memoire_flag", ("evidence",), [preuve]), "chemin absolu")


# --- Textes libres : secrets, contrôles, bornes -------------------------------------------------

@pytest.mark.parametrize(("nom", "chemin"), TEXTES)
@pytest.mark.parametrize("secret", [JETON_GH, JETON_SK, "API_KEY=abc123"])
def test_secret_refuse_dans_tout_champ_texte(nom, chemin, secret):
    _refuse(nom, _avec(nom, chemin, f"x{'/' if 'fichiers' in chemin else ' '}{secret}"))


@pytest.mark.parametrize(("nom", "chemin"), TEXTES)
@pytest.mark.parametrize("controle", ["\x00", "\n", "\x1b", "\x7f", "\x85"])
def test_controle_refuse_dans_tout_champ_texte(nom, chemin, controle):
    _refuse(nom, _avec(nom, chemin, f"a{controle}b"))


def test_message_ne_recopie_pas_le_secret():
    with pytest.raises(ErreurValidation) as erreur:
        schemas.valider("memoire_history", _avec("memoire_history", ("titre",), JETON_GH))
    assert str(erreur.value) == "memoire_history : titre : secret probable, refusé"


@pytest.mark.parametrize(("nom", "champ", "borne"), [
    ("memoire_state", "tache", 300), ("memoire_state", "prochaine_action", 400),
    ("memoire_state", "branche", 255), ("memoire_history", "titre", 160),
    ("memoire_history", "resume", 600), ("memoire_history", "raison", 400),
    ("memoire_record", "titre", 160), ("memoire_flag", "detail", 600),
    ("memoire_flag", "resolution", 240),
])
def test_bornes_des_textes(nom, champ, borne):
    schemas.valider(nom, _avec(nom, (champ,), "é" * borne))
    _refuse(nom, _avec(nom, (champ,), "é" * (borne + 1)),
            f"{champ} : {borne + 1} caractères, {borne} au plus")


@pytest.mark.parametrize(("nom", "champ"), [("memoire_state", "tache"),
                                            ("memoire_history", "titre"),
                                            ("memoire_flag", "detail")])
@pytest.mark.parametrize("vide", ["", "   ", None, 3])
def test_texte_vide_ou_non_chaine_refuse(nom, champ, vide):
    _refuse(nom, _avec(nom, (champ,), vide), f"{champ} : chaîne non vide attendue")


@pytest.mark.parametrize(("champ", "maximum", "borne"), [("blocages", 5, 200),
                                                         ("sources_explorees", 10, 200)])
def test_listes_de_texte_du_state(champ, maximum, borne):
    schemas.valider("memoire_state", _avec("memoire_state", (champ,), ["x" * borne] * maximum))
    _refuse("memoire_state", _avec("memoire_state", (champ,), ["x"] * (maximum + 1)),
            f"{champ} : liste de 0 à {maximum} éléments attendue")
    _refuse("memoire_state", _avec("memoire_state", (champ,), ["x" * (borne + 1)]),
            f"{champ}[0] : {borne + 1} caractères")
    _refuse("memoire_state", _avec("memoire_state", (champ,), "x"), "liste de 0")


def test_fichiers_touches_bornes_et_chemins():
    schemas.valider("memoire_state", _avec("memoire_state", ("fichiers_touches",), ["a"] * 20))
    _refuse("memoire_state", _avec("memoire_state", ("fichiers_touches",), ["a"] * 21),
            "fichiers_touches : liste de 0 à 20")
    for chemin in ["/abs", "C:/x", "D:x", "../x", "a\\b", "a" * 241, "a/./b"]:
        _refuse("memoire_state", _avec("memoire_state", ("fichiers_touches",), [chemin]),
                "fichiers_touches[0]")


# --- History, flag : énumérations et identifiants -----------------------------------------------

@pytest.mark.parametrize("type_", ["decision", "jalon", "piege", "abandon"])
def test_types_history(type_):
    schemas.valider("memoire_history", _avec("memoire_history", ("type",), type_))


@pytest.mark.parametrize(("nom", "champ", "valeur"), [
    ("memoire_history", "type", "décision"), ("memoire_history", "id", "20261208-0123abcd"),
    ("memoire_history", "id", "20261308T100000Z-0123abcd"),
    ("memoire_history", "annule", "20261208T100000Z-0123ABCD"),
    ("memoire_flag", "kind", "bug"), ("memoire_flag", "statut", "ferme"),
    ("memoire_flag", "id", None), ("memoire_flag", "cible", "_global"),
    ("memoire_flag", "cible", "_global/a/b"), ("memoire_flag", "cible", "x--p/A"),
    ("memoire_flag", "cible", "_global/con"), ("memoire_state", "pc", "PC Bureau"),
])
def test_valeur_hors_forme_refusee(nom, champ, valeur):
    _refuse(nom, _avec(nom, (champ,), valeur))


@pytest.mark.parametrize("kind", ["manque", "perime", "contradiction", "convention", "piege"])
@pytest.mark.parametrize("statut", ["ouvert", "traite", "rejete"])
def test_kinds_et_statuts_flag(kind, statut):
    objet = _avec("memoire_flag", ("kind",), kind)
    objet["statut"] = statut
    schemas.valider("memoire_flag", objet)


# --- Record : frontmatter et corps --------------------------------------------------------------

def test_record_de_projet_accepte():
    objet = _avec("memoire_record", ("id",), "proprio7--pilotage-projets/pieges-windows")
    objet["scope"] = "proprio7--pilotage-projets"
    schemas.valider("memoire_record", objet)


@pytest.mark.parametrize(("champ", "valeur", "fragment"), [
    ("scope", "proprio7--pilotage-projets", "scope : différent du préfixe de id"),
    ("id", "convention-commits", "id : <scope>/<slug> attendu"),
    ("id", "_global/Convention", "slug invalide"), ("id", "_global/a--b", "slug invalide"),
    ("id", "_global/nul", "slug invalide"), ("id", "_global/" + "a" * 81, "slug invalide"),
    ("status", "archived", "status :"), ("trust", "agent", "trust :"),
    ("verified_at", "2026-13-01", "verified_at : date AAAA-MM-JJ attendue"),
    ("verified_at", "2026-12-01T00:00:00Z", "verified_at"),
    ("verified_at", 20261201, "verified_at"),
    ("ttl_days", 0, "ttl_days : entier de 1 à 3650 attendu"), ("ttl_days", 3651, "ttl_days"),
    ("ttl_days", True, "ttl_days"), ("ttl_days", 90.0, "ttl_days"), ("ttl_days", "90", "ttl_days"),
    ("tags", ["a"] * 9, "tags : liste de 0 à 8"), ("tags", ["A"], "tags : [a-z0-9-]{1,32}"),
    ("tags", ["a" * 33], "tags"), ("tags", [""], "tags"), ("tags", "git", "tags"),
])
def test_record_frontmatter_refuse(champ, valeur, fragment):
    _refuse("memoire_record", _avec("memoire_record", (champ,), valeur), fragment)


@pytest.mark.parametrize("ttl", [1, 3650])
def test_record_ttl_bornes_acceptees(ttl):
    schemas.valider("memoire_record", _avec("memoire_record", ("ttl_days",), ttl))


@pytest.mark.parametrize("corps", ["", "# Titre\n\nTexte avec [lien](docs/a.md).\n\tcode\r\n",
                                   "é" * 4096, "liste [a] [b] [[ ouvert\n"])
def test_corps_accepte(corps):
    memoire_record.valider_corps(corps)
    memoire_record.valider_fiche(copy.deepcopy(RECORD), corps)


@pytest.mark.parametrize(("corps", "fragment"), [
    ("Voir [[autre-fiche]].", "[[wikilink]] refusé"),
    ("Voir [[autre-fiche|alias]]", "[[wikilink]] refusé"),
    ("tableau [[0, 1]]", "[[wikilink]] refusé"),  # strict : toute forme [[…]] est refusée
    ("é" * 4097, "corps : 8194 octets, 8192 au plus"),
    ("a" * 8193, "corps : 8193 octets"),
    (f"jeton : {JETON_GH}\n", "corps : secret probable"),
    ("a\x00b", "corps : caractère de contrôle"),
    ("a\ud800b", "corps : substitut UTF-16 isolé"),
    (None, "corps : chaîne attendue"),
])
def test_corps_refuse(corps, fragment):
    with pytest.raises(ErreurValidation) as erreur:
        memoire_record.valider_corps(corps)
    assert fragment in str(erreur.value)


def test_fiche_refuse_un_frontmatter_invalide_avant_le_corps():
    with pytest.raises(ErreurValidation, match="champ manquant : trust"):
        memoire_record.valider_fiche(_sans("memoire_record", "trust"), "corps sain")


@pytest.mark.parametrize(("module", "attendu"), [
    ("memoire_state", {"schema", "maj", "pc"}),
    ("memoire_history", {"schema", "id", "date", "pc"}),
    ("memoire_record", {"schema", "id"}),
    ("memoire_flag", {"schema", "id", "date", "pc"}),
])
def test_champs_serveur(module, attendu):
    assert getattr(schemas, module).CHAMPS_SERVEUR == attendu
