"""Installation des hooks Antigravity : plugin `pilotage-projets` de la configuration du poste.

`<dossier>/plugins/pilotage-projets/` appartient au pilotage : ses deux fichiers sont réécrits en
entier, aucun autre fichier d'Antigravity n'est lu ni modifié. Pilotage désactivé : `hooks.json`
vide, sans créer le plugin s'il n'existe pas.
"""

import os
from pathlib import Path

from pilotage import chemins
from pilotage.installation import fusion

NOM_MODELE = "hooks-pilotage-antigravity.json"
NOM_PLUGIN = "pilotage-projets"
EVENEMENTS = ("SessionStart", "PreInvocation", "Stop")
SCRIPT = "pilotage/hooks/antigravity.py"
MANIFESTE = {
    "name": NOM_PLUGIN,
    "description": "Suivi des sessions Antigravity par pilotage-projets (hooks installés par"
    " installer-reglages, ne pas modifier à la main).",
}


def chemin_modele() -> Path:
    return Path(__file__).resolve().parents[2] / NOM_MODELE


def _hooks(modele: Path, python: str, racine: str) -> dict:
    contenu = fusion.lire_json(modele)
    if contenu is None:
        raise fusion.ErreurInstallation(f"{modele} : modèle absent")
    evenements = contenu.get(NOM_PLUGIN)
    if list(contenu) != [NOM_PLUGIN] or not isinstance(evenements, dict) or (
        tuple(evenements) != EVENEMENTS
    ):
        raise fusion.ErreurInstallation(f"{modele} : événements attendus {list(EVENEMENTS)}")
    python = fusion.valider_chemin("python", python)
    racine = fusion.valider_chemin("racine", racine)
    if not os.path.isfile(python):
        raise fusion.ErreurInstallation(f"python introuvable : {python!r}")
    if not os.path.isfile(os.path.join(racine, SCRIPT)):
        raise fusion.ErreurInstallation(f"runtime incomplet sous {racine!r}, absent : {SCRIPT}")
    return fusion.substituer(
        contenu, {fusion.JETON_PYTHON: python, fusion.JETON_RACINE: racine}
    )


def installer(
    dossier: Path, python: str, racine: str, modele: Path | None = None, desactive: bool = False
) -> str:
    """Écrit le plugin sous `dossier` ; rend une ligne de compte rendu."""
    dossier = Path(dossier)
    plugin = dossier / "plugins" / NOM_PLUGIN
    if not dossier.is_dir():
        return f"{dossier} : Antigravity absent, hooks non installés"
    if desactive:
        if not (plugin / "hooks.json").is_file():
            return f"{plugin} : pilotage désactivé, hooks non installés"
        hooks: dict = {}
    else:
        hooks = _hooks(modele or chemin_modele(), python, racine)
    ecrit = False
    for nom, objet in (("plugin.json", MANIFESTE), ("hooks.json", hooks)):
        cible = plugin / nom
        octets = fusion.serialiser(objet)
        if cible.is_file() and cible.read_bytes() == octets:
            continue
        plugin.mkdir(parents=True, exist_ok=True)
        chemins.ecrire_atomique(cible, octets.decode("utf-8"))
        ecrit = True
    return f"{plugin} : {'écrit' if ecrit else 'déjà à jour'}"
