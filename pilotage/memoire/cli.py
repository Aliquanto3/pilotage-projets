"""`lancer.py memoire init|context|search|state|history|flag|sync` (P1.6) : CLI de la mémoire.

Chaque sous-commande appelle `memoire.api` (ou `sync_git.synchroniser`) et affiche son résultat :
texte lisible, ou JSON sur stdout avec `--json` (`context`, `search`). Codes de sortie : 0 succès ;
1 refus métier, mémoire indisponible ou conflit de synchronisation ; 2 argument invalide. Les
erreurs attendues tiennent en une ligne sur stderr, sans trace Python ni sortie git brute, et
jamais la valeur refusée (elle peut porter un secret). Une mutation refusée n'écrit rien.
`--agent` est obligatoire ici (facultatif côté API). Une preuve s'écrit `type:ref` (`commit:abc123`,
`fichier:pilotage/x.py#L3`, `url:https://...`).
"""

import argparse
import json
import sys

from pilotage import chemins
from pilotage.memoire import api, stockage, sync_git
from pilotage.noyau import ids

_ERREURS_SYNC = (sync_git.ErreurSync, chemins.ErreurConfiguration, stockage.ErreurStockage,
                 OSError)


def _preuve_cli(texte: str) -> dict:
    type_, deux_points, ref = texte.partition(":")
    if not deux_points or not type_ or not ref:
        raise argparse.ArgumentTypeError("preuve attendue sous la forme type:ref")
    return {"type": type_, "ref": ref}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lancer.py memoire", description="Mémoire des agents (state, history, flags)."
    )
    sous = parser.add_subparsers(dest="action", required=True)

    sous.add_parser("init", help="crée les dossiers de la mémoire et son .gitattributes")

    p = sous.add_parser("context", help="contexte borné d'un projet")
    p.add_argument("projet")
    p.add_argument("--max-tokens", type=int, default=api.MAX_TOKENS_CONTEXT_PACK)
    p.add_argument("--json", action="store_true", dest="en_json")

    p = sous.add_parser("search", help="recherche plein texte")
    p.add_argument("requete")
    p.add_argument("--projet")
    p.add_argument("--toutes-cles", action="store_true", help="tous les scopes (défaut : projet)")
    p.add_argument("--couche", choices=["state", "history", "records", "flags"])
    p.add_argument(
        "--inclure-flags", action="store_true",
        help="ajoute les flags aux résultats (jamais au texte cadré)",
    )
    p.add_argument("--max-tokens", type=int, default=api.MAX_TOKENS_SEARCH)
    p.add_argument("--json", action="store_true", dest="en_json")

    p = sous.add_parser("state", help="remplace l'état courant d'un projet")
    p.add_argument("projet")
    p.add_argument("--agent", required=True)
    p.add_argument("--tache", required=True)
    p.add_argument("--prochaine-action", required=True)
    p.add_argument("--branche")
    p.add_argument("--blocage", action="append", dest="blocages")
    p.add_argument("--fichier", action="append", dest="fichiers")
    p.add_argument("--source", action="append", dest="sources")
    p.add_argument("--ref", action="append", dest="refs", type=_preuve_cli)

    p = sous.add_parser("history", help="ajoute une entrée à l'historique d'un projet")
    p.add_argument("projet")
    p.add_argument("--agent", required=True)
    p.add_argument("--type", required=True, dest="type_")
    p.add_argument("--titre", required=True)
    p.add_argument("--resume", required=True)
    p.add_argument("--evidence", action="append", required=True, type=_preuve_cli)
    p.add_argument("--raison")
    p.add_argument("--annule")

    p = sous.add_parser("flag", help="signale un manque, une péremption, un piège…")
    p.add_argument("projet")
    p.add_argument("--agent", required=True)
    p.add_argument("--kind", required=True)
    p.add_argument("--detail", required=True)
    p.add_argument("--evidence", action="append", required=True, type=_preuve_cli)
    p.add_argument("--cible", help="<scope>/<slug> d'un record existant")

    p = sous.add_parser("sync", help="synchronise la mémoire avec le dépôt privé")
    p.add_argument("--pull-seul", action="store_true")
    return parser


