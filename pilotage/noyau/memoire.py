"""Mémoire des agents, partie pure (Palier 1, story P1.2) : tokens, frontmatter, packing borné.

Aucune E/S, aucune horloge, aucun aléa, aucun YAML : le nonce et la date du jour viennent de
l'appelant (`pilotage/memoire/`), le frontmatter est rendu brut et désérialisé hors du noyau.

`empaqueter_contexte` assemble le contexte rendu par `context_pack` (et la partie mémoire de
`search`) : State, puis Records actifs, puis History, puis le seul nombre de flags ouverts, le
tout cadré par `cadrage.cadrer_memoire` et tenu sous `max_tokens` estimés (texte rendu entier :
préambule, délimiteurs, métadonnées).
"""

import re
import unicodedata
from datetime import date, datetime

from pilotage.noyau import cadrage
from pilotage.noyau import texte as noyau_texte

MAX_TOKENS_MIN = 400
MAX_TOKENS_MAX = 4000
MAX_TOKENS_CONTEXT_PACK = 1500  # défaut de `context_pack`
MAX_TOKENS_SEARCH = 1200  # défaut de `search`
MAX_HISTORY = 5
# Retrait des champs d'un State trop gros, dans cet ordre (précisions P1.2).
RETRAITS_STATE = ("sources_explorees", "fichiers_touches", "refs", "blocages")

_SEPARATEUR = "\n\n"
_MOT = re.compile(r"\w+")


class ErreurFrontmatter(ValueError):
    """Fiche sans frontmatter `---` ouvrant et fermant."""


def estimer_tokens(texte: str) -> int:
    """Borne conservatrice : un token pour trois octets UTF-8, arrondi au supérieur."""
    return (len(texte.encode("utf-8")) + 2) // 3


def parser_frontmatter(contenu: str) -> tuple[str, str]:
    """`(frontmatter_brut, corps)` d'une fiche `records/<scope>/<slug>.md`.

    La première ligne doit être `---` (BOM UTF-8 initial toléré), le frontmatter s'arrête à la
    ligne `---` suivante ; les fins de ligne `\\r\\n` sont ramenées à `\\n` partout. Le
    frontmatter est rendu tel quel (sans désérialisation) et le corps est tout ce qui suit la
    ligne fermante. Lève `ErreurFrontmatter` si l'une des deux lignes manque, `TypeError` si
    `contenu` n'est pas une chaîne.
    """
    if not isinstance(contenu, str):
        raise TypeError("contenu : chaîne attendue")
    lignes = contenu.removeprefix("﻿").replace("\r\n", "\n").split("\n")
    if lignes[0] != "---":
        raise ErreurFrontmatter("frontmatter : ligne --- initiale attendue")
    for rang in range(1, len(lignes)):
        if lignes[rang] == "---":
            return "\n".join(lignes[1:rang]), "\n".join(lignes[rang + 1:])
    raise ErreurFrontmatter("frontmatter : ligne --- fermante attendue")


def _mots(texte: str) -> set[str]:
    """Mots pliés (NFKD sans combinants, `casefold`) d'au moins trois lettres."""
    plie = "".join(
        c for c in unicodedata.normalize("NFKD", texte) if unicodedata.category(c) != "Mn"
    ).casefold()
    return {m for m in _MOT.findall(plie) if sum(c.isalpha() for c in m) >= 3}


def _suspect(*textes: str) -> bool:
    return any(noyau_texte.est_secret_probable(t) for t in textes)


def _rendre_state(state: dict, retires: tuple[str, ...]) -> str:
    lignes = [
        f"Projet : {state['projet']}",
        f"Mis à jour : {state['maj']} sur {state['pc']} par {state['agent']}",
        f"Tâche : {state['tache']}",
        f"Prochaine action : {state['prochaine_action']}",
    ]
    if state.get("branche"):
        lignes.append(f"Branche : {state['branche']}")
    for cle, titre in (
        ("blocages", "Blocages"),
        ("fichiers_touches", "Fichiers touchés"),
        ("sources_explorees", "Sources explorées"),
    ):
        if state.get(cle) and cle not in retires:
            lignes += [f"{titre} :", *(f"- {e}" for e in state[cle])]
    if state.get("refs") and "refs" not in retires:
        lignes += ["Références :", *(f"- {r['type']} : {r['ref']}" for r in state["refs"])]
    return "\n".join(lignes)


def _textes_state(state: dict) -> list[str]:
    textes = [state["projet"], state["agent"], state["tache"], state["prochaine_action"]]
    textes += [state["branche"]] if state.get("branche") else []
    for cle in ("blocages", "fichiers_touches", "sources_explorees"):
        textes += list(state.get(cle) or [])
    textes += [r["ref"] for r in state.get("refs") or []]
    return textes


