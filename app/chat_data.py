"""Chat met je data: de gegevensgereedschappen (enkel lezen) die het model aanroept.

Het model schrijft nooit SQL. Het geeft gestructureerde parameters (`ChatFilters`, een metriek, een groepering) en deze module bouwt
daar de query van uit een whitelist. De groep zit er altijd in: elke query filtert op de artsen van de groep (`emails`), dus een
ingreep van een andere groep kan nooit terugkomen. Alles is geparametriseerd; enkel kolomexpressies uit de whitelist komen in de SQL-tekst.

Er gaan nooit patiëntnummers, opnamenummers of geboortedatums naar het model: de gereedschappen geven ingreepnummers en leeftijden terug,
en brieftekst gaat door `scrub`.
"""

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.ingrepen import like_escape
from app.tarificatie import _alle

MAX_LIJST = 100  # rijen die het model te zien krijgt
MAX_EXCEL = 20000
MAX_GROEPEN = 60

FROM_SQL = """
FROM procedures_production.ingrepen g
LEFT JOIN procedures_production.patient p ON p.patient_id = g.patient_id
"""
LEEFTIJD = "EXTRACT(YEAR FROM age(g.date_procedure, p.date_of_birth))"
HEEFT_BRIEF = "EXISTS (SELECT 1 FROM procedures_production.aibrieven_ingrepen a WHERE a.ingreep_id = g.ingreep_id)"
# Eén rij per (ingreep, procedure): de procedurelijst van een ingreep kan dezelfde key meermaals bevatten (zijde, stralen).
PROCEDURE_JOIN = """
JOIN (SELECT DISTINCT ingreep_id, procedure_key, procedure_name FROM procedures_production.procedures_ingrepen_autoid) pr
  ON pr.ingreep_id = g.ingreep_id
"""
PROCEDURES_PER_INGREEP = """
LEFT JOIN (SELECT ingreep_id, string_agg(DISTINCT procedure_name, '; ') AS procedures
           FROM procedures_production.procedures_ingrepen_autoid GROUP BY ingreep_id) pn ON pn.ingreep_id = g.ingreep_id
"""

LEEFTIJDSKLASSEN = ["<20", "20-39", "40-59", "60-69", "70-79", "80+"]
LEEFTIJDSKLASSE_SQL = (
    f"CASE WHEN p.date_of_birth IS NULL THEN NULL WHEN {LEEFTIJD} < 20 THEN '<20' WHEN {LEEFTIJD} < 40 THEN '20-39' "
    f"WHEN {LEEFTIJD} < 60 THEN '40-59' WHEN {LEEFTIJD} < 70 THEN '60-69' WHEN {LEEFTIJD} < 80 THEN '70-79' ELSE '80+' END"
)

# Whitelist: wat het model mag kiezen -> SQL-expressie (en of de procedure-join nodig is).
GROEPERINGEN = {
    "domein": "g.domein",
    "jaar": "EXTRACT(YEAR FROM g.date_procedure)::int",
    "maand": "to_char(g.date_procedure, 'YYYY-MM')",
    "kwartaal": "to_char(g.date_procedure, 'YYYY') || '-K' || EXTRACT(QUARTER FROM g.date_procedure)::int",
    "arts": "g.arts_email",
    "verblijf": "g.ambulant_gehospitaliseerd",
    "lateraliteit": "g.lateraliteit",
    "geslacht": "p.geslacht",
    "leeftijdsklasse": LEEFTIJDSKLASSE_SQL,
    "procedure": "pr.procedure_name",
    "revisie": "g.revisie",
    "infectie": "g.infectie",
}
VARIABELEN = {"leeftijd": LEEFTIJD, "gewicht": "p.gewicht", "lengte": "p.lengte", "bmi": "NULLIF(p.bmi, 'NaN'::float)"}
METRIEKEN = ("aantal", "gemiddelde", "mediaan", "minimum", "maximum")
TIJDGROEPEN = {"jaar", "maand", "kwartaal"}  # chronologisch sorteren; de rest op aantal


