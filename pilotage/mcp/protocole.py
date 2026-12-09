"""JSON-RPC 2.0 et cycle MCP du serveur `lancer.py mcp` (P1.7), transport `stdio`.

Une requête JSON par ligne (UTF-8 strict, `TAILLE_MAX` octets au plus, `\\r` final retiré), une
réponse par ligne (`json.dumps(ensure_ascii=True)` + `\\n`). Rien d'autre n'est écrit sur la
sortie ; une erreur interne n'est journalisée que par son type (`journaliser(nom_du_type)`).

Méthodes : `initialize` (version de protocole renvoyée à l'identique si connue, sinon
`VERSION_PAR_DEFAUT` ; `clientInfo.name` mémorisé pour le défaut de `agent`), `ping` (`{}`),
`tools/list` (`cursor` ignoré, pas de `nextCursor`), `tools/call` (voir `outils`). Toute
notification valide (message sans `id`) est sans réponse et sans effet, même si sa méthode est une
requête : une écriture ne se fait jamais sans réponse. Un message sans `id` mais invalide
(`jsonrpc`, `method` ou `params` hors forme) n'est pas une notification : il reçoit `-32600` à
`id: null`, comme dans les exemples de la spécification JSON-RPC 2.0. Un message de réponse
d'un client (`result` ou `error`, sans `method`) est ignoré. L'ordre d'appel
(`initialize` d'abord) n'est pas exigé : un client qui l'omet reçoit `agent` = `autre`.

Erreurs : `-32700` JSON ou UTF-8 invalide (à `id: null`) ; `-32600` objet non JSON-RPC, `jsonrpc`
autre que `"2.0"`, `method` non chaîne, `id` ni chaîne ni entier (dont `null`), `params` non
objet (`null` vaut `{}`), lot vide, `initialize` dans un lot, message de plus de `TAILLE_MAX`
octets ; `-32601` méthode inconnue ; `-32602` outil inconnu ou `arguments` non objet (D-P1-3,
`null` vaut `{}`) ; `-32603` exception inattendue hors outil.
Un refus métier est un résultat `isError: true`.
Lots (D-P1-2) : un tableau de messages ; réponses aux seules requêtes, dans l'ordre ; aucune
sortie si le lot ne contient que des notifications.
"""

import json
from collections.abc import Callable
from typing import BinaryIO

from pilotage.mcp import outils

VERSIONS_PROTOCOLE = ("2024-11-05", "2025-03-26", "2025-06-18")
VERSION_PAR_DEFAUT = "2025-03-26"
NOM_SERVEUR = "pilotage-projets"
TAILLE_MAX = 256 * 1024  # octets par message, `\r` éventuel compris, `\n` final exclu

ERREUR_ANALYSE = -32700
REQUETE_INVALIDE = -32600
METHODE_INCONNUE = -32601
PARAMETRES_INVALIDES = -32602
ERREUR_INTERNE = -32603


def _sans_journal(_type: str) -> None:
    return None


def _id_valide(valeur: object) -> bool:
    return isinstance(valeur, str) or (isinstance(valeur, int) and not isinstance(valeur, bool))


def _erreur(id_: object, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


def _resultat(id_: object, resultat: dict) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "result": resultat}


def _refuser_constante(_nom: str) -> None:
    raise ValueError("NaN et Infinity refusés")


def serialiser(message: dict | list) -> bytes:
    """Une ligne JSON ASCII terminée par `\\n`."""
    return (json.dumps(message, ensure_ascii=True, separators=(",", ":")) + "\n").encode("ascii")


