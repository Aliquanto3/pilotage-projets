"""Opérations métier de la mémoire, indépendantes du transport (P1.6).

Consommées par la CLI (`memoire/cli.py`), par le serveur MCP (P1.7, un outil `memoire_<nom>` par
fonction) et par les skills. Aucune E/S de transport, aucune sortie : chaque fonction rend un
`dict` JSON-sérialisable ou lève une erreur typée.

Signatures (mots-clés seuls après `projet` ; `projet` accepte `_global`, `<org>/<nom>`,
`<org>--<nom>` ou `<nom>` seul avec `chemins.proprietaire_github()`) :
- `context_pack(projet, *, max_tokens=1500) -> dict` (`memoire_context_pack`) :
  `{texte, tokens_estimes, inclus, omis: {raison: n}, flags_ouverts, tronque}` ;
- `search(requete, *, projet=None, toutes_cles=False, couche=None, inclure_flags=False,
  max_tokens=1200) -> dict` (`memoire_search`) : `{texte, tokens_estimes, resultats,
  omis: {raison: n}}` ; flags exclus par défaut, inclus avec `inclure_flags` ou `couche="flags"`,
  et alors seulement dans `resultats`, jamais dans `texte` ;
- `state_update(projet, *, tache, prochaine_action, agent=AGENT_DEFAUT, branche=None,
  blocages=None, fichiers_touches=None, sources_explorees=None, refs=None) -> dict`
  (`memoire_state_update`) : `{projet, ecrit: "state"}` ;
- `history_append(projet, *, type, titre, resume, evidence, agent=AGENT_DEFAUT, raison=None,
  annule=None) -> dict` (`memoire_history_append`) : `{projet, id}` ;
- `flag(projet, *, kind, detail, evidence, agent=AGENT_DEFAUT, cible=None) -> dict`
  (`memoire_flag`) : `{projet, id}`.
Une preuve est `{"type": ..., "ref": ...}`. `agent` est facultatif : P1.7 passe celui qu'il tire
de `clientInfo.name` ; sans lui, `AGENT_DEFAUT` (`autre`). Les champs serveur (`schema`, `id`,
`date`, `maj`, `pc`) sont posés ici, jamais acceptés du client.

Erreurs (toutes dérivées de `ErreurMemoire`) : `ArgumentInvalide` (projet, bornes, forme),
`MutationRefusee` (schéma, secret, collision, lien : rien n'est écrit), `Indisponible` (verrou
tenu, index SQLite verrouillé, configuration ou disque, dont `stockage.ErreurIO`). Aucun message ne recopie une
valeur refusée.

Packing et recherche restent dans `noyau.memoire.empaqueter_contexte` et `index.chercher` ; nonce
frais à chaque appel, même date du jour (`date.today()`) pour les deux.
"""

import os
import sqlite3
from collections import Counter
from datetime import UTC, date, datetime

from pilotage import chemins
from pilotage.memoire import index, records, stockage
from pilotage.noyau import ids
from pilotage.noyau import memoire as noyau_memoire
from pilotage.noyau.schemas.erreurs import ErreurValidation

AGENT_DEFAUT = "autre"
MAX_TOKENS_CONTEXT_PACK = noyau_memoire.MAX_TOKENS_CONTEXT_PACK
MAX_TOKENS_SEARCH = noyau_memoire.MAX_TOKENS_SEARCH
_ESSAIS_ID = 5


class ErreurMemoire(Exception):
    """Racine des erreurs de l'API ; le message est sûr à afficher."""


class ArgumentInvalide(ErreurMemoire):
    """Argument hors forme ou hors borne."""


class MutationRefusee(ErreurMemoire):
    """Mutation refusée par les schémas ou le stockage, avant toute écriture."""


class Indisponible(ErreurMemoire):
    """Mémoire momentanément ou durablement inutilisable (verrou, configuration, disque)."""


def _cle(projet: object) -> str:
    try:
        try:
            proprietaire = chemins.proprietaire_github()
        except chemins.ErreurConfiguration:
            proprietaire = None
        return ids.normaliser_cle_projet(projet, proprietaire)  # type: ignore[arg-type]
    except ids.ErreurId as exc:
        raise ArgumentInvalide(str(exc)) from None