class ChatFilters(BaseModel):
    """Een cohort: alle voorwaarden zijn EN. Leeg veld = geen voorwaarde. `arts_emails` zijn e-mailadressen uit de groep."""

    van: date | None = None
    tot: date | None = None
    domeinen: list[str] = Field(default_factory=list, max_length=12)
    procedure_keys: list[str] = Field(default_factory=list, max_length=40)
    arts_emails: list[str] = Field(default_factory=list, max_length=40)
    lateraliteit: Literal["Links", "Rechts", "Bilateraal"] | None = None
    verblijf: Literal["Ambulant", "Gehospitaliseerd"] | None = None
    geslacht: Literal["man", "vrouw"] | None = None
    leeftijd_min: int | None = Field(default=None, ge=0, le=120)
    leeftijd_max: int | None = Field(default=None, ge=0, le=120)
    revisie: bool | None = None
    infectie: bool | None = None
    comorbiditeit: str | None = Field(default=None, max_length=60)
    met_brief: bool | None = None


def bouw_where(f: ChatFilters, emails: list[str]) -> tuple[str, dict]:
    """De WHERE-tekst (zonder het woord WHERE) en parameters. De groepsfilter (`emails`) staat er altijd in."""
    delen = ["g.arts_email = ANY(%(emails)s)"]
    params: dict = {"emails": emails}
    if f.arts_emails:
        # Enkel artsen van de groep: een vreemd adres snijdt de groepslijst leeg en geeft dus niets terug.
        delen.append("g.arts_email = ANY(%(arts)s)")
        params["arts"] = [e.lower() for e in f.arts_emails]
    if f.van:
        delen.append("g.date_procedure >= %(van)s")
        params["van"] = f.van
    if f.tot:
        delen.append("g.date_procedure <= %(tot)s")
        params["tot"] = f.tot
    if f.domeinen:
        delen.append("g.domein = ANY(%(domeinen)s)")
        params["domeinen"] = f.domeinen
    if f.procedure_keys:
        delen.append(
            "EXISTS (SELECT 1 FROM procedures_production.procedures_ingrepen_autoid i "
            "WHERE i.ingreep_id = g.ingreep_id AND i.procedure_key = ANY(%(keys)s))"
        )
        params["keys"] = f.procedure_keys
    if f.lateraliteit:
        delen.append("g.lateraliteit = %(lateraliteit)s")
        params["lateraliteit"] = f.lateraliteit
    if f.verblijf:
        delen.append("g.ambulant_gehospitaliseerd = %(verblijf)s")
        params["verblijf"] = f.verblijf
    if f.geslacht:
        delen.append("p.geslacht = %(geslacht)s")
        params["geslacht"] = f.geslacht
    if f.leeftijd_min is not None:
        delen.append(f"{LEEFTIJD} >= %(leeftijd_min)s")
        params["leeftijd_min"] = f.leeftijd_min
    if f.leeftijd_max is not None:
        delen.append(f"{LEEFTIJD} <= %(leeftijd_max)s")
        params["leeftijd_max"] = f.leeftijd_max
    # revisie/infectie staan als tekst 'true'/'false' (zoals Retool); alles behalve 'true' telt als nee.
    for naam, waarde in (("revisie", f.revisie), ("infectie", f.infectie)):
        if waarde is True:
            delen.append(f"g.{naam} = 'true'")
        elif waarde is False:
            delen.append(f"g.{naam} IS DISTINCT FROM 'true'")
    if f.comorbiditeit and f.comorbiditeit.strip():
        delen.append("g.comorbiditeiten ILIKE %(comorbiditeit)s")
        params["comorbiditeit"] = "%" + like_escape(f.comorbiditeit.strip()) + "%"
    if f.met_brief is True:
        delen.append(HEEFT_BRIEF)
    elif f.met_brief is False:
        delen.append("NOT " + HEEFT_BRIEF)
    return " AND ".join(delen), params


