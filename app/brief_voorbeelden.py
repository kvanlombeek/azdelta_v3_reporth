"""Voorbeelden voor de AI-brief: de stijlbrief van de arts, recente brieven en correcties van de arts, en de medische
referentiebrieven uit Contentful.

Alles wat van de arts komt, wordt in SQL gefilterd op de arts én op de groep (artsen van `ortho_group`). Brieven van vóór
`EERSTE_NIEUWE_BRIEF` zijn anders geformuleerd en tellen niet mee.
"""

import random

import httpx
from diff_match_patch import diff_match_patch

from app.brief_instructies import STANDAARD_STIJLBRIEF
from app.cache import gecached
from app.config import CONTENTFUL_ENVIRONMENT, CONTENTFUL_SPACE_ID, settings
from app.tarificatie import _alle

EERSTE_NIEUWE_BRIEF = 4917  # enkel brieven van ingrepen met een hoger ingreep_id
MAX_SELFLEARNING = 4
MAX_CORRECTIES = 50  # de nieuwste correcties; veel zijn ruis, en elke correctie maakt de prompt langer
MAX_CORRECTIE_BRIEVEN = 50  # zoveel bewerkte brieven worden hoogstens bekeken om aan MAX_CORRECTIES te komen
MAX_CONTENTFUL_WILLEKEURIG = 5
CORRECTIE_CONTEXT = 40  # tekens rond een wijziging
CONTENTFUL_CACHE_SECONDS = 600  # de hoofdarts past de brieven zelden aan; admins zien wijzigingen meteen (cache.py)

STIJLBRIEF_SQL = """
SELECT brief
FROM procedures_production.persoonlijke_voorbeeld_brieven
WHERE arts_email = %(arts_email)s AND brief IS NOT NULL AND btrim(brief) <> ''
"""

# Eerst brieven voor dezelfde procedure, daarna uit hetzelfde domein; telkens de nieuwste eerst.
SELFLEARNING_SQL = """
SELECT a.ingreep_id, a.procedure_key, a.domein, a.aibrief, a.date_entry::date AS datum,
       (a.procedure_key IS NOT DISTINCT FROM %(procedure_key)s) AS zelfde_procedure
FROM procedures_production.aibrieven_ingrepen a
WHERE a.arts_email = %(arts_email)s
  AND EXISTS (SELECT 1 FROM procedures_production.artsen k
              WHERE k.ortho_group = %(ortho_group)s AND lower(k.email) = lower(a.arts_email))
  AND a.aibrief_origineel IS NOT NULL AND a.aibrief IS NOT NULL AND btrim(a.aibrief) <> ''
  AND a.ingreep_id > %(vanaf)s AND a.ingreep_id <> %(ingreep_id)s
  AND (a.procedure_key IS NOT DISTINCT FROM %(procedure_key)s OR lower(a.domein) = lower(%(domein)s))
ORDER BY (a.procedure_key IS NOT DISTINCT FROM %(procedure_key)s) DESC, a.date_entry DESC
LIMIT %(limiet)s
"""

# Brieven die de arts aanpaste (bewerkt <> origineel), uit hetzelfde domein.
CORRECTIES_SQL = """
SELECT a.ingreep_id, a.aibrief_origineel, a.aibrief, a.date_entry::date AS datum
FROM procedures_production.aibrieven_ingrepen a
JOIN procedures_production.ingrepen i ON i.ingreep_id = a.ingreep_id
WHERE a.arts_email = %(arts_email)s
  AND EXISTS (SELECT 1 FROM procedures_production.artsen k
              WHERE k.ortho_group = %(ortho_group)s AND lower(k.email) = lower(a.arts_email))
  AND i.domein = %(domein)s
  AND a.aibrief_origineel IS NOT NULL AND a.aibrief IS NOT NULL AND a.aibrief <> a.aibrief_origineel
  AND a.ingreep_id > %(vanaf)s AND a.ingreep_id <> %(ingreep_id)s
ORDER BY a.date_entry DESC
LIMIT %(limiet)s
"""


async def stijlbrief(arts_email: str) -> dict:
    """De persoonlijke voorbeeldbrief van de arts; zonder eigen brief de standaardhuisstijl."""
    rijen = await _alle(STIJLBRIEF_SQL, {"arts_email": arts_email})
    if rijen:
        return {"tekst": rijen[0]["brief"], "bron": "persoonlijk"}
    return {"tekst": STANDAARD_STIJLBRIEF, "bron": "standaard"}


async def selflearning_brieven(arts_email: str, ortho_group: str, procedure_key: str | None, domein: str | None, ingreep_id: int) -> list[dict]:
    rijen = await _alle(SELFLEARNING_SQL, {
        "arts_email": arts_email, "ortho_group": ortho_group, "procedure_key": procedure_key or "", "domein": domein or "",
        "ingreep_id": ingreep_id, "vanaf": EERSTE_NIEUWE_BRIEF, "limiet": MAX_SELFLEARNING,
    })
    return [
        {
            "ingreep_id": r["ingreep_id"], "datum": r["datum"].isoformat() if r["datum"] else None, "tekst": r["aibrief"],
            "reden": "zelfde procedure" if r["zelfde_procedure"] else "zelfde domein",
        }
        for r in rijen
    ]


