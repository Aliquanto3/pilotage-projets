"""Index local SQLite FTS5 de la mémoire et recherche (P1.4).

Fichier `chemins.index_memoire()` (racine locale, jamais dans `memoire/`), jetable : il se
reconstruit seul. Une ligne de `documents` par entrée (fiche, state, ligne d'history, flag) et une
ligne de `documents_fts` de même `rowid` ; les fichiers refusés (secret, invalide, lien) gardent
une ligne `status = 'omis:<raison>'` sans entrée FTS, ce qui permet de les compter.

API publique :
- `reindexer(inclure_flags=False) -> dict` : réindexation incrémentale (un fichier n'est relu que
  si `(mtime_ns, taille)` a changé), compteurs `ajoutes`, `modifies`, `supprimes`, `inchanges`,
  `illisibles` (lecture impossible : réessayée à l'appel suivant), `doublons` (doc_id déjà pris) ;
- `chercher(requete, *, projet, toutes_cles=False, couche=None, inclure_flags=False,
  max_tokens=1200, aujourd_hui=None) -> dict` : réindexe puis cherche, rend `{"texte",
  "tokens_estimes", "resultats": [{"doc_id", "couche", "scope", "score"}], "omis": {raison: n}}`.

`chercher` :
- portée : `projet` et `_global`, ou tous les scopes si `toutes_cles` ; `projet=None` sans
  `toutes_cles` : `_global` seul ; `couche` ∈ `state`, `history`, `records`, `flags` ;
- requête : mots (`\\w+`) en nombre de 16 au plus, chacun entre guillemets, reliés par `OR`
  (rappel d'abord : une note de mémoire qui ne contient qu'une partie des mots reste utile, et
  `bm25` classe en tête celles qui en contiennent le plus) ; aucune syntaxe FTS5 brute ; résultats
  triés par `bm25`, `MAX_CANDIDATS` au plus examinés ; seules les entrées `active` non expirées
  sont rendues (pas de fiche `stale`/`deprecated`/expirée, d'history annulée ou d'annulation) ;
- expiration : comme `empaqueter_contexte`, une fiche est expirée quand
  `aujourd_hui > verified_at + ttl_days` (`aujourd_hui` : `datetime.date` ou `AAAA-MM-JJ`, date
  locale du jour par défaut) ; elle est traitée comme `stale` sans réécriture (R9, R10) ;
- `max_tokens` : entier de 400 à 4000 (sinon `ValueError`, comme `empaqueter_contexte`) ; le texte
  entier (préambule, délimiteurs) tient dans `estimer_tokens(texte) <= max_tokens`, un bloc qui ne
  tient pas est sauté ; `texte` est `""` s'il n'y a aucun bloc ;
- chaque bloc (`trust` : `agent_state`, `curated`, `agent_history`) est cadré par
  `cadrage.cadrer_memoire` sous un nonce frais (`os.urandom(16).hex()`) tiré à chaque appel ;
- les flags (avec `inclure_flags`) figurent dans `resultats` mais jamais dans `texte` : le cadrage
  n'a pas d'identifiant pour eux et leur texte libre n'entre pas dans un contexte ;
- `omis` : compte par raison (`secret`, `invalide`, `lien` : fichiers refusés de la portée,
  indépendamment de la requête, un dossier `state/`, `history/`, `records/` ou `flags/` en lien
  compté quelle que soit la portée ; `stale`, `deprecated`, `expire`, `annulee`, `annulation` :
  correspondances de la requête non rendues ; `budget` ; `limite` : correspondances actives
  au-delà des `MAX_CANDIDATS` premières) ; les raisons à zéro sont absentes. Un contenu indexé est
  re-filtré par `est_secret_probable` à la lecture : suspect, il est omis (`secret`).

Base corrompue (`sqlite3.DatabaseError` pure), `user_version` différent de 1 ou colonnes de
`documents` différentes de `_COLONNES` (schéma antérieur à version égale) : suppression et
reconstruction ; suppression impossible (fichier ouvert sous Windows) : base `:memory:` pour
l'appel. Le verrou `stockage.verrou()` n'est pas pris : WAL et `busy_timeout` suffisent à l'index
et les fichiers sont lus tels quels (écritures atomiques).
"""

import json
import os
import random
import re
import sqlite3
import stat
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from pilotage import chemins
from pilotage.memoire import records
from pilotage.noyau import cadrage, ids, schemas
from pilotage.noyau import texte as noyau_texte
from pilotage.noyau.memoire import estimer_tokens
from pilotage.noyau.schemas.erreurs import ErreurValidation

