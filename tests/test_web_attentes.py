"""Bouton « C'est fait » des attentes durables du tiroir (story 10.2) sous node, faux DOM
`tests/faux_dom.mjs` : deux clics à la même place, corps exact du dépôt, « Clôture en attente de
synchro », disparition à la relecture, erreurs, texte inerte.

`ctx.appeler` est un double (frontière : le serveur local). Sauté sans `node` (échec si
`PILOTAGE_EXIGER_NODE=1`).
"""

import json

from tests.test_web_boite import PAGE, etat_page, operations
from tests.test_web_tiroir import HOSTILES, carte, executer, sans_node, url

DEPUIS = "2026-11-04T05:38+01:00"
ACCEPTE = {"statut": 202, "corps": {"ok": True, "donnees": {
    "id": "x", "verbe": "clore_attente", "projet": "demo", "sync": "lance"}}}


def attente(story="4.2", depuis=DEPUIS, quoi="recette de la story 4.2"):
    return {"story": story, "type": "test", "depuis": depuis,
            "origine": "journal" if depuis else "sprint", "quoi": quoi}


def etat_demo(*attentes):
    detail = {"sessions": [], "depot": None, "depot_de": None, "criteres": None,
              "pause": None, "attentes_durables": list(attentes)}
    return etat_page(cartes=[carte("demo")], details={"demo": detail})


def cloture_en_file(story="4.2", depuis=DEPUIS):
    return {"id": "20261106T101500Z-0a1b2c3d", "verbe": "clore_attente", "projet": "demo",
            "story": story, "depuis": depuis}


def lancer_a(corps, reponses=None, etat=None):
    entete = PAGE % tuple(json.dumps(url(m)) for m in ("tiroir.js", "sections-projet.js", "dom.js"))
    base = {"GET /api/operations": operations(), "POST /api/attentes/clore": ACCEPTE}
    debut = (f"REPONSES = {json.dumps({**base, **(reponses or {})})};\n"
             f"T.majTiroir({json.dumps(etat or etat_demo(attente()))});\n"
             'T.ouvrirTiroir("demo", origine); await tour(10);\n')
    return executer(debut + corps, entete)


VUE = """
const lignes = () => parClasse(section("attentes-durables"), "attente-durable");
const vue = () => lignes().map((li) => ({
  texte: parClasse(li, "attente-texte")[0].x,
  boutons: parBalise(li, "button").map((b) => [b.x, !b.disabled]),
  meta: parClasse(li, "cloture-en-attente").map((m) => m.x),
  erreurs: parClasse(li, "bandeau-local").map((d) => d.x),
}));
const posts = () => appels.filter((a) => a[0] === "POST").map((a) => [a[1], a[2]]);
"""


@sans_node
def test_deux_clics_a_la_meme_place_puis_depot_du_corps_exact():
    sortie = lancer_a(VUE + """
const avant = vue();
const bouton = () => parBalise(lignes()[0], "button")[0];
const premier = bouton();
premier.click(); await tour(10);
const confirmation = vue();
const memeBouton = bouton() === premier;
const apresPremier = posts();
bouton().click(); await tour(10);
sortir({ avant, confirmation, memeBouton, apresPremier, posts: posts(), apres: vue() });
""")
    assert sortie["avant"] == [{
        "texte": "recette de la story 4.2", "boutons": [["C'est fait", True]], "meta": [],
        "erreurs": [],
    }]
    assert sortie["confirmation"][0]["boutons"] == [["Confirmer", True]]
    assert sortie["memeBouton"] is True and sortie["apresPremier"] == []
    assert sortie["posts"] == [["/api/attentes/clore", {"json": {
        "projet": "demo", "story": "4.2", "depuis": DEPUIS}}]]
    assert sortie["apres"][0]["meta"] == ["Clôture en attente de synchro"]
    assert sortie["apres"][0]["boutons"] == []


@sans_node
def test_attente_sprint_envoie_depuis_null():
    sortie = lancer_a(VUE + """
const b = parBalise(lignes()[0], "button")[0];
b.click(); await tour(10); b.click(); await tour(10);
sortir({ posts: posts() });
""", etat=etat_demo(attente("9.12", None, "story 9.12")))
    assert sortie["posts"] == [["/api/attentes/clore", {"json": {
        "projet": "demo", "story": "9.12", "depuis": None}}]]


@sans_node
def test_double_clic_sur_confirmer_n_envoie_qu_une_requete():
    sortie = lancer_a(VUE + """
REPONSES["POST /api/attentes/clore"] = "attendre";
const b = parBalise(lignes()[0], "button")[0];
b.click(); b.click(); b.click(); await tour(10);
const pendant = vue();
differes[0]({ statut: 202, corps: { ok: true } }); await tour(10);
sortir({ posts: posts().length, pendant, apres: vue() });
""")
    assert sortie["posts"] == 1
    assert sortie["pendant"][0]["boutons"] == [["Confirmer", False]]
    assert sortie["apres"][0]["meta"] == ["Clôture en attente de synchro"]


@sans_node
def test_refus_du_serveur_remet_le_bouton_et_montre_le_texte_du_serveur():
    sortie = lancer_a(VUE + """
REPONSES["POST /api/attentes/clore"] = { statut: 400,
  corps: { ok: false, erreur: "Attente inconnue ou déjà close" } };
const b = parBalise(lignes()[0], "button")[0];
b.click(); b.click(); await tour(10);
sortir({ apres: vue() });
""")
    assert sortie["apres"][0]["boutons"] == [["C'est fait", True]]
    assert sortie["apres"][0]["erreurs"] == ["Attente inconnue ou déjà close"]


@sans_node
def test_cloture_deja_dans_la_file_affichee_en_attente_de_synchro():
    sortie = lancer_a(VUE + "sortir(vue());\n", etat=etat_demo(attente(), attente("4.3", None)),
                      reponses={"GET /api/operations": operations(ops=[cloture_en_file()])})
    assert [(v["meta"], len(v["boutons"])) for v in sortie] == [
        (["Clôture en attente de synchro"], 0), ([], 1)]


@sans_node
def test_la_relecture_retire_l_attente_close_et_garde_les_autres():
    sortie = lancer_a(VUE + f"""
const garde = lignes()[1];
T.majTiroir({json.dumps(etat_demo(attente("4.3", None, "autre")))});
await tour(10);
sortir({{ apres: vue(), memeLigne: lignes()[0] === garde }});
""", etat=etat_demo(attente(), attente("4.3", None, "autre")))
    assert [v["texte"] for v in sortie["apres"]] == ["autre"]
    assert sortie["memeLigne"] is True


@sans_node
def test_libelle_hostile_inerte_et_aucun_bouton_sans_attente():
    sortie = lancer_a(VUE + "sortir(vue());\n", etat=etat_demo(attente(quoi=HOSTILES[0])))
    assert sortie[0]["texte"] == HOSTILES[0] and len(sortie[0]["boutons"]) == 1
    vide = lancer_a("sortir({ n: parClasse(dialog(), 'tiroir-section-attentes').length,"
                    " etat: parClasse(dialog(), 'tiroir-section-etat').length });\n",
                    etat=etat_demo())
    assert vide == {"n": 0, "etat": 1}
