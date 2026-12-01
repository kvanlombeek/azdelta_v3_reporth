"""Dagoverzicht: alles wat op één dag gepland, geannuleerd of geregistreerd is, voor de hele groep, in vier secties.

1. Geplande ingrepen, nog niet geregistreerd: de planning (`patient.geplande_procedure`) zonder ingreep tot 1 dag ervoor of
   erna (zelfde "gerapporteerd"-regel als de weekplanning); campus, zaal en arts uit de planning.
2. Geannuleerde ingrepen: `verwijderde_planningen` van die dag. De planning zelf wordt bij een annulatie leeggemaakt en niet
   bewaard (zoals Retool), dus enkel de reden, wie annuleerde en wanneer (Retool-annulaties hebben geen reden of gebruiker).
3. Geplande ingrepen, reeds geregistreerd, en 4. ongeplande ingrepen, reeds geregistreerd: de ingrepen met `date_procedure`
   op die dag van de artsen van de groep, enkel met de geregistreerde gegevens (campus, arts, regio, lateraliteit, procedures).
   Een zaal of starttijd wordt niet geregistreerd en staat er dus niet bij.

Ongepland = de planning van de patiënt (tot 1 dag van de ingreep) is de minimale planning van Zoek patiënt: geen zaal en geen
omschrijving. `patient.geplande_procedure` bevat enkel de laatste planning: is die intussen overschreven, dan telt de ingreep
als gepland (zonder schemawijziging is dat niet te achterhalen).

Alleen lezen. Alle artsen van de groep mogen dit zien (zelfde regel als de historiek); de ortho_group is de enige grens: de
planningen en annulaties via `patient.ortho_group`, de ingrepen via de artsen van de groep (een ingreep heeft geen ortho_group).
Het patiëntnummer en de geboortedatum gaan bewust niet mee: een overzicht per zaal heeft ze niet nodig.
"""

from datetime import date, datetime, timedelta, timezone
from itertools import groupby

from psycopg.rows import dict_row

from app import db
from app.planning import PLANNING_KOLOMMEN, TZ, tijd
from app.tarificatie import LATERALITEIT

# Zelfde datumfilter als de weekplanning (ISO-tekst, zodat idx_patient_date_procedure bruikbaar blijft).
DAG_SQL = f"""
SELECT {PLANNING_KOLOMMEN},
    p.geplande_procedure->>'campus' AS campus_code,
    lower(p.geplande_procedure->>'arts_email') AS arts_email,
    p.geplande_procedure->>'domein' AS domein,
    p.geplande_procedure->>'lateraliteit' AS lateraliteit
FROM procedures_production.patient p
WHERE p.ortho_group = %(ortho_group)s
  AND p.geplande_procedure->>'date_procedure' >= %(van)s
  AND p.geplande_procedure->>'date_procedure' < %(tot)s
"""

# Ingrepen van de patiënten met een planning die dag: enkel om te weten of de planning al geregistreerd is.
INGREPEN_VAN_PATIENTEN_SQL = """
SELECT patient_id, date_procedure
FROM procedures_production.ingrepen
WHERE patient_id = ANY(%(patient_ids)s)
"""

# De geregistreerde ingrepen van de dag (secties 3 en 4). Isolatie via de artsen van de groep, zoals ingrepen.INGREPEN_SQL.
GEREGISTREERD_SQL = """
SELECT ingreep_id, patient_id, date_procedure, arts_email, arts, campus_code, campus_naam, domein, lateraliteit,
       user_retool, imported
FROM procedures_production.ingrepen
WHERE arts_email = ANY(%(emails)s) AND date_procedure = %(dag)s
"""

# De huidige planning van de patiënten van die ingrepen (enkel binnen de groep): gepland of ongepland?
PLANNING_VAN_PATIENTEN_SQL = """
SELECT patient_id,
    p.geplande_procedure->>'date_procedure' AS datum,
    p.geplande_procedure->>'operatie_zaal' AS zaal,
    p.geplande_procedure->>'beschrijving' AS beschrijving
FROM procedures_production.patient p
WHERE p.ortho_group = %(ortho_group)s AND p.patient_id = ANY(%(patient_ids)s)
"""

