"""Detailformulieren (stap 2 van de registratie): één generieke API voor alle formulieren (`_3KnieTKP`, `_3HeupTHP`, …).

Per formulier staat in `FORMULIEREN` waar de keuzelijsten staan en welke sleutels in `ingrepen.details` horen.
De indeling, labels en regels zitten in de frontend. Opslaan zit in app/opslag.py.
"""

from dataclasses import dataclass

from app import prefills, tarificatie
from app.formulier_override import formulier_voor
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
    algemeen_per_procedure: bool = False  # opties van de algemene velden volgen het domein en de procedure_key van de ingreep (zoals Retool)
    kenmerk_kaal: bool = False  # `kenmerk` staat zonder voorvoegsel in de data (peroperatieve `CA_*`-sleutels, zoals in de Retool-module)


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
        Formulier("_3IngreepDetails", "_3Algemeen_", "CA_DECUBITUS", (), algemeen="Algemeen", postop=True, kenmerk_kaal=True, algemeen_per_procedure=True),
        Formulier(
            "_3DuimCMC", "_3DuimCMC_", "CD_IMPLANT", (("handpols", None),), algemeen="Hand/Pols", postop=True, algemeen_per_procedure=True,
        ),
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

# Detailformulieren van de getarificeerde procedures (nodig zolang `detailformulier` nog niet ingevuld is)
PROCEDURE_FORMULIEREN_SQL = """
SELECT i.procedure_key, c.detail_formulier
FROM procedures_production.procedures_ingrepen_autoid i
LEFT JOIN curated_form_fields.procedures c ON c.procedure_key = i.procedure_key
WHERE i.ingreep_id = %(ingreep_id)s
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

# Maten van de knie-TKP per prothese (zoals Retool `GetTKPFilteredSizes`): per prothese (`parent_value`) een eigen lijst; een prothese zonder
# eigen lijst valt terug op de algemene lijst in `thptkp`. Enkel actieve opties; `order` is soms tekst.
MATEN_PROCEDURES = ("609588000", "90827004", "27748003")
MATEN_VELDEN = ("CD_FEMO_SIZE", "CD_TIB_SIZE", "CD_PTR_SIZE")
MATEN_SQL = """
SELECT options_key, parent_value, label, value,
       CASE WHEN "order" ~ '^[0-9]+$' THEN "order"::integer ELSE 9999 END AS volgorde
FROM curated_form_fields.generic_options
WHERE procedure_key = ANY(%(procedures)s) AND options_key = ANY(%(velden)s) AND LOWER(enabled) = 'true' AND parent_value IS NOT NULL
ORDER BY options_key, parent_value, volgorde
"""

ALGEMENE_VELDEN_SQL = """
SELECT fieldname, fieldlabel, optionlabel, optionvalue, domeinen, procedure_key, zindex
FROM curated_form_fields.algemene_velden
"""

PROCEDURE_DOMEINEN_SQL = """
SELECT DISTINCT domein
FROM curated_form_fields.procedures
WHERE procedure_key = ANY(%(keys)s) AND domein IS NOT NULL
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
    rijen = await tarificatie._alle(PROCEDURE_FORMULIEREN_SQL, {"ingreep_id": ingreep["ingreep_id"]})
    return any(formulier_voor(r["procedure_key"], r["detail_formulier"]) == formulier for r in rijen)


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


def _volgorde(r: dict) -> tuple:
    """Zoals Retool: eerst `zindex` (leeg = achteraan), dan alfabetisch op label."""
    return (r["zindex"] is None, r["zindex"] or 0, (r["optionlabel"] or "").casefold())


def _hoort_bij(r: dict, domeinen: set[str], procedure_keys: set[str] | None) -> bool:
    """Behoort een rij van `algemene_velden` tot een van de domeinen en (indien opgegeven) tot een van de procedures?

    `procedure_key` leeg = geldt voor elke procedure; anders een door komma's gescheiden lijst.
    """
    if not r["fieldname"] or not domeinen & {d.strip() for d in (r["domeinen"] or "").split(",")}:
        return False
    sleutels = {k.strip() for k in (r.get("procedure_key") or "").split(",") if k.strip()}
    return procedure_keys is None or not sleutels or bool(sleutels & procedure_keys)