VERSION = 1
MAX_MOTS = 16
MAX_CANDIDATS = 50
MAX_TOKENS_MIN = 400
MAX_TOKENS_MAX = 4000
MAX_TOKENS_DEFAUT = 1200
COUCHES = ("state", "history", "records", "flags")
_MOT = re.compile(r"\w+")
_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents(
    doc_id TEXT PRIMARY KEY, couche TEXT, scope TEXT, chemin TEXT, mtime_ns INT, taille INT,
    status TEXT, verified_at TEXT, trust TEXT, contenu TEXT, expire_apres TEXT);
CREATE INDEX IF NOT EXISTS documents_chemin ON documents(chemin);
CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
    doc_id UNINDEXED, titre, corps, tags, tokenize='unicode61 remove_diacritics 2');
"""
_COLONNES = frozenset({
    "doc_id", "couche", "scope", "chemin", "mtime_ns", "taille", "status", "verified_at", "trust",
    "contenu", "expire_apres",
})


class _Reconstruire(Exception):
    """Base d'une autre version : à supprimer et reconstruire."""


@dataclass
class _Fichier:
    couche: str
    scope: str
    chemin: str  # relatif à `memoire()`, séparateur `/`
    absolu: Path | None
    mtime_ns: int
    taille: int
    lien: bool = False


@dataclass
class _Doc:
    doc_id: str
    scope: str
    status: str
    verified_at: str
    trust: str
    titre: str = ""
    corps: str = ""
    tags: str = ""
    expire_apres: str = "9999-12-31"  # dernier jour de validité (fiches seulement)


# --- Connexion ------------------------------------------------------------------------------


def _passer_en_wal(conn: sqlite3.Connection) -> None:
    """`PRAGMA journal_mode=WAL` avec nouvelles tentatives bornées.

    Le changement de mode prend un verrou exclusif que le gestionnaire d'occupation de SQLite ne
    patiente pas toujours (accès concurrents à la création de la base) : `database is locked`
    remonte alors tout de suite. On réessaie jusqu'à ~10 s, puis l'erreur remonte.
    """
    fin = time.monotonic() + 10.0
    while True:
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            return
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc) or time.monotonic() >= fin:
                raise
            time.sleep(0.02 + random.random() * 0.05)


DELAI_VERROU_MS = 5000  # attente d'un verrou SQLite ; abaissée par les tests


def _ouvrir(cible: str | Path) -> sqlite3.Connection:
    if cible != ":memory:":
        Path(cible).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(cible), timeout=DELAI_VERROU_MS / 1000, isolation_level=None)
    try:
        conn.execute(f"PRAGMA busy_timeout={DELAI_VERROU_MS}")
        _passer_en_wal(conn)
        conn.execute("PRAGMA synchronous=NORMAL")
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            conn.execute("BEGIN IMMEDIATE")
            try:
                version = conn.execute("PRAGMA user_version").fetchone()[0]
                if version == 0:
                    existe = conn.execute(
                        "SELECT 1 FROM sqlite_master WHERE name='documents'"
                    ).fetchone()
                    if existe:
                        raise _Reconstruire
                    for instruction in _SCHEMA.split(";"):
                        if instruction.strip():
                            conn.execute(instruction)
                    conn.execute(f"PRAGMA user_version={VERSION}")
                    version = VERSION
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        if version != VERSION:
            raise _Reconstruire
        colonnes = {ligne[1] for ligne in conn.execute("PRAGMA table_info(documents)")}
        if colonnes != _COLONNES:  # schéma d'un état antérieur à version égale
            raise _Reconstruire
    except BaseException:
        conn.close()
        raise
    return conn


def _supprimer_index(chemin: Path) -> bool:
    """Supprime la base et ses fichiers WAL ; faux si l'un d'eux est tenu ouvert."""
    ok = True
    for suffixe in ("", "-wal", "-shm"):
        try:
            Path(f"{chemin}{suffixe}").unlink()
        except FileNotFoundError:
            pass
        except OSError:
            ok = False
    return ok


