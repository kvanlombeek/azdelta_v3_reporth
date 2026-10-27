"""Detailformulieren (stap 2 van de registratie): één generieke API voor alle formulieren (`_3KnieTKP`, `_3HeupTHP`, …).

Per formulier staat in `FORMULIEREN` waar de keuzelijsten staan en welke sleutels in `ingrepen.details` horen.
De indeling, labels en regels zitten in de frontend. Opslaan zit in app/opslag.py.
"""

from dataclasses import dataclass

from app import prefills, tarificatie
from app.cache import gecached

CEMENT_LIJSTEN = ("CEMENT_NAME_81", "CEMENT_NAME_83")  # met resp. zonder antibiotica

CACHE_SECONDEN = 600  # de keuzelijsten veranderen zelden

FORMULIER_KNIE_TKP = "_3KnieTKP"


@dataclass(frozen=True)
class Formulier:
    naam: str  # waarde van `ingrepen.detailformulier`
    voorvoegsel: str  # opslagsleutels: `<voorvoegsel><TECHNISCHE_NAAM>`
    kenmerk: str  # technische naam die in elk ingevuld formulier staat (voor de voorstellen uit eerdere ingrepen)
    bronnen: tuple[tuple[str, str | None], ...]  # (tabel in curated_form_fields, domein of None); eerste bron wint
    algemeen: str | None = None  # token in curated_form_fields.algemene_velden.domeinen (komma-gescheiden)
    cementen: bool = False
    extra_voorvoegsels: tuple[str, ...] = ()  # historische uitzonderingen (bv. `_3KnieTKPR_CA_ANESTESIE`)
    postop: bool = False  # bevat het postoperatieve blok (sleutels `CA_POSTOP_*` en `DT_DISCHARGE` zonder voorvoegsel)


# Toegelaten tabellen (de naam komt in de SQL: enkel uit deze lijst).
TABELLEN = {"thptkp", "heup", "schouder", "handpols", "knie_acl", "spine", "voetenkel"}

FORMULIEREN: dict[str, Formulier] = {
    f.naam: f
    for f in [
        Formulier(FORMULIER_KNIE_TKP, "_3KnieTKP_", "CD_IMPLANT", (("thptkp", "knieprothese"),), algemeen="Knie", cementen=True),
        Formulier(
            "_3KnieTKPRevisie", "_3KnieTKPRevisie_", "CD_REV_IMPLANT_PARTS", (("thptkp", "knieprothese"),), algemeen="Knie", cementen=True,
            extra_voorvoegsels=("_3KnieTKPR_", "_3KnieTKP_"),
        ),
        Formulier("_3HeupTHP", "_3HeupTHP_", "CD_THP_FEMO_NAME", (("thptkp", "heupprothese"), ("thptkp", "knieprothese")), algemeen="Heup", cementen=True, postop=True),
        Formulier(
            "_3HeupTHPR", "_3HeupTHPR_", "CD_REV_FEMO", (("thptkp", "heupprothese"), ("thptkp", "knieprothese")), algemeen="Heup",
            extra_voorvoegsels=("_3HeupTHP_",),
        ),
        Formulier("_3HeupTHPRSpacer", "_3HeupTHPRSpacer_", "CD_TPE_RSCT", (("thptkp", "heupprothese"),), algemeen="Heup"),
        Formulier("_3HeupArtro", "_3HeupArtro_", "CD_DIAGNOSE", (("heup", None),), algemeen="Heup", postop=True),
        Formulier("_3KnieArtro", "_3KnieArtro_", "CD_PCL_TEAR", (("knie_acl", None),), algemeen="Knie", postop=True),
        Formulier("_3PolsArtro", "_3PolsArtro_", "CA_ARTRO_PORTALS", (("handpols", None),), algemeen="Hand/Pols", postop=True),
        Formulier("_3SchouderArtro", "_3SchouderArtro_", "CD_LABRUM", (("schouder", None),), algemeen="Schouder", postop=True),
        Formulier(
            "_3SchouderInstabiliteit", "_3SchouderInstabiliteit_", "CD_INGREEP_TYPE", (("schouder", None),), algemeen="Schouder", postop=True,
            extra_voorvoegsels=("_SchouderInstabiliteit_",),
        ),
        Formulier("_3SchouderTSP", "_3SchouderTSP_", "CD_TSPA_LIMA_GLEN", (("schouder", None),), algemeen="Schouder", postop=True),
        Formulier("_3SchouderTSPR", "_3SchouderTSPR_", "CD_TSPR_LIMA_GLEN", (("schouder", None), ("thptkp", "knieprothese")), algemeen="Schouder", postop=True),
        Formulier("_3Rug", "_3Spine_", "CD_Techniek", (("spine", None),)),
        Formulier("_3IngreepDetails", "_3Algemeen_", "CA_PROCEDURE_DETAILS", (), algemeen="Algemeen", postop=True),
        Formulier("_3KnieTKPRSpacer", "_3KnieTKPRSpacer_", "CD_TPE_RSCT", (("thptkp", "knieprothese"),), algemeen="Knie"),
    ]
}

# Sleutels van het postoperatieve blok: zonder voorvoegsel, zoals de Retool-module ze bewaart.
POSTOP_VOORVOEGSELS = ("CA_", "DT_")

INGREEP_DETAILS_SQL = """
SELECT ingreep_id, patient_id, date_procedure, arts_email, detailformulier, details, procedure_key, revisie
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

# `{tabel}` komt uit TABELLEN (geen invoer van buiten). Enkel thptkp heeft een domein en een verplicht-kolom.
VELDEN_SQL = """
SELECT fields, waarden, technical_names, NULL AS verplicht
FROM curated_form_fields.{tabel}
"""
VELDEN_THPTKP_SQL = """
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