def _lire[T](operation) -> T:
    """Exécute une lecture ; les erreurs de stockage deviennent des erreurs typées."""
    try:
        return operation()
    except (stockage.ErreurVerrou, stockage.ErreurIO) as exc:
        raise Indisponible(str(exc)) from None
    except (stockage.ErreurStockage, ids.ErreurId) as exc:
        raise ArgumentInvalide(str(exc)) from None
    except (chemins.ErreurConfiguration, OSError) as exc:
        raise Indisponible(f"mémoire inutilisable : {type(exc).__name__}") from None
    except sqlite3.Error as exc:  # index verrouillé au-delà du délai, disque plein…
        raise Indisponible(f"index de la mémoire indisponible : {type(exc).__name__}") from None


def _ecrire(operation) -> None:
    try:
        operation()
    except (stockage.ErreurVerrou, stockage.ErreurIO) as exc:
        raise Indisponible(str(exc)) from None
    except (stockage.ErreurStockage, ErreurValidation) as exc:
        raise MutationRefusee(str(exc)) from None
    except (chemins.ErreurConfiguration, OSError) as exc:
        raise Indisponible(f"mémoire inutilisable : {type(exc).__name__}") from None


def _maintenant() -> datetime:
    return datetime.now(UTC)


def _identifiant() -> str:
    return f"{_maintenant():%Y%m%dT%H%M%SZ}-{os.urandom(4).hex()}"


def _horodatage() -> str:
    return f"{_maintenant():%Y-%m-%dT%H:%M:%SZ}"


def _pc() -> str:
    try:
        return chemins.nom_pc()
    except ids.ErreurId as exc:
        raise Indisponible(str(exc)) from None


# --- Lecture --------------------------------------------------------------------------------


def _resumer(omis: list[dict]) -> dict[str, int]:
    return dict(sorted(Counter(o["raison"] for o in omis).items()))


def context_pack(projet: str, *, max_tokens: int = MAX_TOKENS_CONTEXT_PACK) -> dict:
    """Contexte borné et cadré du projet (State, Records actifs, 5 History, nombre de flags)."""
    cle = _cle(projet)
    # Borne vérifiée avant toute lecture disque.
    if (
        type(max_tokens) is not int
        or not noyau_memoire.MAX_TOKENS_MIN <= max_tokens <= noyau_memoire.MAX_TOKENS_MAX
    ):
        raise ArgumentInvalide(
            f"max_tokens : entier de {noyau_memoire.MAX_TOKENS_MIN} "
            f"à {noyau_memoire.MAX_TOKENS_MAX} attendu"
        )

    def lire() -> dict:
        state, illisibles = stockage.lire_state(cle)
        fiches = records.lire_records(cle)
        valeurs = list(fiches.valeurs)
        illisibles += fiches.omis
        if cle != ids.CLE_GLOBALE:
            globales = records.lire_records(ids.CLE_GLOBALE)
            valeurs += globales.valeurs
            illisibles += globales.omis
        histoire = stockage.lire_history(cle)
        illisibles += histoire.omis
        ouverts = sum(1 for f in stockage.lister_flags(cle).valeurs if f["statut"] == "ouvert")
        paquet = noyau_memoire.empaqueter_contexte(
            state, valeurs, histoire.valeurs, ouverts,
            max_tokens=max_tokens, nonce=os.urandom(16).hex(), aujourd_hui=date.today(),
        )
        omis = _resumer(paquet["omis"])
        if illisibles:
            omis["illisible"] = illisibles
        return {**paquet, "omis": omis}

    return _lire(lire)


def search(
    requete: str, *, projet: str | None = None, toutes_cles: bool = False,
    couche: str | None = None, inclure_flags: bool = False,
    max_tokens: int = MAX_TOKENS_SEARCH,
) -> dict:
    """Recherche plein texte ; portée : `projet` et `_global`, tous les scopes sur option."""
    if not isinstance(requete, str):
        raise ArgumentInvalide("requete : chaîne attendue")
    cle = None if projet is None else _cle(projet)

    def chercher() -> dict:
        try:
            return index.chercher(
                requete, projet=cle, toutes_cles=toutes_cles, couche=couche,
                inclure_flags=bool(inclure_flags) or couche == "flags",
                max_tokens=max_tokens, aujourd_hui=date.today(),
            )
        except ValueError as exc:
            if isinstance(exc, stockage.ErreurStockage | ids.ErreurId):
                raise
            raise ArgumentInvalide(str(exc)) from None

    return _lire(chercher)


