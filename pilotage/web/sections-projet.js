// Sections du tiroir de la story 4.7 (EXPERIENCE § Tiroir de détail) : État, Sessions par PC,
// Faits du dépôt, Critères de stabilité, Chantier et dépendances. Enregistrées à l'import ; leur
// place vient d'`ORDRE_SECTIONS` (tiroir.js).
//
// Statuts de session et critères sont rédigés par le noyau (`/api/etat`, `details`, AD-11) : rien
// n'est calculé ici, hormis la mise en forme des heures (temps.js). Texte non fiable (note de
// reprise, branche, PC, *quoi*) posé par textContent seulement, jamais tronqué.

import { el, vider } from "./dom.js";
import {
  effacerErreur, lireOperations, montrerErreur, operationsDe, oublierOperations, texteEchec,
} from "./operations.js";
import { titreAttente } from "./synthese.js";
import { heureCourte, lireInstant } from "./temps.js";
import { enregistrerSection } from "./tiroir.js";
import { libelleAction, listeEtiquettes, pastilleAction, pastilleType } from "./types.js";

export const TEXTE_SANS_SESSION = "Aucune session connue.";
export const TEXTE_NON_RELUS = "Faits du dépôt non relus. Lancez un scan.";
export const TEXTE_HORS_CHANTIER = "Hors chantier.";

const CI = new Map([["verte", "verte"], ["rouge", "rouge"], ["en_cours", "en cours"],
  ["aucune", "aucune"]]);

function texteDe(valeur) {
  return typeof valeur === "string" && valeur !== "" ? valeur : null;
}

function entier(valeur) {
  return Number.isInteger(valeur) && valeur >= 0 ? valeur : 0;
}

function bloc() {
  return el("div", "tiroir-bloc");
}

function heure(valeur, maintenant) {
  const instant = lireInstant(valeur);
  return instant === null ? null : heureCourte(instant, maintenant);
}

// --- État ------------------------------------------------------------------------------------

function rendreEtat({ carte, etat }) {
  if (!carte) {
    return null;
  }
  const racine = bloc();
  const attend = carte.action === "attend-utilisateur";
  const tete = el("p", "tiroir-etat");
  tete.append(pastilleAction(carte.action, libelleAction(carte.action, titreAttente(etat))));
  if (attend) {
    tete.append(pastilleType(carte.type));
  }
  racine.append(tete);
  const quoi = attend ? texteDe(carte.quoi) : null;
  if (quoi !== null) {
    racine.append(el("p", "quoi", quoi));
  } else {
    const raison = carte.raison && texteDe(carte.raison.texte);
    if (raison !== null) {
      racine.append(el("p", "raison", raison));
    }
  }
  const phases = Array.isArray(carte.phase) ? carte.phase.filter((p) => texteDe(p) !== null) : [];
  if (phases.length > 0) {
    racine.append(el("p", "phase", `phase : ${phases.join(", ")}`));
  }
  const etiquettes = listeEtiquettes(carte);
  if (etiquettes !== null) {
    racine.append(etiquettes);
  }
  return racine;
}

// --- Sessions par PC -------------------------------------------------------------------------

function ligneSession(session, maintenant) {
  const item = el("li", "session");
  const parties = [];
  const statut = session.statut && texteDe(session.statut.texte);
  if (statut !== null) {
    parties.push(el("span", "session-statut", statut));
  }
  for (const [champ, prefixe] of [["debut", "début"], ["dernier_tour", "dernier tour"],
    ["fin", "fin"]]) {
    const quand = heure(session[champ], maintenant);
    if (quand !== null) {
      parties.push(el("span", null, `${prefixe} ${quand}`));
    }
  }
  const branche = texteDe(session.branche);
  if (branche !== null) {
    parties.push(el("span", "session-branche", branche));
  }
  const meta = el("p", "meta");
  parties.forEach((partie, i) => {
    if (i > 0) {
      meta.append(el("span", "meta-sep", " · "));
    }
    meta.append(partie);
  });
  item.append(meta);
  const note = texteDe(session.note);
  if (note !== null) {
    item.append(el("p", "note-reprise", note));
  }
  return item;
}

function rendreSessions({ detail, maintenant }) {
  const racine = bloc();
  const sessions = detail && Array.isArray(detail.sessions)
    ? detail.sessions.filter((s) => s && typeof s === "object") : [];
  if (sessions.length === 0) {
    racine.append(el("p", "neutre", TEXTE_SANS_SESSION));
    return racine;
  }
  // Sessions déjà triées par PC puis la plus récente d'abord (noyau) : un groupe par PC.
  let liste = null;
  let pcCourant = null;
  for (const session of sessions) {
    const pc = texteDe(session.pc) || "?";
    if (liste === null || pc !== pcCourant) {
      pcCourant = pc;
      liste = el("ul", "sessions");
      racine.append(el("h4", "tiroir-pc", pc), liste);
    }
    liste.append(ligneSession(session, maintenant));
  }
  return racine;
}

