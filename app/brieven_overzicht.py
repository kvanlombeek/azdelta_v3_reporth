"""Overzicht van de recente AI-brieven met wat de artsen eraan wijzigden (procedures_production.aibrieven_ingrepen).

Enkel lezen. Een brief heeft geen ortho_group; de isolatie loopt via de artsen van de groep (zoals in `ingrepen.py`).
"""

from diff_match_patch import diff_match_patch

from app.tarificatie import _alle

MAX_BRIEVEN = 50
SOORTEN = {0: "gelijk", 1: "toegevoegd", -1: "verwijderd"}

# Filters zijn optioneel (NULL = geen filter) en altijd parameters. Enkel brieven met een AI-origineel.
BRIEVEN_SQL = """
SELECT a.ingreep_id, a.patient_id, a.procedure_key, a.domein, a.arts_email, a.date_entry::date AS datum,
       a.type_ai_brief, a.aibrief_origineel, a.aibrief, i.user_retool, i.detailformulier, p.procedure_name
FROM procedures_production.aibrieven_ingrepen a
LEFT JOIN procedures_production.ingrepen i ON i.ingreep_id = a.ingreep_id
LEFT JOIN curated_form_fields.procedures p ON p.procedure_key = a.procedure_key
WHERE a.arts_email = ANY(%(emails)s)
  AND a.aibrief_origineel IS NOT NULL
  AND (%(arts)s::text IS NULL OR a.arts_email = %(arts)s)
  AND (%(procedure_key)s::text IS NULL OR a.procedure_key = %(procedure_key)s)
  AND (%(domein)s::text IS NULL OR a.domein = %(domein)s)
ORDER BY a.date_entry DESC, a.ingreep_id DESC
LIMIT %(limiet)s
"""

DOMEINEN_SQL = """
SELECT DISTINCT domein
FROM procedures_production.aibrieven_ingrepen
WHERE arts_email = ANY(%(emails)s) AND aibrief_origineel IS NOT NULL AND domein IS NOT NULL AND domein <> ''
ORDER BY domein
"""


def diff_segmenten(origineel: str, bewerkt: str) -> list[dict]:
    """De wijzigingen als segmenten {soort: gelijk|toegevoegd|verwijderd, tekst}; zelfde diff als in Retool."""
    dmp = diff_match_patch()
    diffs = dmp.diff_main(origineel, bewerkt)
    dmp.diff_cleanupSemantic(diffs)
    return [{"soort": SOORTEN[op], "tekst": tekst} for op, tekst in diffs]


def aantal_correcties(segmenten: list[dict]) -> int:
    """Eén correctie = een aaneengesloten reeks wijzigingen (een vervanging telt als één)."""
    return sum(1 for i, s in enumerate(segmenten) if s["soort"] != "gelijk" and (i == 0 or segmenten[i - 1]["soort"] == "gelijk"))


async def domeinen(emails: list[str]) -> list[str]:
    return [r["domein"] for r in await _alle(DOMEINEN_SQL, {"emails": emails})]


async def brieven(emails: list[str], arts: str | None, procedure_key: str | None, domein: str | None) -> list[dict]:
    return await _alle(BRIEVEN_SQL, {
        "emails": emails, "arts": arts, "procedure_key": procedure_key, "domein": domein, "limiet": MAX_BRIEVEN,
    })


def brief_json(r: dict, arts_namen: dict[str, str]) -> dict:
    arts_email = (r["arts_email"] or "").lower()
    diff = diff_segmenten(r["aibrief_origineel"] or "", r["aibrief"] or "")
    return {
        "ingreep_id": r["ingreep_id"], "patient_id": r["patient_id"], "procedure_key": r["procedure_key"], "procedure_naam": r["procedure_name"], "domein": r["domein"],
        "arts_email": r["arts_email"], "arts": arts_namen.get(arts_email), "datum": r["datum"].isoformat() if r["datum"] else None,
        "user": r["user_retool"], "type_ai_brief": r["type_ai_brief"], "detailformulier": r["detailformulier"],
        "bewaarde_brief": r["aibrief"] or "",
        "diff": diff, "aantal_correcties": aantal_correcties(diff),
    }
