"""Faits de dépôt : énumérations fermées et réductions pures (story 1.4, M6, AD-10).

Toute valeur hors énumération est ramenée à `autre`/`null`/ignorée, jamais recopiée : aucun texte
libre ne sort de ce module.
"""

import re
from collections.abc import Mapping
from datetime import UTC, datetime, tzinfo

CI = ("verte", "rouge", "aucune", "en_cours")
RUN = ("aucun", "en_cours", "bloque", "termine")
TYPES_COMMIT = (
    "feat", "fix", "docs", "chore", "refactor", "test", "perf", "ci", "build", "style", "revert",
    "autre",
)
TOPICS = (
    "status-spec", "status-dev", "status-test", "status-bench", "status-refonte",
    "status-deployed", "ai-portfolio",
)
SPRINT_STATUS = ("present", "absent")
TAG = re.compile(r"v?[0-9]+\.[0-9]+\.[0-9]+")

_PREFIXE = re.compile(r"([A-Za-z]+)(?:\([^)\n]*\))?!?:")
_CLE_STORY = re.compile(r"[0-9]+-[0-9]+-")
_LIGNE_JOURNAL = re.compile(r"^\s*-\s\d{4}-\d{2}-\d{2}\b.*·.*$", re.MULTILINE)
_LIGNE_MENAGE = re.compile(r"^\s*-\s.*·\s*ménage\s*·", re.MULTILINE)
_STATUTS_CLOS = frozenset({"done"})
_CONCLUSIONS_ROUGES = frozenset({"failure", "timed_out", "startup_failure", "action_required"})


def tag_ou_none(valeur: object) -> str | None:
    """Tag de release `vX.Y.Z` (ou `X.Y.Z`), sinon None."""
    if isinstance(valeur, str) and TAG.fullmatch(valeur):
        return valeur
    return None


def type_commit(message: object) -> str:
    """Type d'un commit déduit du préfixe conventionnel de son message ; sinon `autre`."""
    trouve = _PREFIXE.match(message) if isinstance(message, str) else None
    type_ = trouve.group(1).lower() if trouve else ""
    return type_ if type_ in TYPES_COMMIT and type_ != "autre" else "autre"


def compter_types(messages: object) -> dict[str, int]:
    """Comptes par type (types à zéro omis, ordre de `TYPES_COMMIT`) ; les messages sont jetés."""
    comptes = dict.fromkeys(TYPES_COMMIT, 0)
    for message in messages if isinstance(messages, list) else []:
        comptes[type_commit(message)] += 1
    return {type_: n for type_, n in comptes.items() if n}


def ci_depuis(statut: object, conclusion: object) -> str:
    """Conclusion de la CI de `main` à partir du dernier run (`status`, `conclusion` de `gh`)."""
    if statut is None:
        return "aucune"
    if statut != "completed":
        return "en_cours"
    if conclusion == "success":
        return "verte"
    if conclusion in _CONCLUSIONS_ROUGES:
        return "rouge"
    return "aucune"


def topics_connus(noms: object) -> list[str]:
    """Topics de l'énumération, triés, sans doublon ; les autres sont écartés."""
    if not isinstance(noms, list):
        return []
    return sorted({n for n in noms if isinstance(n, str) and n in TOPICS})


def stories_ouvertes(statuts: object) -> int:
    """Nombre de stories (`N-M-…`) de `development_status` dont le statut n'est pas `done`."""
    if not isinstance(statuts, dict):
        return 0
    return sum(
        1
        for cle, statut in statuts.items()
        if isinstance(cle, str)
        and _CLE_STORY.match(cle)
        and not (isinstance(statut, str) and statut in _STATUTS_CLOS)
    )


def etat_run(texte: str | None) -> str:
    """État du run d'après `run-autonome.md` : absent ou sans journal `aucun`.

    Une ligne `ménage` : `termine` ; sinon dernière ligne de journal d'étape `blocked` : `bloque` ;
    sinon `en_cours`. Seule source du critère : `scan.inventaire.etat_run` (story 1.3) s'y réfère.
    """
    if texte is None:
        return "aucun"
    lignes = _LIGNE_JOURNAL.findall(texte)
    if not lignes:
        return "aucun"
    if _LIGNE_MENAGE.search(texte):
        return "termine"
    champs = [c.strip() for c in lignes[-1].split("·")]
    return "bloque" if len(champs) > 2 and champs[2] == "blocked" else "en_cours"


# --- Attentes durables (story 10.1) ------------------------------------------------------------