# Procedurenamen en het begin van de snelle notitie per rij (enkel om te weten of er een is; "enkel witruimte" telt niet, in Python).
PROCEDURES_SQL = """
SELECT ingreep_id, procedure_name, left(notitie, 50) AS notitie_begin
FROM procedures_production.procedures_ingrepen_autoid
WHERE ingreep_id = ANY(%(ids)s)
ORDER BY procedure_id
"""

GEANNULEERD_SQL = """
SELECT v.date_entry, v.reden, v.geannuleerd_door
FROM procedures_production.verwijderde_planningen v
JOIN procedures_production.patient p ON p.patient_id = v.patient_id
WHERE p.ortho_group = %(ortho_group)s AND v.date_procedure = %(dag)s
"""

# Per ingreep: is er een detailformulier ingevuld (de spiegel in `ingrepen.details` of details op een procedurerij) en een bewaarde brief?
# Gewone filters zonder functies op de brieftekst; "enkel witruimte" wordt in Python afgevangen (zie ingrepen.BRIEVEN_SQL).
DETAILS_SQL = """
SELECT ingreep_id FROM procedures_production.ingrepen
WHERE ingreep_id = ANY(%(ids)s) AND details IS NOT NULL AND details::text <> '{}'
UNION
SELECT ingreep_id FROM procedures_production.procedures_ingrepen_autoid
WHERE ingreep_id = ANY(%(ids)s) AND details IS NOT NULL AND details::text <> '{}'
"""
BRIEVEN_SQL = """
SELECT ingreep_id, left(aibrief, 500) AS begin
FROM procedures_production.aibrieven_ingrepen
WHERE ingreep_id = ANY(%(ids)s) AND aibrief <> ''
"""

ONBEKENDE_CAMPUS = "Campus onbekend"
ONBEKENDE_ZAAL = "Zaal onbekend"
ONBEKENDE_ARTS = "Arts onbekend"

REDENEN = {"niet_opgedaagd": "Patiënt niet opgedaagd", "geannuleerd": "Ingreep geannuleerd", "andere": "Andere reden"}


async def _alle(cur, sql: str, params: dict) -> list[dict]:
    await cur.execute(sql, params)
    return await cur.fetchall()


async def gegevens_van_dag(ortho_group: str, emails: list[str], dag: date) -> dict:
    """Ruwe rijen voor `groepeer`: planningen, geregistreerde ingrepen (met procedures, details, brief) en annulaties."""
    params = {"ortho_group": ortho_group, "van": dag.isoformat(), "tot": (dag + timedelta(days=1)).isoformat(), "dag": dag}
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor(row_factory=dict_row)
        planningen = await _alle(cur, DAG_SQL, params)
        ingrepen_planning = []
        if planningen:
            ingrepen_planning = await _alle(cur, INGREPEN_VAN_PATIENTEN_SQL, {"patient_ids": sorted({r["patient_id"] for r in planningen})})
        geregistreerd = await _alle(cur, GEREGISTREERD_SQL, {"emails": emails, "dag": dag}) if emails else []
        planning_ingrepen, procedures, details, brieven = [], [], set(), set()
        if geregistreerd:
            ids = sorted(i["ingreep_id"] for i in geregistreerd)
            patient_ids = sorted({i["patient_id"] for i in geregistreerd})
            planning_ingrepen = await _alle(cur, PLANNING_VAN_PATIENTEN_SQL, {"ortho_group": ortho_group, "patient_ids": patient_ids})
            procedures = await _alle(cur, PROCEDURES_SQL, {"ids": ids})
            details = {r["ingreep_id"] for r in await _alle(cur, DETAILS_SQL, {"ids": ids})}
            brieven = {r["ingreep_id"] for r in await _alle(cur, BRIEVEN_SQL, {"ids": ids}) if (r["begin"] or "").strip()}
        geannuleerd = await _alle(cur, GEANNULEERD_SQL, params)
    return {
        "open": open_planningen(planningen, ingrepen_planning),
        "geregistreerd": verrijk(geregistreerd, planning_ingrepen, procedures, details, brieven),
        "geannuleerd": geannuleerd,
    }