def algemene_opties(rijen: list[dict], domein: str | set[str] | None, procedure_keys: set[str] | None = None) -> dict[str, list[dict]]:
    """{veldnaam: [{label, waarde}]} voor de rijen die tot het domein behoren (domeinen is komma-gescheiden of NULL).

    Met `procedure_keys` vallen ook de rijen af die enkel voor andere procedures gelden.
    """
    domeinen = {domein} if isinstance(domein, str) else set(domein or ())
    uit: dict[str, list[dict]] = {}
    for r in sorted(rijen, key=_volgorde):
        if _hoort_bij(r, domeinen, procedure_keys):
            uit.setdefault(r["fieldname"], []).append({"label": r["optionlabel"], "waarde": r["optionvalue"]})
    return uit


def algemene_labels(rijen: list[dict], domein: str | set[str] | None, procedure_keys: set[str] | None = None) -> dict[str, str]:
    """{veldnaam: label} voor de algemene velden van het domein (de eerste rij met een label wint)."""
    domeinen = {domein} if isinstance(domein, str) else set(domein or ())
    uit: dict[str, str] = {}
    for r in sorted(rijen, key=_volgorde):
        if r["fieldlabel"] and _hoort_bij(r, domeinen, procedure_keys):
            uit.setdefault(r["fieldname"], r["fieldlabel"])
    return uit


def cementen_json(rijen: list[dict]) -> dict[str, list[dict]]:
    uit: dict[str, list[dict]] = {lijst: [] for lijst in CEMENT_LIJSTEN}
    for r in rijen:
        if r["codelist"] in uit:
            uit[r["codelist"]].append({"label": r["label"], "waarde": r["waarde"]})
    return uit


@gecached(CACHE_SECONDEN)
async def algemene_velden_rijen() -> list[dict]:
    return await tarificatie._alle(ALGEMENE_VELDEN_SQL, {})


@gecached(CACHE_SECONDEN)
async def procedure_domeinen(keys: tuple[str, ...]) -> set[str]:
    return {r["domein"] for r in await tarificatie._alle(PROCEDURE_DOMEINEN_SQL, {"keys": list(keys)})}


async def algemene_opties_voor_procedures(f: Formulier, keys: list[str]) -> dict:
    """De algemene opties en labels van een formulier met `algemeen_per_procedure`: het domein en de procedure_key komen van de ingreep.

    Zonder bekend domein valt het terug op het vaste domein van het formulier.
    """
    rijen = await algemene_velden_rijen()
    domeinen = await procedure_domeinen(tuple(sorted(set(keys)))) if keys else set()
    domeinen = domeinen or {f.algemeen}
    sleutels = set(keys)
    return {"algemeen": algemene_opties(rijen, domeinen, sleutels), "algemene_labels": algemene_labels(rijen, domeinen, sleutels)}


def maten_json(rijen: list[dict]) -> dict[str, dict[str, list[dict]]]:
    """{veld: {prothese: [{label, waarde}]}}, in de volgorde van de rijen (SQL sorteert al)."""
    uit: dict[str, dict[str, list[dict]]] = {}
    for r in rijen:
        uit.setdefault(r["options_key"], {}).setdefault(r["parent_value"], []).append({"label": r["label"], "waarde": r["value"]})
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
    uit = {"velden": velden_json(velden), "algemeen": algemene_opties(algemeen, f.algemeen), "algemene_labels": algemene_labels(algemeen, f.algemeen), "cementen": cementen_json(cementen)}
    if naam == "_3KnieTKP":
        uit["maten"] = maten_json(await tarificatie._alle(MATEN_SQL, {"procedures": list(MATEN_PROCEDURES), "velden": list(MATEN_VELDEN)}))
    return uit


async def prefills_formulier(naam: str, ingreep: dict, groep_emails: list[str]) -> dict[str, dict]:
    """Voorgestelde waarden voor een nog leeg formulier; leeg zodra er al details bewaard zijn."""
    if details_json(ingreep["details"]):
        return {}
    f = FORMULIEREN[naam]
    voorvoegsels = (f.voorvoegsel, *f.extra_voorvoegsels, *(POSTOP_VOORVOEGSELS if f.postop else ()))
    kenmerk = f.kenmerk if f.kenmerk_kaal else f.voorvoegsel + f.kenmerk
    return await prefills.voor_formulier(ingreep["procedure_key"], ingreep["arts_email"] or "", groep_emails, voorvoegsels, kenmerk)


def details_json(details) -> dict:
    """Het opgeslagen jsonb-object (plat, sleutels `<voorvoegsel><naam>`); alles anders geeft een leeg formulier."""
    return details if isinstance(details, dict) else {}