def correcties_van(origineel: str, bewerkt: str) -> list[dict]:
    """Wat de arts wijzigde als {vervangen, door}-paren, elk met wat context (40 tekens) ervoor en erna.

    Dezelfde werkwijze als in Retool (diff-match-patch met semantische opschoning): een verwijdering gevolgd door een
    invoeging is één correctie.
    """
    if origineel == bewerkt:
        return []
    dmp = diff_match_patch()
    diffs = dmp.diff_main(origineel, bewerkt)
    dmp.diff_cleanupSemantic(diffs)
    uit = []
    i = 0
    while i < len(diffs):
        op, tekst = diffs[i]
        if op in (-1, 1):
            voor = diffs[i - 1][1][-CORRECTIE_CONTEXT:] if i > 0 and diffs[i - 1][0] == 0 else ""
            weg, erbij = (tekst, "") if op == -1 else ("", tekst)
            if op == -1 and i + 1 < len(diffs) and diffs[i + 1][0] == 1:
                erbij = diffs[i + 1][1]
                i += 1
            na = diffs[i + 1][1][:CORRECTIE_CONTEXT] if i + 1 < len(diffs) and diffs[i + 1][0] == 0 else ""
            uit.append({"vervangen": voor + weg + na, "door": voor + erbij + na})
        i += 1
    return uit


async def correcties(arts_email: str, ortho_group: str, domein: str | None, ingreep_id: int) -> list[dict]:
    rijen = await _alle(CORRECTIES_SQL, {
        "arts_email": arts_email, "ortho_group": ortho_group, "domein": domein or "", "ingreep_id": ingreep_id,
        "vanaf": EERSTE_NIEUWE_BRIEF, "limiet": MAX_CORRECTIE_BRIEVEN,
    })
    alle = [
        {"ingreep_id": r["ingreep_id"], "datum": r["datum"].isoformat() if r["datum"] else None, **c}
        for r in rijen  # nieuwste brief eerst
        for c in correcties_van(r["aibrief_origineel"], r["aibrief"])
    ]
    return alle[:MAX_CORRECTIES]


# --- Contentful: de medische referentiebrieven (content type `voorbeeldBrief`) ---

class ContentfulFout(Exception):
    """Contentful niet bereikbaar of niet ingesteld; zonder referentiebrieven schrijven we geen brief."""


def brief_uit_entry(entry: dict) -> dict:
    velden = entry.get("fields") or {}
    sleutels = velden.get("procedureKeys") or []
    domeinen = velden.get("domein") or []  # in Contentful een lijst (meerdere domeinen mogelijk)
    return {
        "id": (entry.get("sys") or {}).get("id"),
        "titel": velden.get("titel") or velden.get("title") or velden.get("naam"),
        "domeinen": [domeinen] if isinstance(domeinen, str) else list(domeinen),
        "procedure_keys": [sleutels] if isinstance(sleutels, str) else list(sleutels),
        "tekst": velden.get("template") or "",
    }


@gecached(CONTENTFUL_CACHE_SECONDS)
async def contentful_brieven(domein: str) -> list[dict]:
    """Alle voorbeeldbrieven van een domein."""
    if not settings.contentful_token:
        raise ContentfulFout("geen token")
    url = f"https://cdn.contentful.com/spaces/{CONTENTFUL_SPACE_ID}/environments/{CONTENTFUL_ENVIRONMENT}/entries"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            antwoord = await client.get(
                url, headers={"Authorization": f"Bearer {settings.contentful_token}"},
                params={"content_type": "voorbeeldBrief", "fields.domein": domein, "limit": 1000},
            )
            antwoord.raise_for_status()
            items = antwoord.json().get("items", [])
    except (httpx.HTTPError, ValueError) as fout:
        raise ContentfulFout(type(fout).__name__) from fout
    return [b for b in map(brief_uit_entry, items) if b["tekst"].strip() and domein.lower() in (d.lower() for d in b["domeinen"])]


def kies_referentiebrieven(brieven: list[dict], procedure_key: str | None, ingreep_id: int) -> list[dict]:
    """Een brief die voor deze procedure bedoeld is, anders vijf willekeurige uit het domein.

    "Willekeurig" is vast per ingreep (zaad = ingreep_id): het voorbeeld in het inspectiescherm is dan dezelfde keuze
    als bij het genereren.
    """
    for b in brieven:
        if procedure_key and procedure_key in b["procedure_keys"]:
            return [{**b, "reden": "exacte match op de procedure"}]
    vast = sorted(brieven, key=lambda b: b["id"] or "")  # dezelfde volgorde, wat Contentful ook teruggeeft
    keuze = random.Random(ingreep_id).sample(vast, min(MAX_CONTENTFUL_WILLEKEURIG, len(vast)))
    return [{**b, "reden": "geen exacte match: willekeurig uit het domein"} for b in keuze]