def beschrijf(f: ChatFilters, namen: dict[str, str], procedure_namen: dict[str, str] | None = None) -> list[str]:
    """De filters als leesbare regels (voor 'Hoe is dit berekend' en het logboek)."""
    regels = []
    if f.van or f.tot:
        regels.append(f"Periode: {f.van.isoformat() if f.van else '…'} t.e.m. {f.tot.isoformat() if f.tot else '…'}")
    if f.domeinen:
        regels.append("Domein: " + ", ".join(f.domeinen))
    if f.procedure_keys:
        bekend = procedure_namen or {}
        regels.append("Procedures: " + ", ".join(bekend.get(k, k) for k in f.procedure_keys))
    if f.arts_emails:
        regels.append("Arts: " + ", ".join(namen.get(e.lower(), "onbekend") for e in f.arts_emails))
    for label, waarde in (("Zijde", f.lateraliteit), ("Verblijf", f.verblijf), ("Geslacht", f.geslacht)):
        if waarde:
            regels.append(f"{label}: {waarde}")
    if f.leeftijd_min is not None or f.leeftijd_max is not None:
        regels.append(f"Leeftijd: {f.leeftijd_min if f.leeftijd_min is not None else '…'} tot {f.leeftijd_max if f.leeftijd_max is not None else '…'}")
    if f.revisie is not None:
        regels.append("Revisie: " + ("ja" if f.revisie else "nee"))
    if f.infectie is not None:
        regels.append("Infectie: " + ("ja" if f.infectie else "nee"))
    if f.comorbiditeit:
        regels.append(f"Comorbiditeit bevat: {f.comorbiditeit}")
    if f.met_brief is not None:
        regels.append("Met AI-brief" if f.met_brief else "Zonder AI-brief")
    return regels


def kies_artsen(namen: dict[str, str], opgegeven: list[str]) -> tuple[list[str], list[str]]:
    """Zet namen of adressen die het model opgaf om naar e-mailadressen van de groep. Geeft (adressen, niet gevonden).
    Een naam telt als alle woorden erin voorkomen ('Vandenabeele' of 'Pieter Vandenabeele'); meerdere treffers = allemaal."""
    gevonden: list[str] = []
    mislukt: list[str] = []
    for tekst in opgegeven:
        zoek = tekst.strip().casefold()
        if not zoek:
            continue
        treffers = [e for e, n in namen.items() if zoek == e.casefold() or all(w in (n or "").casefold() for w in zoek.split())]
        if not treffers:
            mislukt.append(tekst)
        gevonden += [e for e in treffers if e not in gevonden]
    return gevonden, mislukt


# ---------------------------------------------------------------------------------------------------------------------------
# Tellen en aggregeren

def bouw_aggregatie(f: ChatFilters, emails: list[str], metriek: str, variabele: str | None, groepeer_per: str | None) -> tuple[str, dict]:
    """De query voor `aggregeer`; een onbekende metriek, variabele of groepering is een ValueError (het model krijgt de melding terug)."""
    if metriek not in METRIEKEN:
        raise ValueError(f"Onbekende metriek '{metriek}'. Kies uit: {', '.join(METRIEKEN)}.")
    if groepeer_per and groepeer_per not in GROEPERINGEN:
        raise ValueError(f"Onbekende groepering '{groepeer_per}'. Kies uit: {', '.join(GROEPERINGEN)}.")
    if metriek != "aantal" and variabele not in VARIABELEN:
        raise ValueError(f"Voor '{metriek}' is een variabele nodig. Kies uit: {', '.join(VARIABELEN)}.")
    where, params = bouw_where(f, emails)
    kolommen = ["count(DISTINCT g.ingreep_id) AS aantal"]
    if metriek != "aantal":
        x = VARIABELEN[variabele]  # type: ignore[index]
        kolommen.append(f"count({x}) AS n_waarden")
        kolommen.append({
            "gemiddelde": f"avg({x})::float AS waarde",
            "mediaan": f"percentile_cont(0.5) WITHIN GROUP (ORDER BY {x})::float AS waarde",
            "minimum": f"min({x})::float AS waarde",
            "maximum": f"max({x})::float AS waarde",
        }[metriek])
    join = PROCEDURE_JOIN if groepeer_per == "procedure" else ""
    if groepeer_per:
        sql = (f"SELECT {GROEPERINGEN[groepeer_per]} AS groep, {', '.join(kolommen)} {FROM_SQL} {join} WHERE {where} "
               f"GROUP BY 1 ORDER BY {'1' if groepeer_per in TIJDGROEPEN else 'aantal DESC, 1'} LIMIT {MAX_GROEPEN}")
    else:
        sql = f"SELECT NULL::text AS groep, {', '.join(kolommen)} {FROM_SQL} WHERE {where}"
    return sql, params


