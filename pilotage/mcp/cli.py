"""`lancer.py mcp` : serveur MCP de la mémoire sur `stdio` (P1.7, contrat C1).

Lancement par un client MCP (D-P1-6) :
`uv run --directory <dépôt> --group outils --no-dev python lancer.py mcp`.
Lit `sys.stdin.buffer`, écrit `sys.stdout.buffer` (voir `protocole`) ; pendant le service,
`sys.stdout` pointe sur `sys.stderr` : un `print` égaré ne peut pas corrompre le flux JSON-RPC.
Les erreurs internes sont journalisées par leur type seul dans `chemins.journal_mcp(AAAA-MM)`.
Fin de l'entrée : code 0.
"""

import argparse
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

from pilotage import chemins
from pilotage.mcp import protocole

# Fichier `VERSION` du dépôt de code (à côté de `lancer.py`), pas une donnée : lu tel quel.
_FICHIER_VERSION = Path(__file__).resolve().parents[2] / "VERSION"
_VERSION_INCONNUE = "inconnue"
_NOM_TYPE = re.compile(r"[A-Za-z_][A-Za-z0-9_.]{0,79}")


def version() -> str:
    """Version lue de `VERSION` (première ligne), `inconnue` si illisible ou hors forme."""
    try:
        texte = _FICHIER_VERSION.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return _VERSION_INCONNUE
    return texte if re.fullmatch(r"[0-9A-Za-z.+-]{1,40}", texte) else _VERSION_INCONNUE


def journaliser(nom_type: str) -> None:
    """Ajoute `<horodatage> <type>` au journal du mois ; ne lève jamais."""
    try:
        nom = nom_type if _NOM_TYPE.fullmatch(nom_type) else "Exception"
        horodatage = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        chemin = chemins.journal_mcp(horodatage[:7])
        chemin.parent.mkdir(parents=True, exist_ok=True)
        with open(chemin, "a", encoding="utf-8", newline="") as fichier:
            fichier.write(f"{horodatage} {nom}\n")
    except Exception:  # noqa: BLE001, S110 - le journal ne doit jamais arrêter le serveur
        pass


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="lancer.py mcp",
        description="Serveur MCP de la mémoire (stdio, JSON-RPC 2.0).",
    )
    parser.parse_args(argv)
    entree, sortie = sys.stdin.buffer, sys.stdout.buffer
    ancien = sys.stdout
    sys.stdout = sys.stderr
    try:
        return protocole.servir(entree, sortie, protocole.Session(version(), journaliser))
    finally:
        sys.stdout = ancien