// --- Faits du dépôt --------------------------------------------------------------------------

function texteCommits(commits) {
  if (!commits || typeof commits !== "object") {
    return "aucun";
  }
  const parties = Object.keys(commits)
    .filter((type) => entier(commits[type]) > 0)
    .map((type) => `${entier(commits[type])} ${type}`);
  return parties.length > 0 ? parties.join(", ") : "aucun";
}

function rendreFaits({ detail, maintenant }) {
  const racine = bloc();
  const depot = detail && detail.depot && typeof detail.depot === "object" ? detail.depot : null;
  if (depot === null) {
    racine.append(el("p", "neutre", TEXTE_NON_RELUS));
    return racine;
  }
  const stories = depot.sprint_status === "absent"
    ? "pas de sprint-status.yaml" : String(entier(depot.stories_ouvertes));
  const liste = el("ul", "faits-depot");
  liste.append(
    el("li", null, `Release : ${texteDe(depot.tag) || "aucune"}`),
    el("li", null, `Commits depuis la release : ${texteCommits(depot.commits)}`),
    el("li", null, `PR ouvertes : ${entier(depot.prs_ouvertes)}`),
    el("li", null, `Stories ouvertes : ${stories}`),
    el("li", null, `CI de main : ${CI.get(depot.ci) || "aucune"}`),
  );
  racine.append(liste);
  const origine = detail.depot_de && typeof detail.depot_de === "object" ? detail.depot_de : null;
  const pc = origine ? texteDe(origine.pc) : null;
  if (pc !== null) {
    const quand = heure(origine.genere_a, maintenant);
    racine.append(el("p", "meta", quand !== null ? `relus sur ${pc}, ${quand}` : `relus sur ${pc}`));
  }
  return racine;
}

// --- Critères de stabilité -------------------------------------------------------------------

function rendreCriteres({ detail }) {
  const criteres = detail && Array.isArray(detail.criteres) ? detail.criteres : null;
  if (criteres === null) {
    return null;
  }
  const liste = el("ul", "criteres");
  for (const critere of criteres) {
    if (!critere || typeof critere !== "object") {
      continue;
    }
    const etat = critere.rempli === true ? "rempli" : "non rempli";
    const precision = texteDe(critere.precision);
    const texte = `${texteDe(critere.libelle) || ""} : ${etat}${precision ? ` (${precision})` : ""}`;
    liste.append(el("li", critere.rempli === true ? "critere critere-rempli" : "critere", texte));
  }
  return liste;
}

// --- Attentes durables (stories 10.1 et 10.2) ------------------------------------------------

export const TEXTE_CLOTURE_EN_ATTENTE = "Clôture en attente de synchro";
export const TEXTE_CLORE = "C'est fait";
export const TEXTE_CONFIRMER = "Confirmer";

// Attentes lisibles du détail : `{ story, depuis, quoi }`. Libellés fabriqués par le noyau
// (`quoi`) : aucune ligne du journal n'arrive jusqu'ici.
function attentesDe(detail) {
  const brutes = detail && Array.isArray(detail.attentes_durables) ? detail.attentes_durables : [];
  const valides = [];
  for (const a of brutes) {
    const quoi = a && typeof a === "object" ? texteDe(a.quoi) : null;
    if (quoi !== null && typeof a.story === "string"
      && (a.depuis === null || typeof a.depuis === "string")) {
      valides.push({ story: a.story, depuis: a.depuis, quoi });
    }
  }
  return valides;
}

const cleDe = (a) => `${a.story}@${a.depuis === null ? "sprint" : a.depuis}`;

// Clés des clôtures déjà déposées pour ce projet (file lue par `GET /api/operations`).
function clotures(corps, nom) {
  return new Set(operationsDe(corps, nom).operations
    .filter((o) => o.verbe === "clore_attente").map(cleDe));
}

function ligneAttente(s, a) {
  const li = el("li", "attente-durable");
  const zone = el("span", "attente-cloture");
  const erreur = el("div", "erreur-attente");
  const bouton = el("button", "btn2 clore-attente", TEXTE_CLORE);
  bouton.type = "button";
  li.append(el("span", "attente-texte", a.quoi), zone, erreur);
  zone.append(bouton);
  const ligne = { li, bouton, zone, erreur, attente: a, confirme: false, envoi: false };
  bouton.addEventListener("click", () => clic(s, ligne));
  return ligne;
}