def formulier_van(naam: str) -> Formulier | None:
    return FORMULIEREN.get(naam)


def sleutel_toegelaten(formulier: Formulier, sleutel: str) -> bool:
    """Hoort deze opslagsleutel bij het formulier (eigen voorvoegsel, of het postoperatieve blok)?"""
    return sleutel.startswith((formulier.voorvoegsel, *formulier.extra_voorvoegsels)) or (formulier.postop and sleutel.startswith(POSTOP_VOORVOEGSELS))


async def ingreep_met_details(ingreep_id: int) -> dict | None:
    rijen = await tarificatie._alle(INGREEP_DETAILS_SQL, {"ingreep_id": ingreep_id})
    return rijen[0] if rijen else None


async def hoort_bij_formulier(ingreep: dict, formulier: str) -> bool:
    """Mag deze ingreep dit formulier invullen? Ja als het al gekozen is, of nog niet gekozen en een procedure het heeft."""
    if ingreep["detailformulier"] == formulier:
        return True
    if ingreep["detailformulier"]:
        return False
    return bool(await tarificatie._alle(HEEFT_FORMULIER_SQL, {"ingreep_id": ingreep["ingreep_id"], "formulier": formulier}))


def _optie(o) -> dict | None:
    """Een optie is een object {label, TechnicalCode} of (bv. uurposities '1u') gewoon een tekst."""
    if isinstance(o, dict):
        return {"label": o.get("label"), "waarde": o.get("TechnicalCode")}
    return {"label": o, "waarde": o} if isinstance(o, str) else None


def velden_json(rijen: list[dict]) -> dict[str, dict]:
    """{technische naam: {label, verplicht, opties:[{label, waarde}]}}. Bij dubbele namen wint de eerste rij."""
    uit: dict[str, dict] = {}
    for r in rijen:
        if not r["technical_names"] or r["technical_names"] in uit:
            continue
        uit[r["technical_names"]] = {"label": r["fields"], "verplicht": r["verplicht"], "opties": [o for o in map(_optie, r["waarden"] or []) if o]}
    return uit


def algemene_opties(rijen: list[dict], domein: str | None) -> dict[str, list[dict]]:
    """{veldnaam: [{label, waarde}]} voor de rijen die tot het domein behoren (domeinen is komma-gescheiden of NULL)."""
    uit: dict[str, list[dict]] = {}
    for r in sorted(rijen, key=lambda r: (r["zindex"] is None, r["zindex"] or 0)):
        domeinen = {d.strip() for d in (r["domeinen"] or "").split(",")}
        if domein in domeinen and r["fieldname"]:
            uit.setdefault(r["fieldname"], []).append({"label": r["optionlabel"], "waarde": r["optionvalue"]})
    return uit


def algemene_labels(rijen: list[dict], domein: str | None) -> dict[str, str]:
    """{veldnaam: label} voor de algemene velden van het domein (de eerste rij met een label wint)."""
    uit: dict[str, str] = {}
    for r in sorted(rijen, key=lambda r: (r["zindex"] is None, r["zindex"] or 0)):
        domeinen = {d.strip() for d in (r["domeinen"] or "").split(",")}
        if domein in domeinen and r["fieldname"] and r["fieldlabel"]:
            uit.setdefault(r["fieldname"], r["fieldlabel"])
    return uit


def cementen_json(rijen: list[dict]) -> dict[str, list[dict]]:
    uit: dict[str, list[dict]] = {lijst: [] for lijst in CEMENT_LIJSTEN}
    for r in rijen:
        if r["codelist"] in uit:
            uit[r["codelist"]].append({"label": r["label"], "waarde": r["waarde"]})
    return uit


@gecached(CACHE_SECONDEN)
async def opties(naam: str) -> dict:
    """Keuzelijsten van een formulier (de data is voor alle ziekenhuizen gelijk)."""
    f = FORMULIEREN[naam]
    velden: list[dict] = []
    for tabel, domein in f.bronnen:
        assert tabel in TABELLEN
        if tabel == "thptkp":
            velden += await tarificatie._alle(VELDEN_THPTKP_SQL, {"domein": domein})
        else:
            velden += await tarificatie._alle(VELDEN_SQL.format(tabel=tabel), {})
    algemeen = await tarificatie._alle(ALGEMENE_VELDEN_SQL, {}) if f.algemeen else []
    cementen = await tarificatie._alle(CEMENTEN_SQL, {"lijsten": list(CEMENT_LIJSTEN)}) if f.cementen else []
    return {"velden": velden_json(velden), "algemeen": algemene_opties(algemeen, f.algemeen), "algemene_labels": algemene_labels(algemeen, f.algemeen), "cementen": cementen_json(cementen)}


async def opties_knie_tkp() -> dict:
    return await opties(FORMULIER_KNIE_TKP)


async def prefills_formulier(naam: str, ingreep: dict, groep_emails: list[str]) -> dict[str, dict]:
    """Voorgestelde waarden voor een nog leeg formulier; leeg zodra er al details bewaard zijn."""
    if details_json(ingreep["details"]):
        return {}
    f = FORMULIEREN[naam]
    voorvoegsels = (f.voorvoegsel, *f.extra_voorvoegsels, *(POSTOP_VOORVOEGSELS if f.postop else ()))
    return await prefills.voor_formulier(ingreep["procedure_key"], ingreep["arts_email"] or "", groep_emails, voorvoegsels, f.voorvoegsel + f.kenmerk)


def details_json(details) -> dict:
    """Het opgeslagen jsonb-object (plat, sleutels `<voorvoegsel><naam>`); alles anders geeft een leeg formulier."""
    return details if isinstance(details, dict) else {}