MAX_ATTENTES = 20
ORIGINES_ATTENTE = ("journal", "sprint")
_TYPES_ATTENTE = ("choix", "test", "donnees", "acces")  # = `etat.TYPES_ATTENTE` (testé)
_A_QUALIFIER = "a-qualifier"  # = `etat.A_QUALIFIER` (testé)
_STORY_ATTENTE = re.compile(r"(?:[0-9]+\.[0-9]+|C[0-9]+|run|autre)")
_DEPUIS_ATTENTE = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?::[0-9]{2})?[+-][0-9]{2}:[0-9]{2}"
)
_JOURNAL_ATTENTE = re.compile(
    r"^\s*-\s(\d{4}-\d{2}-\d{2})(?:\s(\d{2}:\d{2}))?\s*·(.*)$", re.MULTILINE
)
_STORY_JOURNAL = re.compile(r"(?:[0-9]+\.[0-9]+|C[0-9]+)")
_NIVEAU_RUN = frozenset({"run", "lot", "release", "—", "-"})
_LIGNE_SPRINT = re.compile(
    r"^[ \t]+([^\s#:][^:#\n]*?)[ \t]*:[ \t]*([A-Za-z][A-Za-z-]*)[ \t]*(?:#[ \t]*(.*?))?[ \t]*$",
    re.MULTILINE,
)
_CLE_SPRINT = re.compile(r"(?:[A-Za-z]+)?([0-9]+)-([0-9]+)-")
_STATUTS_ATTENTE_SPRINT = frozenset({"ready-for-dev", "in-progress", "review"})
_MIN = datetime.min.replace(tzinfo=UTC)
_STATUTS_CLOTURE = frozenset({"optional", "reoriented"})
# Premier groupe qui correspond (ordre de la fiche 10.1) ; les mots ne sont jamais recopiés.
_MOTS_TYPE = (
    ("donnees", ("annot", "étiquet", "corpus", "jeu de données")),
    ("acces", ("accès", "clé", "jeton", "gpu", "ollama", "redémarr", "activer")),
    ("test", ("recette", "test", "essai", "e2e", "mesure", "relire", "valider")),
    ("choix", ("décision", "choix", "arbitrage", "trancher", "accord", "release", "fusion")),
)


def valider_cle_attente(story: object, depuis: object) -> None:
    """Valide `(story, depuis)` d'une attente ; `ValueError` sinon (seule source, 10.1 et 10.2).

    `story` : `N.M`, `C<n>`, `run` ou `autre`. `depuis` : `null` (origine `sprint`) ou ISO avec
    décalage (`AAAA-MM-JJTHH:MM[:SS]+HH:MM`), date et heure possibles.
    """
    if not isinstance(story, str) or not _STORY_ATTENTE.fullmatch(story):
        raise ValueError("story d'attente invalide")
    if depuis is None:
        return
    if not isinstance(depuis, str) or not _DEPUIS_ATTENTE.fullmatch(depuis):
        raise ValueError("depuis d'attente invalide")
    try:  # année 1 ou 9999 avec décalage : hors bornes une fois ramenée en UTC (tri)
        datetime.fromisoformat(depuis).astimezone(UTC)
    except (ValueError, OverflowError):
        raise ValueError("depuis d'attente invalide") from None


def instant_canonique(depuis: str | None) -> str:
    """Forme canonique d'un `depuis` : l'instant en UTC (`AAAA-MM-JJTHH:MM:SSZ`), `sprint` si null.

    Deux PC de fuseaux différents (ou l'heure d'été) écrivent deux textes pour le même instant ;
    la clé d'une attente se compare sur cette forme, la forme stockée restant celle du PC.
    `depuis` doit avoir passé `valider_cle_attente`.
    """
    if depuis is None:
        return "sprint"
    return datetime.fromisoformat(depuis).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def cle_attente(attente: Mapping) -> str:
    """Clé d'une attente : `<story>@<instant UTC>`, ou `<story>@sprint` si `depuis` est null.

    Un `depuis` illisible donne `<story>@<texte>` (jamais d'exception : entrée d'un fichier).
    """
    depuis = attente.get("depuis")
    try:
        instant = instant_canonique(depuis)
    except (ValueError, TypeError, OverflowError):
        instant = str(depuis)
    return f"{attente.get('story')}@{instant}"


def _type_depuis_texte(texte: str) -> str:
    bas = texte.casefold()
    for type_, mots in _MOTS_TYPE:
        if any(m in bas for m in mots):
            return type_
    return _A_QUALIFIER