def _imprimer_json(objet: dict) -> None:
    print(json.dumps(objet, ensure_ascii=False, indent=2))


def _omis(omis: dict) -> str:
    return ", ".join(f"{raison} : {n}" for raison, n in omis.items())


def _lecture(resultat: dict, en_json: bool) -> None:
    if en_json:
        _imprimer_json(resultat)
        return
    if resultat["texte"]:
        print(resultat["texte"])
    suffixe = f" ; omis ({_omis(resultat['omis'])})" if resultat["omis"] else ""
    print(f"[{resultat['tokens_estimes']} tokens estimés{suffixe}]", file=sys.stderr)


def _executer(ns: argparse.Namespace) -> int:
    match ns.action:
        case "init":
            crees = api.initialiser()
            sync_git.initialiser_depot()  # ici, pas dans `api` : le serveur MCP reste sans git
            print(
                "Mémoire initialisée : " + ", ".join(f"{d}/" for d in crees)
                + f", {sync_git.GITATTRIBUTES}."
            )
        case "context":
            _lecture(api.context_pack(ns.projet, max_tokens=ns.max_tokens), ns.en_json)
        case "search":
            _lecture(
                api.search(
                    ns.requete, projet=ns.projet, toutes_cles=ns.toutes_cles, couche=ns.couche,
                    inclure_flags=ns.inclure_flags, max_tokens=ns.max_tokens,
                ),
                ns.en_json,
            )
        case "state":
            resultat = api.state_update(
                ns.projet, agent=ns.agent, tache=ns.tache, prochaine_action=ns.prochaine_action,
                branche=ns.branche, blocages=ns.blocages, fichiers_touches=ns.fichiers,
                sources_explorees=ns.sources, refs=ns.refs,
            )
            print(f"State écrit : {resultat['projet']}.")
        case "history":
            resultat = api.history_append(
                ns.projet, agent=ns.agent, type=ns.type_, titre=ns.titre, resume=ns.resume,
                evidence=ns.evidence, raison=ns.raison, annule=ns.annule,
            )
            print(f"History ajoutée : {resultat['id']} ({resultat['projet']}).")
        case "flag":
            resultat = api.flag(
                ns.projet, agent=ns.agent, kind=ns.kind, detail=ns.detail, evidence=ns.evidence,
                cible=ns.cible,
            )
            print(f"Flag créé : {resultat['id']} ({resultat['projet']}).")
        case "sync":
            print(sync_git.synchroniser(pull_seul=ns.pull_seul).message)
    return 0


def _sortie_utf8() -> None:
    """Stdout redirigé sous Windows : cp1252 par défaut ; le JSON et les textes partent en UTF-8."""
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    except (AttributeError, ValueError, OSError):
        pass


def main(arguments: list[str]) -> int:
    _sortie_utf8()
    try:
        ns = _parser().parse_args(arguments)
    except SystemExit as sortie:
        return int(sortie.code) if isinstance(sortie.code, int) else 2
    try:
        return _executer(ns)
    except api.ArgumentInvalide as exc:
        print(f"memoire : argument invalide : {exc}", file=sys.stderr)
        return 2
    except api.ErreurMemoire as exc:
        print(f"memoire : {exc}", file=sys.stderr)
        return 1
    except _ERREURS_SYNC as exc:
        if ns.action not in ("init", "sync"):
            raise
        if isinstance(exc, OSError):
            detail = f"erreur disque : {type(exc).__name__}"
        elif isinstance(exc, chemins.ErreurConfiguration):
            detail = stockage.message_configuration(exc)
        else:
            detail = str(exc)
        print(f"memoire {ns.action} : {detail}", file=sys.stderr)  # jamais de chemin brut
        return 1
    except ids.ErreurId as exc:  # filet : jamais de trace sur une entrée refusée
        print(f"memoire : argument invalide : {exc}", file=sys.stderr)
        return 2

