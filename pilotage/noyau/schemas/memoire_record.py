"""Validateur d'une fiche curée de la mémoire : `records/<scope>/<slug>.md` (P1.1).

Le fichier se compose d'un frontmatter YAML et d'un corps Markdown, validés séparément :
- `valider(objet)` (registre C2, `memoire_record`) valide le **frontmatter seul**, déjà
  désérialisé par `pilotage/memoire/` (le noyau ne lit pas le YAML) ; une `datetime.date` YAML
  de `verified_at` est convertie en chaîne ISO par l'appelant avant validation ;
- `valider_corps(corps)` valide le corps Markdown : 8 192 octets UTF-8 au plus, sans
  `[[wikilinks]]`, ni secret probable, ni caractère de contrôle autre que `\\n`, `\\r`, `\\t` ;
- `valider_fiche(frontmatter, corps)` enchaîne les deux : c'est l'appel attendu de P1.3.

Frontmatter fermé, `schema: 1`. Obligatoires : `schema`, `id` (`<scope>/<slug>`, égal à
`scope` + `/` + slug), `scope` (`_global` ou clé de projet), `titre` (≤ 160), `status`
(`active`, `stale`, `deprecated`), `verified_at` (`AAAA-MM-JJ`), `ttl_days` (entier 1..3650),
`trust` (`curated`), `evidence` (1 à 10 preuves). Facultatif : `tags` (≤ 8 × `[a-z0-9-]{1,32}`).
L'expiration (`verified_at + ttl_days`) n'est pas un refus : elle est traitée au packing (P1.2).
"""

import re

from pilotage.noyau.schemas import _preuve as p

NOM = "memoire_record"
SCHEMA = p.SCHEMA
CHAMPS_SERVEUR = frozenset({"schema", "id"})
OBLIGATOIRES = frozenset(
    {"schema", "id", "scope", "titre", "status", "verified_at", "ttl_days", "trust", "evidence"}
)
FACULTATIFS = frozenset({"tags"})
STATUS = frozenset({"active", "stale", "deprecated"})
TRUST = frozenset({"curated"})
BORNE_TITRE = 160
TTL_MIN = 1
TTL_MAX = 3650
MAX_PREUVES = 10
MAX_TAGS = 8
BORNE_CORPS_OCTETS = 8192
_TAG = re.compile(r"[a-z0-9-]{1,32}")
_WIKILINK = re.compile(r"\[\[[^\[\]\n]+\]\]")


def valider(objet: object) -> None:
    """Valide le frontmatter ; lève `ErreurValidation` pour un champ inconnu, manquant ou hors
    forme."""
    objet = p.objet_ferme(objet, NOM, OBLIGATOIRES, FACULTATIFS)
    scope, slug = p.ref_fiche(objet["id"], "id", NOM)
    if objet["scope"] != scope:
        raise p.refus(NOM, "scope : différent du préfixe de id")
    p.texte_libre(objet["titre"], BORNE_TITRE, "titre", NOM)
    p.dans(objet["status"], STATUS, "status", NOM)
    p.date_iso(objet["verified_at"], "verified_at", NOM)
    ttl = objet["ttl_days"]
    if type(ttl) is not int or not TTL_MIN <= ttl <= TTL_MAX:
        raise p.refus(NOM, f"ttl_days : entier de {TTL_MIN} à {TTL_MAX} attendu")
    p.dans(objet["trust"], TRUST, "trust", NOM)
    p.preuves(objet["evidence"], "evidence", NOM, 1, MAX_PREUVES)
    if "tags" in objet:
        for tag in p.liste(objet["tags"], "tags", NOM, 0, MAX_TAGS):
            if not isinstance(tag, str) or not _TAG.fullmatch(tag):
                raise p.refus(NOM, "tags : [a-z0-9-]{1,32} attendu")


def valider_corps(corps: object) -> None:
    """Corps Markdown : 8 192 octets UTF-8 au plus, sans `[[wikilinks]]` ni secret probable."""
    if not isinstance(corps, str):
        raise p.refus(NOM, "corps : chaîne attendue")
    try:
        taille = len(corps.encode("utf-8"))
    except UnicodeEncodeError:
        raise p.refus(NOM, "corps : substitut UTF-16 isolé") from None
    if taille > BORNE_CORPS_OCTETS:
        raise p.refus(NOM, f"corps : {taille} octets, {BORNE_CORPS_OCTETS} au plus")
    if _WIKILINK.search(corps):
        raise p.refus(NOM, "corps : [[wikilink]] refusé (lien Markdown attendu)")
    if corps.strip():
        p.texte_libre(corps, len(corps), "corps", NOM, lignes=True)


def valider_fiche(frontmatter: object, corps: object) -> None:
    """Frontmatter puis corps d'une fiche `records/<scope>/<slug>.md`."""
    valider(frontmatter)
    valider_corps(corps)