def _dagen_verschil(a: date, b: date) -> int:
    return abs((a - b).days)


def _datum(tekst: str | None) -> date | None:
    try:
        return date.fromisoformat((tekst or "")[:10])
    except ValueError:
        return None


def open_planningen(planningen: list[dict], ingrepen: list[dict]) -> list[dict]:
    """De planningen zonder ingreep tot 1 dag ervoor of erna (zelfde regel als de weekplanning)."""
    datums: dict[str, list[date]] = {}
    for i in ingrepen:
        datums.setdefault(i["patient_id"], []).append(i["date_procedure"])
    return [r for r in planningen if not any(_dagen_verschil(d, r["datum"]) <= 1 for d in datums.get(r["patient_id"], []))]


def is_ongepland(planning: dict | None, ingreep_datum: date) -> bool:
    """De minimale planning van Zoek patiënt (geen zaal, geen omschrijving) tot 1 dag van de ingreep."""
    if not planning:
        return False
    datum = _datum(planning.get("datum"))
    return (datum is not None and _dagen_verschil(datum, ingreep_datum) <= 1
            and not (planning.get("zaal") or "").strip() and not (planning.get("beschrijving") or "").strip())


def verrijk(ingrepen: list[dict], planningen: list[dict], procedures: list[dict], details: set[int], brieven: set[int]) -> list[dict]:
    """Zet `ongepland`, `procedures` (namen), `heeft_details`, `heeft_notitie` en `heeft_brief` op elke geregistreerde ingreep."""
    planning_van = {p["patient_id"]: p for p in planningen}
    namen: dict[int, list[str]] = {}
    met_notitie = {p["ingreep_id"] for p in procedures if (p.get("notitie_begin") or "").strip()}
    for p in procedures:
        if p["procedure_name"] and p["procedure_name"] not in namen.setdefault(p["ingreep_id"], []):
            namen[p["ingreep_id"]].append(p["procedure_name"])
    return [{**i, "ongepland": is_ongepland(planning_van.get(i["patient_id"]), i["date_procedure"]),
             "procedures": namen.get(i["ingreep_id"], []),
             "heeft_details": i["ingreep_id"] in details, "heeft_notitie": i["ingreep_id"] in met_notitie, "heeft_brief": i["ingreep_id"] in brieven} for i in ingrepen]


def _planning_json(r: dict) -> dict:
    t = tijd(r["starttijd"])
    return {
        "tijd": f"{t[0]}:{t[1]:02d}" if t else "–",
        "domein": (r.get("domein") or "").strip() or None,
        "lateraliteit": LATERALITEIT.get(r.get("lateraliteit") or "") or (r.get("lateraliteit") or None),
        "beschrijving": r["beschrijving"],
    }


def _ingreep_json(i: dict) -> dict:
    return {
        "ingreep_id": i["ingreep_id"],
        "domein": (i.get("domein") or "").strip() or None,
        "lateraliteit": (i.get("lateraliteit") or "").strip() or None,  # in `ingrepen` al als tekst (Links, Rechts, ...)
        "procedures": i["procedures"],
        "getarificeerd_door": i.get("user_retool") or None,
        "heeft_details": bool(i["heeft_details"]),
        "heeft_notitie": bool(i.get("heeft_notitie")),  # een snelle notitie bij minstens één procedure
        "heeft_brief": bool(i["heeft_brief"]),
        "in_v3": bool(i.get("imported")),  # ingrepen.imported: nieuwe registraties in v3 (Retool laat het leeg)
    }


def _naam(namen: dict[str, str], email: str | None, terugval: str | None = None) -> str:
    return namen.get((email or "").lower()) or (terugval or "").strip() or ONBEKENDE_ARTS