def _executer[T](operation: Callable[[sqlite3.Connection], T]) -> T:
    """Exécute `operation` sur l'index ; reconstruit une base corrompue ou d'une autre version."""
    chemin = chemins.index_memoire()
    cible: str | Path = chemin
    for essai in range(3):
        conn = None
        try:
            conn = _ouvrir(cible)
            return operation(conn)
        except (sqlite3.DatabaseError, _Reconstruire) as exc:
            if isinstance(exc, sqlite3.DatabaseError) and type(exc) is not sqlite3.DatabaseError:
                raise  # verrou, disque plein… : pas une corruption
            if cible == ":memory:" or essai == 2:
                raise
            if conn is not None:
                conn.close()
                conn = None
            if not _supprimer_index(chemin):
                cible = ":memory:"
        finally:
            if conn is not None:
                conn.close()
    raise AssertionError("inatteignable")  # pragma: no cover


# --- Énumération et lecture des fichiers ---------------------------------------------------


def _signature(chemin: Path) -> tuple[int, int, bool] | None:
    try:
        etat = os.lstat(chemin)
    except OSError:
        return None
    if stat.S_ISLNK(etat.st_mode):
        return 0, 0, True
    if not stat.S_ISREG(etat.st_mode):
        return None
    return etat.st_mtime_ns, etat.st_size, False


def _lister_dossier(
    couche: str, relatif: str, scope: str, suffixe: str, trouves: dict[str, _Fichier]
) -> None:
    racine = chemins.resolu_normalise(chemins.memoire())
    segments = relatif.split("/")
    if not os.path.lexists(racine.joinpath(*segments)):
        return
    dossier = records.chemin_sur(*segments)
    if dossier is None:  # lien ou jonction : le dossier entier est omis
        trouves[relatif] = _Fichier(couche, scope, relatif, None, 0, 0, lien=True)
        return
    try:
        noms = sorted(os.listdir(dossier))
    except OSError:
        return
    for nom in noms:
        if not nom.endswith(suffixe):
            continue
        signature = _signature(dossier / nom)
        if signature is None:
            continue
        propre = scope
        if couche in ("state", "history"):
            propre = nom[: -len(suffixe)]
            try:
                ids.valider_cle_projet(propre)
            except ids.ErreurId:
                continue
        elif couche == "records":
            try:
                ids.valider_slug(nom[: -len(suffixe)])
            except ids.ErreurId:
                continue
        rel = f"{relatif}/{nom}"
        trouves[rel] = _Fichier(couche, propre, rel, dossier / nom, *signature)


def _enumerer(inclure_flags: bool) -> dict[str, _Fichier]:
    trouves: dict[str, _Fichier] = {}
    _lister_dossier("state", "state", "", ".json", trouves)
    _lister_dossier("history", "history", "", ".jsonl", trouves)
    racine = chemins.resolu_normalise(chemins.memoire())
    dossier_records = racine / "records"
    if os.path.lexists(dossier_records):
        if records.chemin_sur("records") is None:
            trouves["records"] = _Fichier("records", "", "records", None, 0, 0, lien=True)
        else:
            try:
                scopes = sorted(os.listdir(dossier_records))
            except OSError:
                scopes = []
            for scope in scopes:
                try:
                    ids.valider_cle_projet(scope)
                except ids.ErreurId:
                    continue
                _lister_dossier("records", f"records/{scope}", scope, ".md", trouves)
    if inclure_flags:
        _lister_dossier("flags", "flags", "", ".json", trouves)
    return trouves


def _raison(texte: str) -> str:
    return "secret" if noyau_texte.est_secret_probable(texte) else "invalide"


def _omis(fichier: _Fichier, raison: str, suite: str = "") -> _Doc:
    return _Doc(f"omis/{fichier.chemin}{suite}", fichier.scope, f"omis:{raison}", "", "")


def _lire_json(fichier: _Fichier, nom: str) -> tuple[dict | None, str]:
    """`(objet validé, "")` ou `(None, raison)` ; `OSError` si le fichier est illisible."""
    donnees = fichier.absolu.read_bytes()  # type: ignore[union-attr]
    try:
        texte = donnees.decode("utf-8")
        objet = json.loads(texte)
        schemas.valider(nom, objet)
    except UnicodeDecodeError:
        return None, "invalide"
    except (ValueError, RecursionError):
        return None, _raison(donnees.decode("utf-8", errors="replace"))
    return objet, ""


def _docs_state(fichier: _Fichier) -> list[_Doc]:
    objet, raison = _lire_json(fichier, "memoire_state")
    if objet is not None and objet["projet"] != fichier.scope:
        objet, raison = None, "invalide"
    if objet is None:
        return [_omis(fichier, raison)]
    corps = [objet["prochaine_action"], objet.get("branche") or ""]
    for cle in ("blocages", "fichiers_touches", "sources_explorees"):
        corps += list(objet.get(cle) or [])
    corps += [r["ref"] for r in objet.get("refs") or []]
    doc = _Doc(
        f"state/{objet['projet']}", objet["projet"], "active", objet["maj"], "agent_state",
        objet["tache"], "\n".join(c for c in corps if c),
    )
    return [doc]


