"""Detailformulieren (stap 2 van de registratie), nu voor de knie-TKP (`_3KnieTKP`). Opslaan zit in app/opslag.py."""

import time

from app import prefills, tarificatie

FORMULIER_KNIE_TKP = "_3KnieTKP"
DOMEIN_KNIE_TKP = "knieprothese"  # curated_form_fields.thptkp.domein
DOMEIN_ALGEMEEN = "Knie"  # token in curated_form_fields.algemene_velden.domeinen (komma-gescheiden)
CEMENT_LIJSTEN = ("CEMENT_NAME_81", "CEMENT_NAME_83")  # met resp. zonder antibiotica

CACHE_SECONDEN = 600  # de keuzelijsten veranderen zelden

INGREEP_DETAILS_SQL = """
SELECT ingreep_id, patient_id, date_procedure, arts_email, detailformulier, details, procedure_key
FROM procedures_production.ingrepen
WHERE ingreep_id = %(ingreep_id)s
"""

# Heeft een van de getarificeerde procedures dit detailformulier? (nodig zolang `detailformulier` nog niet ingevuld is)
HEEFT_FORMULIER_SQL = """
SELECT 1
FROM procedures_production.procedures_ingrepen_autoid i
JOIN curated_form_fields.procedures c ON c.procedure_key = i.procedure_key
WHERE i.ingreep_id = %(ingreep_id)s AND c.detail_formulier = %(formulier)s
LIMIT 1
"""

VELDEN_SQL = """
SELECT fields, waarden, technical_names, "required field (y/n)" AS verplicht
FROM curated_form_fields.thptkp
WHERE domein = %(domein)s
"""

ALGEMENE_VELDEN_SQL = """
SELECT fieldname, fieldlabel, optionlabel, optionvalue, domeinen, zindex
FROM curated_form_fields.algemene_velden
"""

CEMENTEN_SQL = """
SELECT "CODELIST" AS codelist, "CODE_VALUE" AS waarde, "LABEL_NL" AS label
FROM procedures_production.cementen
WHERE "CODELIST" = ANY(%(lijsten)s)
"""


async def ingreep_met_details(ingreep_id: int) -> dict | None:
    rijen = await tarificatie._alle(INGREEP_DETAILS_SQL, {"ingreep_id": ingreep_id})
    return rijen[0] if rijen else None


async def hoort_bij_knie_tkp(ingreep: dict) -> bool:
    """Mag deze ingreep het knie-TKP-formulier invullen? Ja als het al gekozen is, of nog niet gekozen en een procedure het heeft."""
    if ingreep["detailformulier"] == FORMULIER_KNIE_TKP:
        return True
    if ingreep["detailformulier"]:
        return False
    return bool(await tarificatie._alle(HEEFT_FORMULIER_SQL, {"ingreep_id": ingreep["ingreep_id"], "formulier": FORMULIER_KNIE_TKP}))


def velden_json(rijen: list[dict]) -> dict[str, dict]:
    """{technische naam: {label, verplicht, opties:[{label, waarde}]}}. De opslagsleutel is `_3KnieTKP_<naam>`."""
    uit: dict[str, dict] = {}
    for r in rijen:
        if not r["technical_names"]:
            continue
        opties = [{"label": o.get("label"), "waarde": o.get("TechnicalCode")} for o in (r["waarden"] or []) if isinstance(o, dict)]
        uit[r["technical_names"]] = {"label": r["fields"], "verplicht": r["verplicht"], "opties": opties}
    return uit


def algemene_opties(rijen: list[dict]) -> dict[str, list[dict]]:
    """{veldnaam: [{label, waarde}]} voor de rijen die tot het kniedomein behoren (domeinen is komma-gescheiden of NULL)."""
    uit: dict[str, list[dict]] = {}
    for r in sorted(rijen, key=lambda r: (r["zindex"] is None, r["zindex"] or 0)):
        domeinen = {d.strip() for d in (r["domeinen"] or "").split(",")}
        if DOMEIN_ALGEMEEN in domeinen and r["fieldname"]:
            uit.setdefault(r["fieldname"], []).append({"label": r["optionlabel"], "waarde": r["optionvalue"]})
    return uit


def cementen_json(rijen: list[dict]) -> dict[str, list[dict]]:
    uit: dict[str, list[dict]] = {lijst: [] for lijst in CEMENT_LIJSTEN}
    for r in rijen:
        if r["codelist"] in uit:
            uit[r["codelist"]].append({"label": r["label"], "waarde": r["waarde"]})
    return uit


_cache: tuple[float, dict] | None = None


async def opties_knie_tkp() -> dict:
    """Keuzelijsten, een paar minuten in het geheugen bewaard (de data is voor alle ziekenhuizen gelijk)."""
    global _cache
    nu = time.monotonic()
    if _cache and nu - _cache[0] < CACHE_SECONDEN:
        return _cache[1]
    velden = await tarificatie._alle(VELDEN_SQL, {"domein": DOMEIN_KNIE_TKP})
    algemeen = await tarificatie._alle(ALGEMENE_VELDEN_SQL, {})
    cementen = await tarificatie._alle(CEMENTEN_SQL, {"lijsten": list(CEMENT_LIJSTEN)})
    opties = {"velden": velden_json(velden), "algemeen": algemene_opties(algemeen), "cementen": cementen_json(cementen)}
    _cache = (nu, opties)
    return opties


async def prefills_knie_tkp(ingreep: dict, groep_emails: list[str]) -> dict[str, dict]:
    """Voorgestelde waarden voor een nog leeg formulier; leeg zodra er al details bewaard zijn."""
    if details_json(ingreep["details"]):
        return {}
    return await prefills.voor_formulier(
        ingreep["procedure_key"], ingreep["arts_email"] or "", groep_emails, FORMULIER_KNIE_TKP + "_", f"{FORMULIER_KNIE_TKP}_CD_IMPLANT"
    )


def details_json(details) -> dict:
    """Het opgeslagen jsonb-object (plat, sleutels `_3KnieTKP_*`); alles anders geeft een leeg formulier."""
    return details if isinstance(details, dict) else {}