async def tel_ingrepen(f: ChatFilters, emails: list[str]) -> int:
    where, params = bouw_where(f, emails)
    return (await _alle(f"SELECT count(*) AS n {FROM_SQL} WHERE {where}", params))[0]["n"]


async def aggregeer(f: ChatFilters, emails: list[str], namen: dict[str, str], metriek: str, variabele: str | None, groepeer_per: str | None) -> dict:
    sql, params = bouw_aggregatie(f, emails, metriek, variabele, groepeer_per)
    rijen = await _alle(sql, params)
    uit = []
    for r in rijen:
        groep = r["groep"]
        if groepeer_per == "arts":
            groep = namen.get((groep or "").lower(), groep)
        rij = {"groep": "onbekend" if groep is None and groepeer_per else groep, "aantal_ingrepen": r["aantal"]}
        if metriek != "aantal":
            rij["waarde"] = round(r["waarde"], 1) if r["waarde"] is not None and r["waarde"] == r["waarde"] else None  # NaN bestaat niet in JSON
            rij["aantal_met_waarde"] = r["n_waarden"]
        uit.append(rij)
    if groepeer_per == "leeftijdsklasse":
        uit.sort(key=lambda r: LEEFTIJDSKLASSEN.index(r["groep"]) if r["groep"] in LEEFTIJDSKLASSEN else 99)
    totaal = await tel_ingrepen(f, emails)
    resultaat: dict = {"totaal_ingrepen_in_cohort": totaal, "rijen": uit}
    if groepeer_per == "procedure":
        resultaat["opmerking"] = "Een ingreep met meerdere procedures telt bij elke procedure mee; de rijen zijn dus niet optelbaar."
    if len(rijen) >= MAX_GROEPEN:
        resultaat["opmerking"] = f"Enkel de eerste {MAX_GROEPEN} groepen worden getoond."
    return resultaat


# ---------------------------------------------------------------------------------------------------------------------------
# Lijsten en Excel

LIJST_SQL = """
SELECT g.ingreep_id, g.date_procedure, g.arts_email, g.domein, g.lateraliteit, g.ambulant_gehospitaliseerd AS verblijf, g.revisie, g.infectie,
       p.geslacht, {leeftijd} AS leeftijd, {heeft_brief} AS heeft_brief, pn.procedures, count(*) OVER () AS totaal
{from_sql} {procedures}
WHERE {where}
ORDER BY g.date_procedure DESC, g.ingreep_id DESC
LIMIT {limiet}
"""