def _docs_history(fichier: _Fichier) -> list[_Doc]:
    donnees = fichier.absolu.read_bytes()  # type: ignore[union-attr]
    valides: list[dict] = []
    docs: list[_Doc] = []
    for rang, brut in enumerate(donnees.split(b"\n")):
        if not brut.strip():
            continue
        try:
            objet = json.loads(brut.decode("utf-8"))
            schemas.valider("memoire_history", objet)
            if objet["projet"] != fichier.scope:
                raise ErreurValidation("projet")
        except UnicodeDecodeError:
            docs.append(_omis(fichier, "invalide", f"#{rang}"))
        except (ValueError, RecursionError):
            docs.append(_omis(fichier, _raison(brut.decode("utf-8", "replace")), f"#{rang}"))
        else:
            valides.append(objet)
    annulees = {e["annule"] for e in valides if e.get("annule")}
    for e in valides:
        status = "annulation" if e.get("annule") else "annulee" if e["id"] in annulees else "active"
        corps = "\n".join(t for t in (e["resume"], e.get("raison") or "") if t)
        docs.append(_Doc(
            f"history/{e['id']}", e["projet"], status, e["date"], "agent_history", e["titre"],
            corps,
        ))
    return docs


def _docs_record(fichier: _Fichier) -> list[_Doc]:
    slug = fichier.chemin.rsplit("/", 1)[1][: -len(".md")]
    absolu: Path = fichier.absolu  # type: ignore[assignment]
    record, raison = records.lire_fiche(absolu, fichier.scope, slug)
    if record is None:
        return [_omis(fichier, raison)]
    try:
        verifie = date.fromisoformat(record["verified_at"])
        expire_apres = (verifie + timedelta(days=record["ttl_days"])).isoformat()
    except OverflowError:  # au-delà de 9999-12-31 : jamais expirée
        expire_apres = "9999-12-31"
    return [_Doc(
        f"records/{record['id']}", record["scope"], record["status"], record["verified_at"],
        "curated", record["titre"], record["corps"], " ".join(record.get("tags") or []),
        expire_apres,
    )]


def _docs_flag(fichier: _Fichier) -> list[_Doc]:
    objet, raison = _lire_json(fichier, "memoire_flag")
    if objet is not None and f"{objet['id']}.json" != fichier.chemin.rsplit("/", 1)[1]:
        objet, raison = None, "invalide"
    if objet is None:
        return [_omis(fichier, raison)]
    return [_Doc(
        f"flags/{objet['id']}", objet["projet"], "active", objet["date"], "agent_flag",
        objet["kind"], objet["detail"],
    )]


_LECTEURS = {
    "state": _docs_state, "history": _docs_history, "records": _docs_record, "flags": _docs_flag,
}


def _docs_de(fichier: _Fichier) -> list[_Doc] | None:
    """Documents d'un fichier ; `None` si le fichier est illisible (réessayé plus tard)."""
    if fichier.lien:
        return [_omis(fichier, "lien")]
    try:
        docs = _LECTEURS[fichier.couche](fichier)
    except OSError:
        return None
    for doc in docs:
        if not doc.status.startswith("omis:") and noyau_texte.est_secret_probable(
            "\n".join((doc.titre, doc.corps, doc.tags))
        ):
            doc.status, doc.titre, doc.corps, doc.tags = "omis:secret", "", "", ""
            doc.doc_id = f"omis/{fichier.chemin}#{doc.doc_id}"
    return docs


# --- Réindexation ---------------------------------------------------------------------------


def _supprimer_chemin(conn: sqlite3.Connection, chemin: str) -> None:
    conn.execute(
        "DELETE FROM documents_fts WHERE rowid IN (SELECT rowid FROM documents WHERE chemin=?)",
        (chemin,),
    )
    conn.execute("DELETE FROM documents WHERE chemin=?", (chemin,))