def groepeer_planning(rijen: list[dict], campussen: dict[str, str], artsen: dict[str, str]) -> list[dict]:
    """Sectie 1: campus -> zaal -> arts -> planningen (op starttijd; onbekende waarden achteraan)."""
    def campus_naam(r):
        return campussen.get(r["campus_code"] or "") or ONBEKENDE_CAMPUS

    def sleutel(r):
        arts = _naam(artsen, r["arts_email"])
        return (campus_naam(r) == ONBEKENDE_CAMPUS, campus_naam(r), not r["zaal"], r["zaal"] or "",
                arts == ONBEKENDE_ARTS, arts, tijd(r["starttijd"]) or (99, 0))

    uit = []
    for campus, c_rijen in groupby(sorted(rijen, key=sleutel), key=campus_naam):
        zalen = []
        for zaal, z_rijen in groupby(c_rijen, key=lambda r: r["zaal"] or ONBEKENDE_ZAAL):
            lijst = [{"arts": arts, "ingrepen": [_planning_json(r) for r in a]}
                     for arts, a in groupby(z_rijen, key=lambda r: _naam(artsen, r["arts_email"]))]
            zalen.append({"zaal": zaal, "aantal": sum(len(a["ingrepen"]) for a in lijst), "artsen": lijst})
        uit.append({"campus": campus, "aantal": sum(z["aantal"] for z in zalen), "zalen": zalen})
    return uit


def groepeer_geregistreerd(rijen: list[dict], campussen: dict[str, str], artsen: dict[str, str]) -> list[dict]:
    """Secties 3 en 4: campus -> arts -> ingrepen (op ingreepnummer), met de geregistreerde campus en arts."""
    def campus_naam(i):
        return campussen.get(i.get("campus_code") or "") or (i.get("campus_naam") or "").strip() or ONBEKENDE_CAMPUS

    def arts(i):
        return _naam(artsen, i.get("arts_email"), i.get("arts"))

    def sleutel(i):
        return (campus_naam(i) == ONBEKENDE_CAMPUS, campus_naam(i), arts(i) == ONBEKENDE_ARTS, arts(i), i["ingreep_id"])

    uit = []
    for campus, c_rijen in groupby(sorted(rijen, key=sleutel), key=campus_naam):
        lijst = [{"arts": a, "ingrepen": [_ingreep_json(i) for i in items]} for a, items in groupby(c_rijen, key=arts)]
        uit.append({"campus": campus, "aantal": sum(len(a["ingrepen"]) for a in lijst), "artsen": lijst})
    return uit


def _tijdstip(tekst: str | None) -> str | None:
    """`date_entry` (tekst, UTC zoals PostgreSQL ze schrijft) -> 'dd/mm hh:mm' in Brusselse tijd; onleesbaar -> None."""
    try:
        t = datetime.fromisoformat((tekst or "").strip())
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(TZ).strftime("%d/%m %H:%M")


def geannuleerd_json(rijen: list[dict], artsen: dict[str, str]) -> list[dict]:
    """Sectie 2: enkel reden, wie en wanneer (de planning zelf is niet bewaard). Nieuwste annulatie eerst."""
    def door(email):
        email = (email or "").strip().lower()
        return artsen.get(email) or email or None

    return [{"reden": REDENEN.get(r.get("reden") or ""), "door": door(r.get("geannuleerd_door")), "tijdstip": _tijdstip(r.get("date_entry"))}
            for r in sorted(rijen, key=lambda r: r.get("date_entry") or "", reverse=True)]


def groepeer(gegevens: dict, campussen: dict[str, str], artsen: dict[str, str]) -> dict:
    """De vier secties. `campussen`: campuscode -> naam; `artsen`: e-mail (kleine letters) -> naam."""
    gepland = [i for i in gegevens["geregistreerd"] if not i["ongepland"]]
    ongepland = [i for i in gegevens["geregistreerd"] if i["ongepland"]]
    return {
        "open": {"aantal": len(gegevens["open"]), "campussen": groepeer_planning(gegevens["open"], campussen, artsen)},
        "geannuleerd": {"aantal": len(gegevens["geannuleerd"]), "rijen": geannuleerd_json(gegevens["geannuleerd"], artsen)},
        "gepland": {"aantal": len(gepland), "campussen": groepeer_geregistreerd(gepland, campussen, artsen)},
        "ongepland": {"aantal": len(ongepland), "campussen": groepeer_geregistreerd(ongepland, campussen, artsen)},
    }