function enAttenteDeSynchro(ligne) {
  vider(ligne.zone);
  ligne.zone.append(el("span", "meta cloture-en-attente", TEXTE_CLOTURE_EN_ATTENTE));
}

async function clic(s, ligne) {
  if (ligne.envoi) {
    return;
  }
  if (!ligne.confirme) {
    ligne.confirme = true;
    ligne.bouton.textContent = TEXTE_CONFIRMER;
    return;
  }
  ligne.envoi = true;
  ligne.bouton.disabled = true;
  const { statut, corps } = await s.ctx.appeler("POST", "/api/attentes/clore", {
    json: { projet: s.ctx.nom, story: ligne.attente.story, depuis: ligne.attente.depuis },
  });
  ligne.envoi = false;
  if (statut === 202) {
    oublierOperations();
    effacerErreur(ligne.erreur);
    enAttenteDeSynchro(ligne);
    return;
  }
  ligne.bouton.disabled = false;
  ligne.confirme = false;
  ligne.bouton.textContent = TEXTE_CLORE;
  const texte = texteEchec(statut, corps);
  if (texte !== null) {
    montrerErreur(ligne.erreur, texte, true);
  }
}

// Marque « Clôture en attente de synchro » les attentes dont la clôture est dans la file.
async function lireFile(s) {
  const { statut, corps } = await lireOperations(s.ctx);
  if (statut !== 200) {
    return;
  }
  const deposees = clotures(corps, s.ctx.nom);
  for (const ligne of s.lignes.values()) {
    if (deposees.has(cleDe(ligne.attente)) && ligne.zone.querySelector(".cloture-en-attente") === null) {
      enAttenteDeSynchro(ligne);
    }
  }
}

function rendreAttentes(ctx) {
  const attentes = attentesDe(ctx.detail);
  if (attentes.length === 0) {
    return null;
  }
  const liste = el("ul", "attentes-durables");
  const s = { ctx, liste, lignes: new Map() };
  ETATS_ATTENTES.set(liste, s);
  for (const a of attentes) {
    const ligne = ligneAttente(s, a);
    s.lignes.set(cleDe(a), ligne);
    liste.append(ligne.li);
  }
  lireFile(s);
  return liste;
}

// Relecture de l'état : une attente close et synchronisée disparaît ; les autres gardent leur
// bouton (et une confirmation à moitié faite).
function majAttentes(noeud, ctx) {
  const s = ETATS_ATTENTES.get(noeud);
  if (s === undefined) {
    return;
  }
  s.ctx = ctx;
  const presentes = new Set(attentesDe(ctx.detail).map(cleDe));
  for (const [cle, ligne] of [...s.lignes]) {
    if (!presentes.has(cle) && !ligne.envoi) {
      ligne.li.remove();
      s.lignes.delete(cle);
    }
  }
  lireFile(s);
}

const ETATS_ATTENTES = new WeakMap();

// --- Chantier et dépendances -----------------------------------------------------------------

// Membres d'une dépendance « A ← B » (forme validée par le schéma de projets.yaml).
export function membresDependance(ligne) {
  if (typeof ligne !== "string") {
    return [];
  }
  return ligne.split(" ← ");
}

function rendreChantier({ nom, carte, etat }) {
  const racine = bloc();
  const chantier = carte ? texteDe(carte.chantier) : null;
  racine.append(el("p", null, chantier !== null ? `Chantier : ${chantier}` : TEXTE_HORS_CHANTIER));
  const dependances = etat && Array.isArray(etat.dependances) ? etat.dependances : [];
  for (const ligne of dependances) {
    if (membresDependance(ligne).includes(nom)) {
      racine.append(el("p", "dependance", ligne));
    }
  }
  return racine;
}

enregistrerSection({ id: "etat", titre: "État", rendre: rendreEtat });
enregistrerSection({
  id: "attentes", titre: "Attentes durables", rendre: rendreAttentes, maj: majAttentes,
});
enregistrerSection({ id: "sessions", titre: "Sessions par PC", rendre: rendreSessions });
enregistrerSection({ id: "faits", titre: "Faits du dépôt", rendre: rendreFaits });
enregistrerSection({ id: "criteres", titre: "Critères de stabilité", rendre: rendreCriteres });
enregistrerSection({ id: "chantier", titre: "Chantier et dépendances", rendre: rendreChantier });