class Session:
    """État d'une connexion : nom du client et version du serveur."""

    def __init__(self, version_serveur: str, journaliser: Callable[[str], None] | None = None):
        self.version_serveur = version_serveur
        self.nom_client: str | None = None
        self._journaliser = journaliser or _sans_journal

    # --- lignes ---------------------------------------------------------------------------

    def traiter_ligne(self, ligne: bytes) -> bytes | None:
        """Une ligne lue (sans `\\n`) : ligne de réponse, ou `None` (notification, ligne vide)."""
        if ligne.endswith(b"\r"):
            ligne = ligne[:-1]
        if not ligne.strip(b" \t"):
            return None
        try:
            message = json.loads(ligne.decode("utf-8"), parse_constant=_refuser_constante)
        except (UnicodeDecodeError, ValueError, RecursionError):
            return serialiser(
                _erreur(None, ERREUR_ANALYSE, "Erreur d'analyse : JSON UTF-8 invalide")
            )
        reponse = self.traiter_message(message)
        if reponse is None:
            return None
        try:
            return serialiser(reponse)
        except (TypeError, ValueError, RecursionError) as exc:
            self._journaliser(type(exc).__name__)
            id_ = reponse.get("id") if isinstance(reponse, dict) else None
            return serialiser(_erreur(id_, ERREUR_INTERNE, "Erreur interne"))

    def trop_gros(self) -> bytes:
        message = f"Requête invalide : message de plus de {TAILLE_MAX} octets"
        return serialiser(_erreur(None, REQUETE_INVALIDE, message))

    # --- messages -------------------------------------------------------------------------

    def traiter_message(self, message: object) -> dict | list | None:
        """Message JSON décodé (objet ou lot) : réponse JSON-RPC, ou `None` si aucune n'est due."""
        if isinstance(message, list):
            if not message:
                return _erreur(None, REQUETE_INVALIDE, "Requête invalide : lot vide")
            reponses = [self._traiter_un(m, dans_lot=True) for m in message]
            reponses = [r for r in reponses if r is not None]
            return reponses or None
        return self._traiter_un(message, dans_lot=False)

    def _traiter_un(self, message: object, *, dans_lot: bool) -> dict | None:
        if not isinstance(message, dict):
            return _erreur(None, REQUETE_INVALIDE, "Requête invalide : objet JSON-RPC attendu")
        a_id = "id" in message
        id_ = message.get("id")
        id_reponse = id_ if a_id and _id_valide(id_) else None
        if "method" not in message and a_id and ("result" in message or "error" in message):
            return None  # réponse d'un client : le serveur n'envoie aucune requête
        if message.get("jsonrpc") != "2.0":
            return _erreur(id_reponse, REQUETE_INVALIDE, 'Requête invalide : jsonrpc "2.0" attendu')
        methode = message.get("method")
        if not isinstance(methode, str):
            return _erreur(id_reponse, REQUETE_INVALIDE, "Requête invalide : method attendue")
        if a_id and not _id_valide(id_):
            return _erreur(None, REQUETE_INVALIDE, "Requête invalide : id chaîne ou entier attendu")
        params = message.get("params")
        if params is None:  # absent ou `null` : `{}` (comme `arguments` de `tools/call`)
            params = {}
        if not isinstance(params, dict):
            return _erreur(id_reponse, REQUETE_INVALIDE, "Requête invalide : params objet attendu")
        if not a_id:
            return None  # notification : sans réponse ni effet
        if methode == "initialize" and dans_lot:
            return _erreur(id_, REQUETE_INVALIDE, "Requête invalide : initialize hors lot")
        try:
            return self._executer(id_, methode, params)
        except Exception as exc:  # noqa: BLE001 - le serveur continue, le client reçoit -32603
            self._journaliser(type(exc).__name__)
            return _erreur(id_, ERREUR_INTERNE, "Erreur interne")

    def _executer(self, id_: object, methode: str, params: dict) -> dict:
        if methode == "initialize":
            return _resultat(id_, self._initialiser(params))
        if methode == "ping":
            return _resultat(id_, {})
        if methode == "tools/list":
            return _resultat(id_, {"tools": outils.definitions()})
        if methode == "tools/call":
            nom = params.get("name")
            if not isinstance(nom, str) or nom not in outils.NOMS:
                return _erreur(id_, PARAMETRES_INVALIDES, "Paramètres invalides : outil inconnu")
            arguments = params.get("arguments")
            if arguments is None:
                arguments = {}
            if not isinstance(arguments, dict):
                return _erreur(
                    id_, PARAMETRES_INVALIDES, "Paramètres invalides : arguments objet attendu"
                )
            agent = outils.agent_du_client(self.nom_client)
            return _resultat(id_, outils.appeler(nom, arguments, agent, self._journaliser))
        return _erreur(id_, METHODE_INCONNUE, "Méthode inconnue")

    def _initialiser(self, params: dict) -> dict:
        demandee = params.get("protocolVersion")
        version = demandee if demandee in VERSIONS_PROTOCOLE else VERSION_PAR_DEFAUT
        info = params.get("clientInfo")
        nom = info.get("name") if isinstance(info, dict) else None
        self.nom_client = nom if isinstance(nom, str) else None
        return {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": NOM_SERVEUR, "version": self.version_serveur},
        }


def _purger(entree: BinaryIO) -> None:
    """Consomme la fin d'une ligne trop longue, jusqu'au saut de ligne ou à la fin du flux."""
    while True:
        morceau = entree.readline(TAILLE_MAX + 1)
        if not morceau or morceau.endswith(b"\n"):
            return


def _ecrire(sortie: BinaryIO, reponse: bytes) -> bool:
    """Écrit et vide ; `False` si la sortie est fermée (tube rompu, `EINVAL` sous Windows)."""
    try:
        sortie.write(reponse)
        sortie.flush()
    except (OSError, ValueError):  # ValueError : écriture sur un fichier fermé
        return False
    return True


def servir(entree: BinaryIO, sortie: BinaryIO, session: Session) -> int:
    """Boucle ligne à ligne jusqu'à la fin de `entree` (code 0) ou une sortie fermée (code 0)."""
    while True:
        try:
            ligne = entree.readline(TAILLE_MAX + 1)
            if not ligne:
                return 0
            if ligne.endswith(b"\n"):
                reponse = session.traiter_ligne(ligne[:-1])
            elif len(ligne) > TAILLE_MAX:
                _purger(entree)
                reponse = session.trop_gros()
            else:  # dernière ligne sans saut de ligne
                reponse = session.traiter_ligne(ligne)
        except (BrokenPipeError, ConnectionResetError):
            return 0
        if reponse is not None and not _ecrire(sortie, reponse):
            return 0