def _rendre_record(record: dict) -> str:
    lignes = [f"Titre : {record['titre']}"]
    if record.get("tags"):
        lignes.append(f"Tags : {', '.join(record['tags'])}")
    lignes.append(f"Vérifiée le : {record['verified_at']}")
    corps = record.get("corps") or ""
    return "\n".join(lignes) + ("\n\n" + corps if corps.strip() else "")


def _rendre_history(entree: dict) -> str:
    lignes = [
        f"Date : {entree['date']} ({entree['type']})",
        f"Titre : {entree['titre']}",
        f"Résumé : {entree['resume']}",
    ]
    if entree.get("raison"):
        lignes.append(f"Raison : {entree['raison']}")
    return "\n".join(lignes)


def _jour(valeur: object) -> date:
    if isinstance(valeur, datetime):
        return valeur.date()
    if isinstance(valeur, date):
        return valeur
    if isinstance(valeur, str):
        return date.fromisoformat(valeur)
    raise TypeError("aujourd_hui : datetime.date ou chaîne AAAA-MM-JJ attendue")


def _valider_max_tokens(max_tokens: object) -> int:
    if type(max_tokens) is not int or not MAX_TOKENS_MIN <= max_tokens <= MAX_TOKENS_MAX:
        raise ValueError(f"max_tokens : entier de {MAX_TOKENS_MIN} à {MAX_TOKENS_MAX} attendu")
    return max_tokens


def ligne_flags(nb_flags: int) -> str:
    """Métadonnée hors cadre : le seul nombre de signalements ouverts, jamais leur texte."""
    return f"Signalements ouverts pour ce projet : {nb_flags}."