async def lijst(f: ChatFilters, emails: list[str], namen: dict[str, str], limiet: int = 25) -> dict:
    limiet = max(1, min(limiet, MAX_LIJST))
    where, params = bouw_where(f, emails)
    rijen = await _alle(LIJST_SQL.format(leeftijd=LEEFTIJD, heeft_brief=HEEFT_BRIEF, from_sql=FROM_SQL, procedures=PROCEDURES_PER_INGREEP, where=where, limiet=limiet), params)
    return {
        "totaal": rijen[0]["totaal"] if rijen else 0,
        "getoond": len(rijen),
        "ingrepen": [
            {
                "ingreep_id": r["ingreep_id"], "datum": r["date_procedure"].isoformat() if r["date_procedure"] else None,
                "arts": namen.get((r["arts_email"] or "").lower()), "domein": r["domein"], "procedures": r["procedures"],
                "zijde": r["lateraliteit"], "verblijf": r["verblijf"], "geslacht": r["geslacht"],
                "leeftijd": int(r["leeftijd"]) if r["leeftijd"] is not None else None,
                "revisie": r["revisie"] == "true", "infectie": r["infectie"] == "true", "heeft_brief": r["heeft_brief"],
            }
            for r in rijen
        ],
    }


EXCEL_SQL = """
SELECT g.ingreep_id, g.date_procedure, g.arts_email, g.domein, pn.procedures, g.lateraliteit, g.ambulant_gehospitaliseerd AS verblijf,
       g.campus_naam, p.geslacht, {leeftijd} AS leeftijd, p.gewicht, p.lengte, NULLIF(p.bmi, 'NaN'::float) AS bmi, p.asa_klasse, g.revisie, g.infectie, g.comorbiditeiten,
       {heeft_brief} AS heeft_brief {extra}
{from_sql} {procedures} {brief_join}
WHERE {where}
ORDER BY g.date_procedure DESC, g.ingreep_id DESC
LIMIT {limiet}
"""

EXCEL_KOLOMMEN = [
    ("ingreep_id", "Ingreepnummer"), ("date_procedure", "Datum"), ("arts", "Arts"), ("domein", "Domein"), ("procedures", "Procedures"),
    ("lateraliteit", "Zijde"), ("verblijf", "Verblijf"), ("campus_naam", "Campus"), ("geslacht", "Geslacht"), ("leeftijd", "Leeftijd bij ingreep"),
    ("gewicht", "Gewicht (kg)"), ("lengte", "Lengte (cm)"), ("bmi", "BMI"), ("asa_klasse", "ASA"), ("revisie", "Revisie"), ("infectie", "Infectie"),
    ("comorbiditeiten", "Comorbiditeiten"), ("heeft_brief", "Heeft AI-brief"),
]


async def excel_rijen(f: ChatFilters, emails: list[str], namen: dict[str, str], met_brief: bool, met_patientnummer: bool) -> list[dict]:
    """Eén rij per ingreep voor de Excel-export. Standaard zonder patiëntnummer en geboortedatum."""
    where, params = bouw_where(f, emails)
    extra = ""
    brief_join = ""
    if met_patientnummer:
        extra += ", g.patient_id"
    if met_brief:
        extra += ", ab.aibrief"
        brief_join = "LEFT JOIN procedures_production.aibrieven_ingrepen ab ON ab.ingreep_id = g.ingreep_id"
    sql = EXCEL_SQL.format(leeftijd=LEEFTIJD, heeft_brief=HEEFT_BRIEF, extra=extra, from_sql=FROM_SQL, procedures=PROCEDURES_PER_INGREEP,
                           brief_join=brief_join, where=where, limiet=MAX_EXCEL)
    rijen = await _alle(sql, params)
    for r in rijen:
        r["arts"] = namen.get((r["arts_email"] or "").lower(), r["arts_email"])
        r["leeftijd"] = int(r["leeftijd"]) if r["leeftijd"] is not None else None
        r["heeft_brief"] = "ja" if r["heeft_brief"] else "nee"
        r["revisie"] = "ja" if r["revisie"] == "true" else "nee"
        r["infectie"] = "ja" if r["infectie"] == "true" else "nee"
    return rijen


# ---------------------------------------------------------------------------------------------------------------------------
# Brieven lezen (altijd door `scrub`)