def _inserer(conn: sqlite3.Connection, fichier: _Fichier, doc: _Doc) -> bool:
    couche = fichier.couche
    contenu = "\n".join((doc.titre, doc.corps, doc.tags))
    curseur = conn.execute(
        "INSERT OR IGNORE INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (doc.doc_id, couche, doc.scope, fichier.chemin, fichier.mtime_ns, fichier.taille,
         doc.status, doc.verified_at, doc.trust, contenu, doc.expire_apres),
    )
    if curseur.rowcount == 0:
        return False
    if not doc.status.startswith("omis:"):
        conn.execute(
            "INSERT INTO documents_fts(rowid, doc_id, titre, corps, tags) VALUES (?,?,?,?,?)",
            (curseur.lastrowid, doc.doc_id, doc.titre, doc.corps, doc.tags),
        )
    return True


def _reindexer(conn: sqlite3.Connection, inclure_flags: bool) -> dict:
    compteurs = dict.fromkeys(
        ("ajoutes", "modifies", "supprimes", "inchanges", "illisibles", "doublons"), 0
    )
    trouves = _enumerer(inclure_flags)
    couches = {"state", "history", "records"} | ({"flags"} if inclure_flags else set())
    conn.execute("BEGIN IMMEDIATE")
    try:
        connus = {
            ligne[0]: (ligne[1], ligne[2], ligne[3])
            for ligne in conn.execute(
                "SELECT chemin, mtime_ns, taille, couche FROM documents GROUP BY chemin"
            )
        }
        for chemin, (_m, _t, couche) in connus.items():
            if couche in couches and chemin not in trouves:
                _supprimer_chemin(conn, chemin)
                compteurs["supprimes"] += 1
        for chemin, fichier in trouves.items():
            ancien = connus.get(chemin)
            if ancien is not None and ancien[:2] == (fichier.mtime_ns, fichier.taille):
                compteurs["inchanges"] += 1
                continue
            docs = _docs_de(fichier)
            if docs is None:
                compteurs["illisibles"] += 1
                continue
            if ancien is not None:
                _supprimer_chemin(conn, chemin)
            compteurs["modifies" if ancien is not None else "ajoutes"] += 1
            for doc in docs:
                if not _inserer(conn, fichier, doc):
                    compteurs["doublons"] += 1
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    return compteurs


def reindexer(inclure_flags: bool = False) -> dict:
    """Réindexation incrémentale ; rend les compteurs (voir le docstring du module)."""
    return _executer(lambda conn: _reindexer(conn, inclure_flags))


# --- Recherche ------------------------------------------------------------------------------


def _requete_fts(requete: str) -> str:
    mots = _MOT.findall(requete)[:MAX_MOTS]
    return " OR ".join(f'"{mot}"' for mot in mots)


def _jour(valeur: object) -> str:
    """Date du jour en `AAAA-MM-JJ` (comparable aux `expire_apres` indexés)."""
    if valeur is None:
        return date.today().isoformat()
    if isinstance(valeur, datetime):
        return valeur.date().isoformat()
    if isinstance(valeur, date):
        return valeur.isoformat()
    if isinstance(valeur, str):
        return date.fromisoformat(valeur).isoformat()
    raise TypeError("aujourd_hui : datetime.date ou chaîne AAAA-MM-JJ attendue")


def _valider_max_tokens(max_tokens: object) -> int:
    if type(max_tokens) is not int or not MAX_TOKENS_MIN <= max_tokens <= MAX_TOKENS_MAX:
        raise ValueError(f"max_tokens : entier de {MAX_TOKENS_MIN} à {MAX_TOKENS_MAX} attendu")
    return max_tokens


def _portee(
    projet: str | None, toutes_cles: bool, couche: str | None, inclure_flags: bool,
    sans_scope: bool = False,
) -> tuple[str, list[str]]:
    """Clause SQL de portée ; `sans_scope` y ajoute les dossiers entiers en lien (scope `""`)."""
    clauses: list[str] = []
    params: list[str] = []
    if not toutes_cles:
        scopes = [ids.CLE_GLOBALE]
        if projet is not None:
            scopes.insert(0, ids.valider_cle_projet(projet))
        clause = f"d.scope IN ({','.join('?' * len(scopes))})"
        clauses.append(
            f"({clause} OR (d.scope = '' AND d.status = 'omis:lien'))" if sans_scope else clause
        )
        params += scopes
    if couche is not None:
        if couche not in COUCHES:
            raise ValueError(f"couche : {', '.join(COUCHES)} attendu")
        if couche == "flags" and not inclure_flags:
            raise ValueError("couche flags : inclure_flags=True requis")
        clauses.append("d.couche = ?")
        params.append(couche)
    elif not inclure_flags:
        clauses.append("d.couche != 'flags'")
    return "".join(f" AND {c}" for c in clauses), params