def _instant_local(jour: str, heure: str | None, fuseau: tzinfo | None) -> datetime | None:
    """Instant local de la ligne ; None si la date est impossible ou hors bornes (an 1, an 9999)."""
    try:
        naif = datetime.fromisoformat(f"{jour}T{heure or '00:00'}")
        instant = naif.replace(tzinfo=fuseau) if fuseau is not None else naif.astimezone()
        instant.astimezone(UTC)  # le tri et le schéma ramènent en UTC
    except (ValueError, OverflowError, OSError):
        return None
    return instant


def _lire_statuts(statuts: str | None) -> dict[str, tuple[str, str]]:
    """`{clé: (statut, commentaire)}` des lignes `clé: statut  # commentaire` du sprint-status."""
    if not isinstance(statuts, str):
        return {}
    return {
        m.group(1): (m.group(2), m.group(3) or "") for m in _LIGNE_SPRINT.finditer(statuts)
    }


def _story_de_cle_sprint(cle: str) -> str | None:
    trouve = _CLE_SPRINT.match(cle)
    if trouve is None:
        return None
    if cle[0].isalpha():
        return "autre"
    return f"{int(trouve.group(1))}.{int(trouve.group(2))}"


def _story_du_journal(brut: str) -> str:
    if brut == "run" or _STORY_JOURNAL.fullmatch(brut):
        return brut
    return "autre"


def attentes_durables(
    journal: str | None, statuts: str | None, fuseau: tzinfo | None = None
) -> list[dict]:
    """Attentes humaines durables : `[{story, type, depuis, origine}]`, 20 au plus, par `depuis`.

    `journal` : texte de `run-autonome.md` ; `statuts` : texte brut de `sprint-status.yaml` (les
    commentaires y comptent, d'où le texte et non l'objet YAML). `fuseau` : celui du PC qui scanne
    (absent : fuseau du système). Aucun texte de ces fichiers n'est recopié : `story` est ramenée à
    `N.M`, `C<n>`, `run` ou `autre`, `type` vient des mots-clés, `depuis` est un ISO avec décalage
    (`null` pour l'origine `sprint`).
    """
    etats = _lire_statuts(statuts)
    par_story: dict[str, tuple[str, str | None, str, str]] = {}
    vus: set[str] = set()  # stories citées par le journal, même après un ménage
    for m in _JOURNAL_ATTENTE.finditer(journal if isinstance(journal, str) else ""):
        champs = [c.strip() for c in m.group(3).split("·")]
        if len(champs) < 2:
            continue
        brut = champs[0]
        groupe = "run" if brut in _NIVEAU_RUN else brut
        vus.add(_story_du_journal(groupe))
        etape, resultat = champs[1], champs[2] if len(champs) > 2 else ""
        if etape.casefold() == "ménage":
            par_story.clear()  # le ménage clôt toutes les attentes du run
            continue
        par_story[groupe] = (m.group(1), m.group(2), etape, resultat)
    clos = {
        s for cle, (statut, _) in etats.items()
        if statut in _STATUTS_CLOTURE and (s := _story_de_cle_sprint(cle)) not in (None, "autre")
    }
    trouvees: dict[str, tuple[datetime | None, dict]] = {}
    for brut, (jour, heure, etape, resultat) in par_story.items():
        texte = f"{etape} {resultat}".casefold()
        if "attente humaine" not in texte:
            continue
        story = _story_du_journal(brut)
        if story in clos:
            continue
        instant = _instant_local(jour, heure, fuseau)
        if instant is None:
            continue
        attente = {
            "story": story, "type": _type_depuis_texte(f"{etape} {resultat}"),
            "depuis": instant.isoformat(timespec="minutes"), "origine": "journal",
        }
        try:  # même règle que le schéma : jamais un instantané refusé à cause d'une ligne
            valider_cle_attente(attente["story"], attente["depuis"])
        except ValueError:
            continue
        trouvees.setdefault(cle_attente(attente), (instant, attente))
    for cle, (statut, commentaire) in etats.items():
        story = _story_de_cle_sprint(cle)
        humaine = cle.endswith("-humaine") or commentaire.casefold().startswith("humaine")
        if story is None or not humaine or statut not in _STATUTS_ATTENTE_SPRINT:
            continue
        if story in vus:
            continue
        bas = cle.casefold()
        type_ = "test" if "recette" in bas else "donnees" if "annot" in bas else _A_QUALIFIER
        attente = {"story": story, "type": type_, "depuis": None, "origine": "sprint"}
        trouvees.setdefault(cle_attente(attente), (None, attente))
    ordre = sorted(
        trouvees.values(),
        key=lambda p: (p[0] is None, p[0].astimezone(UTC) if p[0] else _MIN),
    )
    return [a for _, a in ordre[:MAX_ATTENTES]]