BRIEVEN_SQL = """
SELECT a.ingreep_id, a.aibrief, g.date_procedure, g.domein, g.arts_email, pn.procedures, g.patient_id, p.date_of_birth
FROM (SELECT DISTINCT ON (ingreep_id) ingreep_id, aibrief FROM procedures_production.aibrieven_ingrepen
      WHERE ingreep_id = ANY(%(ids)s) ORDER BY ingreep_id, date_entry DESC) a  -- de recentste brief, zoals brief.BRIEF_SQL
JOIN procedures_production.ingrepen g ON g.ingreep_id = a.ingreep_id
LEFT JOIN procedures_production.patient p ON p.patient_id = g.patient_id
{procedures}
WHERE a.ingreep_id = ANY(%(ids)s) AND g.arts_email = ANY(%(emails)s)
"""

MAANDEN = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september", "oktober", "november", "december"]


def geboortedatum_patroon(d: date) -> re.Pattern:
    """Alle schrijfwijzen van één geboortedatum: 05/03/1950, 5-3-1950, 05.03.1950, 1950-03-05, 5 maart 1950, 5 mrt 1950."""
    dag, maand = rf"0?{d.day}", rf"0?{d.month}"
    naam = MAANDEN[d.month - 1]
    alternatieven = [
        rf"{dag}\s*[/.\-]\s*{maand}\s*[/.\-]\s*{d.year}", rf"{d.year}\s*[/.\-]\s*{maand}\s*[/.\-]\s*{dag}",
        rf"{dag}\s+(?:{naam}|{naam[:3]}\.?)\s+{d.year}",
    ]
    return re.compile(r"(?<!\d)(?:" + "|".join(alternatieven) + r")(?!\d)", re.I)


def scrub(tekst: str, patient_id: str | None = None, geboortedatum: date | None = None) -> str:
    """Haalt wat een patiënt herleidbaar maakt uit tekst die naar het model gaat: het patiëntnummer van deze ingreep, zijn geboortedatum
    (in alle schrijfwijzen), lange cijferreeksen (rijksregister-, patiënt- en opnamenummers) en e-mailadressen."""
    if patient_id and len(patient_id) >= 4:
        tekst = tekst.replace(patient_id, "[patiëntnummer]")
    if geboortedatum:
        tekst = geboortedatum_patroon(geboortedatum).sub("[geboortedatum]", tekst)
    tekst = re.sub(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b", "[e-mail]", tekst)
    return re.sub(r"\d(?:[\d .\-]{6,}\d)", lambda m: "[nummer]" if sum(c.isdigit() for c in m.group()) >= 8 else m.group(), tekst)


async def lees_brieven(ids: list[int], emails: list[str], namen: dict[str, str], max_tekens: int = 6000) -> list[dict]:
    """De bewaarde brieven van deze ingrepen (enkel van de groep), gescrubd."""
    rijen = await _alle(BRIEVEN_SQL.format(procedures=PROCEDURES_PER_INGREEP), {"ids": ids[:12], "emails": emails})
    uit = []
    for r in sorted(rijen, key=lambda r: ids.index(r["ingreep_id"])):
        uit.append({
            "ingreep_id": r["ingreep_id"], "datum": r["date_procedure"].isoformat() if r["date_procedure"] else None,
            "arts": namen.get((r["arts_email"] or "").lower()), "domein": r["domein"], "procedures": r["procedures"],
            "brief": scrub((r["aibrief"] or "")[:max_tekens], r["patient_id"], r["date_of_birth"].date() if r["date_of_birth"] else None),
        })
    return uit


DOMEINEN_SQL = """
SELECT g.domein, count(*) AS n FROM procedures_production.ingrepen g
WHERE g.arts_email = ANY(%(emails)s) AND g.domein IS NOT NULL AND g.domein <> ''
GROUP BY 1 ORDER BY 2 DESC
"""


async def domeinen(emails: list[str]) -> list[str]:
    return [r["domein"] for r in await _alle(DOMEINEN_SQL, {"emails": emails})]