def _chercher(
    conn: sqlite3.Connection, requete: str, portees: tuple[tuple[str, list[str]], ...],
    max_tokens: int, nonce: str, jour: str,
) -> dict:
    (portee, params), (portee_omis, params_omis) = portees
    omis: dict[str, int] = {}

    def compter(raison: str, n: int = 1) -> None:
        if n:
            omis[raison] = omis.get(raison, 0) + n

    for raison, n in conn.execute(
        f"SELECT d.status, count(*) FROM documents d WHERE d.status LIKE 'omis:%'{portee_omis} "
        "GROUP BY d.status",
        params_omis,
    ):
        compter(raison.removeprefix("omis:"), n)
    fts = _requete_fts(requete)
    blocs: list[tuple[str, str, str]] = []
    resultats: list[dict] = []
    if fts:
        for statut, n in conn.execute(
            "SELECT CASE WHEN d.status = 'active' THEN 'expire' ELSE d.status END, count(*) "
            "FROM documents_fts JOIN documents d ON d.rowid = documents_fts.rowid "
            "WHERE documents_fts MATCH ? AND (d.status != 'active' OR d.expire_apres < ?) "
            f"AND d.status NOT LIKE 'omis:%'{portee} GROUP BY 1",
            [fts, jour, *params],
        ):
            compter(statut, n)
        actives = (
            "FROM documents_fts JOIN documents d ON d.rowid = documents_fts.rowid "
            f"WHERE documents_fts MATCH ? AND d.status = 'active' AND d.expire_apres >= ?{portee} "
        )
        total = conn.execute(f"SELECT count(*) {actives}", [fts, jour, *params]).fetchone()[0]
        compter("limite", max(0, total - MAX_CANDIDATS))
        lignes = conn.execute(
            "SELECT d.doc_id, d.couche, d.scope, d.trust, d.contenu, documents_fts.titre, "
            f"snippet(documents_fts, -1, '', '', '…', 32), bm25(documents_fts) {actives}"
            "ORDER BY bm25(documents_fts), d.doc_id LIMIT ?",
            [fts, jour, *params, MAX_CANDIDATS],
        ).fetchall()
        for doc_id, couche, scope, trust, contenu, titre, extrait, rang in lignes:
            if noyau_texte.est_secret_probable(contenu):
                compter("secret")
                continue
            resultat = {"doc_id": doc_id, "couche": couche, "scope": scope, "score": -rang}
            if couche == "flags":
                resultats.append(resultat)
                continue
            texte = f"Titre : {titre}" + (f"\n{extrait}" if extrait.strip() else "")
            essai = [*blocs, (doc_id, trust, texte)]
            try:
                rendu = cadrage.cadrer_memoire(essai, nonce)
            except ids.ErreurId:
                compter("invalide")
                continue
            if estimer_tokens(rendu) > max_tokens:
                compter("budget")
                continue
            blocs = essai
            resultats.append(resultat)
    texte = cadrage.cadrer_memoire(blocs, nonce) if blocs else ""
    return {
        "texte": texte,
        "tokens_estimes": estimer_tokens(texte),
        "resultats": resultats,
        "omis": omis,
    }


def chercher(
    requete: str,
    *,
    projet: str | None,
    toutes_cles: bool = False,
    couche: str | None = None,
    inclure_flags: bool = False,
    max_tokens: int = MAX_TOKENS_DEFAUT,
    aujourd_hui: date | str | None = None,
) -> dict:
    """Réindexe puis cherche `requete` ; résultat décrit dans le docstring du module.

    `ValueError` (`ErreurId` comprise) pour un `projet`, une `couche`, un `max_tokens` ou une date
    refusés, `TypeError` si `requete` n'est pas une chaîne ou `aujourd_hui` d'un autre type.
    """
    if not isinstance(requete, str):
        raise TypeError("requete : chaîne attendue")
    max_tokens = _valider_max_tokens(max_tokens)
    jour = _jour(aujourd_hui)
    portees = (
        _portee(projet, toutes_cles, couche, inclure_flags),
        _portee(projet, toutes_cles, couche, inclure_flags, sans_scope=True),
    )
    nonce = os.urandom(16).hex()

    def operation(conn: sqlite3.Connection) -> dict:
        _reindexer(conn, inclure_flags)
        return _chercher(conn, requete, portees, max_tokens, nonce, jour)

    return _executer(operation)