def empaqueter_contexte(
    state: dict | None,
    records: list[dict],
    history: list[dict],
    nb_flags: int,
    *,
    max_tokens: int,
    nonce: str,
    aujourd_hui: date | str,
) -> dict:
    """Contexte borné et cadré d'un projet, déterministe pour des entrées et un nonce donnés.

    Entrées, déjà validées par les schémas `memoire_*` (aucune revalidation de forme ici ; un
    objet incomplet lève `KeyError`) :
    - `state` : `dict` d'un `state/<cle>.json` (`memoire_state`), ou `None` ;
    - `records` : `list[dict]`, chaque `dict` = frontmatter désérialisé (`memoire_record`,
      `verified_at` en chaîne `AAAA-MM-JJ`) plus la clé `"corps"` (corps Markdown, chaîne) ;
      l'appelant passe les fiches du projet et de `_global` ;
    - `history` : `list[dict]` des lignes de `history/<cle>.jsonl` du projet (`memoire_history`) ;
    - `nb_flags` : nombre de flags `ouvert` du projet (entier ≥ 0) ; aucun texte de flag n'entre ;
    - `max_tokens` : entier de `MAX_TOKENS_MIN` (400) à `MAX_TOKENS_MAX` (4000), sinon
      `ValueError` (refus, pas de bornage silencieux) ; défauts des appelants :
      `MAX_TOKENS_CONTEXT_PACK`, `MAX_TOKENS_SEARCH` ;
    - `nonce` : 32 hex minuscules, frais à chaque appel, sinon `ValueError` ;
    - `aujourd_hui` : date du jour (`datetime.date`, ou chaîne `AAAA-MM-JJ`) fournie par
      l'appelant ; une fiche est expirée quand `aujourd_hui > verified_at + ttl_days`.

    Ordre : 1. State (`trust=agent_state`) ; 2. Records `active` non expirés, ceux du projet puis
    ceux de `_global`, chacun trié par pertinence décroissante (mots distincts de `state.tache`,
    pliés, d'au moins trois lettres, trouvés dans titre, tags et corps), puis `verified_at`
    décroissant, puis `id` (`trust=curated`) ; 3. les `MAX_HISTORY` History les plus récentes par
    `id` décroissant, hors annulations et entrées annulées (`trust=agent_history`) ; le parcours
    s'arrête à la cinquième retenue : rien de plus ancien n'est rendu ni listé dans `omis`
    (annulations comprises) ; seules les entrées plus récentes que la cinquième retenue
    (annulations, annulées, suspectes) y figurent ; 4. la ligne
    `ligne_flags(nb_flags)`, hors cadre, toujours présente.

    Budget : `estimer_tokens(texte) <= max_tokens`, préambule, délimiteurs et ligne des flags
    compris. Un bloc qui ne tient pas est sauté (jamais tronqué) et l'on passe au suivant. Un
    State trop gros perd dans l'ordre `RETRAITS_STATE` ; s'il ne tient toujours pas, il est omis.

    Tout texte libre rendu passe par `texte.est_secret_probable` : une entrée suspecte est omise
    en entier, jamais masquée.

    Résultat : `{"texte": str, "tokens_estimes": int, "inclus": [identifiant, …],
    "omis": [{"id": identifiant, "raison": r}, …], "flags_ouverts": int, "tronque": bool}`, où
    `r` ∈ `secret`, `budget`, `stale`, `deprecated`, `expire`, `annulee`, `annulation` et
    `tronque` vaut vrai si le State a été réduit ou omis faute de place.
    """
    max_tokens = _valider_max_tokens(max_tokens)
    entete = cadrage.preambule_memoire(nonce)
    jour = _jour(aujourd_hui)
    if type(nb_flags) is not int or nb_flags < 0:
        raise ValueError("nb_flags : entier positif ou nul attendu")
    pied = ligne_flags(nb_flags)
    budget_octets = 3 * max_tokens  # estimer_tokens(t) <= max_tokens  <=>  octets <= 3 * max
    taille = len((entete + _SEPARATEUR + pied).encode("utf-8"))
    cadres: list[str] = []
    inclus: list[str] = []
    omis: list[dict] = []
    tronque = False

    def placer(identifiant: str, trust: str, rendu: str) -> bool:
        nonlocal taille
        cadre = cadrage.cadrer_bloc_memoire(identifiant, trust, rendu, nonce)
        poids = len((cadre + _SEPARATEUR).encode("utf-8"))
        if taille + poids > budget_octets:
            return False
        cadres.append(cadre)
        inclus.append(identifiant)
        taille += poids
        return True

    # 1. State
    tache = ""
    if state is not None:
        identifiant = f"state/{state['projet']}"
        if _suspect(*_textes_state(state)):
            omis.append({"id": identifiant, "raison": "secret"})
        else:
            tache = state["tache"]
            for n in range(len(RETRAITS_STATE) + 1):
                if placer(identifiant, "agent_state", _rendre_state(state, RETRAITS_STATE[:n])):
                    tronque = n > 0  # n = 0 n'a pas tenu : le rendu réduit diffère
                    break
            else:
                tronque = True
                omis.append({"id": identifiant, "raison": "budget"})

    # 2. Records
    mots_tache = _mots(tache)
    candidats = []
    for record in records:
        identifiant = f"records/{record['id']}"
        if record["status"] != "active":
            omis.append({"id": identifiant, "raison": record["status"]})
            continue
        verifie = date.fromisoformat(record["verified_at"])
        # Écart en jours, pas `verifie + ttl` : aucune OverflowError près de 9999-12-31.
        if (jour - verifie).days > record["ttl_days"]:
            omis.append({"id": identifiant, "raison": "expire"})
            continue
        tags = list(record.get("tags") or [])
        corps = record.get("corps") or ""
        if _suspect(record["titre"], corps, *tags):
            omis.append({"id": identifiant, "raison": "secret"})
            continue
        pertinence = len(mots_tache & _mots(" ".join([record["titre"], *tags, corps])))
        cle = (record["scope"] == "_global", -pertinence, -verifie.toordinal(), record["id"])
        candidats.append((cle, identifiant, record))
    for _cle, identifiant, record in sorted(candidats, key=lambda c: c[0]):
        if not placer(identifiant, "curated", _rendre_record(record)):
            omis.append({"id": identifiant, "raison": "budget"})

    # 3. History
    annulees = {e["annule"] for e in history if e.get("annule")}
    retenues = []
    for entree in sorted(history, key=lambda e: e["id"], reverse=True):
        identifiant = f"history/{entree['id']}"
        if entree.get("annule"):
            omis.append({"id": identifiant, "raison": "annulation"})
        elif entree["id"] in annulees:
            omis.append({"id": identifiant, "raison": "annulee"})
        elif _suspect(entree["titre"], entree["resume"], entree.get("raison") or ""):
            omis.append({"id": identifiant, "raison": "secret"})
        else:
            retenues.append((identifiant, entree))
            if len(retenues) == MAX_HISTORY:
                break  # rien n'est listé dans `omis` au-delà de la cinquième retenue
    for identifiant, entree in retenues:
        if not placer(identifiant, "agent_history", _rendre_history(entree)):
            omis.append({"id": identifiant, "raison": "budget"})

    # 4. Flags : nombre seul, hors cadre.
    morceaux = [entete, *cadres] if cadres else []
    texte = _SEPARATEUR.join([*morceaux, pied])
    return {
        "texte": texte,
        "tokens_estimes": estimer_tokens(texte),
        "inclus": inclus,
        "omis": omis,
        "flags_ouverts": nb_flags,
        "tronque": tronque,
    }