# --- Écriture -------------------------------------------------------------------------------


def state_update(
    projet: str, *, tache: str, prochaine_action: str, agent: str = AGENT_DEFAUT,
    branche: str | None = None, blocages: list[str] | None = None,
    fichiers_touches: list[str] | None = None, sources_explorees: list[str] | None = None,
    refs: list[dict] | None = None,
) -> dict:
    """Remplace le State du projet (un fichier par projet)."""
    cle = _cle(projet)
    objet: dict = {
        "schema": 1, "projet": cle, "maj": _horodatage(), "pc": _pc(), "agent": agent,
        "tache": tache, "prochaine_action": prochaine_action,
    }
    facultatifs = {
        "branche": branche, "blocages": blocages, "fichiers_touches": fichiers_touches,
        "sources_explorees": sources_explorees, "refs": refs,
    }
    objet.update({nom: v for nom, v in facultatifs.items() if v is not None})
    _ecrire(lambda: stockage.ecrire_state(objet))
    return {"projet": cle, "ecrit": "state"}


def _avec_id_frais(objet: dict, ecrire) -> None:
    """Écrit `objet` avec un id frais ; réessaie sur collision (même seconde, même suffixe)."""
    for essai in range(_ESSAIS_ID):
        objet["id"] = _identifiant()
        try:
            ecrire(objet)
            return
        except stockage.ErreurCollision as exc:
            if essai == _ESSAIS_ID - 1:
                raise MutationRefusee(str(exc)) from None
        except (stockage.ErreurVerrou, stockage.ErreurIO) as exc:
            raise Indisponible(str(exc)) from None
        except (stockage.ErreurStockage, ErreurValidation) as exc:
            raise MutationRefusee(str(exc)) from None
        except (chemins.ErreurConfiguration, OSError) as exc:
            raise Indisponible(f"mémoire inutilisable : {type(exc).__name__}") from None


def history_append(
    projet: str, *, type: str, titre: str, resume: str, evidence: list[dict],  # noqa: A002
    agent: str = AGENT_DEFAUT, raison: str | None = None, annule: str | None = None,
) -> dict:
    """Ajoute une entrée à l'historique du projet ; `evidence` (1 à 5 preuves) obligatoire."""
    cle = _cle(projet)
    objet: dict = {
        "schema": 1, "projet": cle, "date": _horodatage(), "pc": _pc(), "agent": agent,
        "type": type, "titre": titre, "resume": resume, "evidence": evidence,
    }
    if raison is not None:
        objet["raison"] = raison
    if annule is not None:
        objet["annule"] = annule
    _avec_id_frais(objet, stockage.ajouter_history)
    return {"projet": cle, "id": objet["id"]}


def flag(
    projet: str, *, kind: str, detail: str, evidence: list[dict], agent: str = AGENT_DEFAUT,
    cible: str | None = None,
) -> dict:
    """Crée un signalement ouvert ; la cible, si donnée, est un record existant."""
    cle = _cle(projet)
    objet: dict = {
        "schema": 1, "projet": cle, "date": _horodatage(), "pc": _pc(), "agent": agent,
        "kind": kind, "detail": detail, "evidence": evidence, "statut": "ouvert",
    }
    if cible is not None:
        objet["cible"] = cible
    _avec_id_frais(objet, stockage.creer_flag)
    return {"projet": cle, "id": objet["id"]}


def initialiser() -> list[str]:
    """Crée les dossiers `state/`, `history/`, `records/_global/`, `flags/` s'ils manquent."""
    def creer() -> list[str]:
        racine = chemins.memoire()
        crees = []
        for relatif in ("state", "history", "records/_global", "flags"):
            dossier = chemins.joindre_sous(racine, *relatif.split("/"))
            dossier.mkdir(parents=True, exist_ok=True)
            crees.append(relatif)
        return crees

    return _lire(creer)
