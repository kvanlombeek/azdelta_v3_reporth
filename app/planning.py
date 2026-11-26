"""Weekplanning van een arts: de geplande ingrepen uit patient.geplande_procedure.

Vervangt de Retool-queries GetArtsen en QueryPatientenWithIngrepenDezeWeek plus
de JavaScript die daar de week uit filterde. Het filteren gebeurt nu in SQL.
"""

from datetime import date, datetime, timedelta
from itertools import groupby
from zoneinfo import ZoneInfo

from psycopg.rows import dict_row

from app import db
from app.cache import gecached
from app.tarificatie import PLANNING_HASH_SQL

TZ = ZoneInfo("Europe/Brussels")

ARTSEN_SQL = """
SELECT naam, email
FROM procedures_production.artsen
WHERE actief
  AND rizivnr <> ''  -- sluit ook NULL uit
  AND ortho_group = %(ortho_group)s
ORDER BY naam
"""

# Een geplande ingreep telt als gerapporteerd (getarificeerd) als er voor die patiënt een ingreep bestaat tot 1 dag voor of na de geplande datum.
# Dat bepaalt Python (`markeer_gerapporteerd`) uit één query op `ingrepen` voor alle patiënten van het overzicht. Een EXISTS per planningsrij
# deed per rij een volledige scan van `ingrepen` (geen index op patient_id): ±2 s voor de ontbrekende rapportages van één arts.
INGREPEN_VAN_PATIENTEN_SQL = """
SELECT patient_id, date_procedure
FROM procedures_production.ingrepen
WHERE patient_id = ANY(%(patient_ids)s)
"""

PLANNING_KOLOMMEN = f"""
    p.patient_id,
    {PLANNING_HASH_SQL} AS planning_hash,
    p.geslacht,
    p.date_of_birth::date AS geboortedatum,
    (p.geplande_procedure->>'date_procedure')::date AS datum,
    p.geplande_procedure->>'geplande_start_tijd' AS starttijd,
    p.geplande_procedure->>'operatie_zaal' AS zaal,
    p.geplande_procedure->>'beschrijving' AS beschrijving"""

# De datumfilter vergelijkt de ISO-tekst, zodat de index idx_patient_date_procedure bruikbaar is.
WEEK_SQL = f"""
SELECT {PLANNING_KOLOMMEN}
FROM procedures_production.patient p
WHERE p.ortho_group = %(ortho_group)s
  AND lower(p.geplande_procedure->>'arts_email') = %(arts_email)s
  AND p.geplande_procedure->>'date_procedure' >= %(van)s
  AND p.geplande_procedure->>'date_procedure' < %(tot)s
"""

# Ontbrekende rapportages: geplande ingrepen vanaf de startdatum tot gisteren; wie al een ingreep heeft valt achteraf weg (Python).
ONTBREKEND_SQL = f"""
SELECT {PLANNING_KOLOMMEN}
FROM procedures_production.patient p
WHERE p.ortho_group = %(ortho_group)s
  AND lower(p.geplande_procedure->>'arts_email') = %(arts_email)s
  AND p.geplande_procedure->>'date_procedure' >= %(van)s
  AND p.geplande_procedure->>'date_procedure' < %(tot)s
ORDER BY (p.geplande_procedure->>'date_procedure')::date DESC, p.geplande_procedure->>'geplande_start_tijd'
"""

# Jaaroverzicht: aantal geregistreerde ingrepen per dag en lichaamsregio van één arts, van 1 januari tot en met vandaag.
INGREPEN_PER_DAG_SQL = """
SELECT date_procedure AS datum, domein, count(*) AS aantal
FROM procedures_production.ingrepen
WHERE arts_email = %(arts_email)s
  AND date_procedure >= %(van)s
  AND date_procedure <= %(tot)s
GROUP BY date_procedure, domein
"""

# Ballon bij de jaarkalender: de ingrepen van één dag van één arts (hoofdprocedure, geslacht, geboortedatum voor de leeftijd).
INGREPEN_VAN_DAG_SQL = """
SELECT g.ingreep_id, h.procedure_name AS naam, p.geslacht, p.date_of_birth::date AS geboortedatum
FROM procedures_production.ingrepen g
LEFT JOIN procedures_production.patient p ON p.patient_id = g.patient_id
LEFT JOIN curated_form_fields.procedures h ON h.procedure_key = g.procedure_key
WHERE g.arts_email = %(arts_email)s AND g.date_procedure = %(datum)s
ORDER BY g.ingreep_id
"""

ANDERE_REGIO = "Overig"

# Retool keek ook vanaf 1 januari 2026.
ONTBREKEND_VANAF = date(2026, 1, 1)


@gecached(300)
async def artsen(ortho_group: str) -> list[dict]:
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor(row_factory=dict_row)
        await cur.execute(ARTSEN_SQL, {"ortho_group": ortho_group})
        return await cur.fetchall()


def markeer_gerapporteerd(rows: list[dict], ingrepen: list[tuple[str, date]]) -> list[dict]:
    """Zet `gerapporteerd` op elke planningsrij: er bestaat een ingreep van die patiënt tot 1 dag voor of na de geplande datum.

    `ingrepen`: (patient_id, datum) van alle ingrepen van de patiënten in `rows`.
    """
    per_patient: dict[str, list[date]] = {}
    for patient_id, datum in ingrepen:
        per_patient.setdefault(patient_id, []).append(datum)
    return [
        {**r, "gerapporteerd": any(abs((d - r["datum"]).days) <= 1 for d in per_patient.get(r["patient_id"], []))}
        for r in rows
    ]


async def _met_gerapporteerd(cur, rows: list[dict]) -> list[dict]:
    """Eén query op `ingrepen` voor alle patiënten van deze rijen, daarna bepaalt Python wat gerapporteerd is."""
    patient_ids = sorted({r["patient_id"] for r in rows})
    if not patient_ids:
        return []
    await cur.execute(INGREPEN_VAN_PATIENTEN_SQL, {"patient_ids": patient_ids})
    ingrepen = [(r["patient_id"], r["date_procedure"]) for r in await cur.fetchall()]
    return markeer_gerapporteerd(rows, ingrepen)


async def geplande_ingrepen(ortho_group: str, arts_email: str, maandag: date) -> list[dict]:
    params = {
        "ortho_group": ortho_group,
        "arts_email": arts_email.lower(),
        "van": maandag.isoformat(),
        "tot": (maandag + timedelta(days=7)).isoformat(),
    }
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor(row_factory=dict_row)
        await cur.execute(WEEK_SQL, params)
        return await _met_gerapporteerd(cur, await cur.fetchall())


async def ontbrekende(ortho_group: str, arts_email: str, vandaag: date) -> list[dict]:
    params = {
        "ortho_group": ortho_group,
        "arts_email": arts_email.lower(),
        "van": ONTBREKEND_VANAF.isoformat(),
        "tot": vandaag.isoformat(),  # exclusief: enkel verleden ingrepen
    }
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor(row_factory=dict_row)
        await cur.execute(ONTBREKEND_SQL, params)
        return [r for r in await _met_gerapporteerd(cur, await cur.fetchall()) if not r["gerapporteerd"]]


def kies_arts(artsen: list[dict], eigen_email: str, arts: str, onthouden: str) -> str | None:
    """Voorrang: `arts` (uitdrukkelijke keuze), de aangemelde gebruiker zelf, `onthouden`. Enkel artsen uit de lijst (de groep)."""
    emails = {a["email"].lower() for a in artsen if a["email"]}
    return next((e for e in (arts.lower(), eigen_email.lower(), onthouden.lower()) if e in emails), None)


def mag_jaaroverzicht(admin: bool, eigen_email: str, arts_email: str | None) -> bool:
    """Wie de jaargrafiek (totalen en gemiddelden) van `arts_email` mag zien: een admin die van elke arts van de groep, een arts enkel de
    eigen grafiek, een assistent nooit (die is nooit de gekozen arts). `arts_email` komt uit `kies_arts`, dus altijd een arts van de groep."""
    if not arts_email:
        return False
    return admin or eigen_email.lower() == arts_email.lower()


async def ingrepen_per_dag(arts_email: str, vandaag: date) -> list[dict]:
    params = {"arts_email": arts_email.lower(), "van": date(vandaag.year, 1, 1), "tot": vandaag}
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor(row_factory=dict_row)
        await cur.execute(INGREPEN_PER_DAG_SQL, params)
        return await cur.fetchall()


async def ingrepen_van_dag(arts_email: str, datum: date) -> list[dict]:
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor(row_factory=dict_row)
        await cur.execute(INGREPEN_VAN_DAG_SQL, {"arts_email": arts_email.lower(), "datum": datum})
        return await cur.fetchall()


def leeftijd(geboortedatum: date | None, op: date) -> int | None:
    """Leeftijd in hele jaren op `op` (de dag van de ingreep); None zonder (geldige) geboortedatum."""
    if not geboortedatum or geboortedatum > op:
        return None
    return op.year - geboortedatum.year - ((op.month, op.day) < (geboortedatum.month, geboortedatum.day))


# Standaardingrepen die de ballon bij de jaarkalender niet toont (procedurenaam begint ermee, hoofdletters maken niet uit).
# Voorlopig enkel infiltraties; ze tellen wel mee in de kalender en het totaal.
BALLON_VERBORGEN_PREFIXEN = ("infiltratie",)


def dag_ingrepen(rijen: list[dict], datum: date) -> dict:
    """Summier per ingreep: nummer, procedurenaam, geslacht en leeftijd (nooit patiëntnummer of geboortedatum). Ingrepen met een naam uit
    `BALLON_VERBORGEN_PREFIXEN` vallen weg; hun aantal komt als `verborgen` mee, zodat de ballon kan zeggen dat er iets ontbreekt."""
    zichtbaar = [r for r in rijen if not (r.get("naam") or "").strip().lower().startswith(BALLON_VERBORGEN_PREFIXEN)]
    return {
        "ingrepen": [
            {"ingreep_id": r["ingreep_id"], "naam": r.get("naam") or "", "geslacht": r.get("geslacht") or "", "leeftijd": leeftijd(r.get("geboortedatum"), datum)}
            for r in zichtbaar
        ],
        "verborgen": len(rijen) - len(zichtbaar),
    }


def jaaroverzicht(rijen: list[dict], vandaag: date) -> dict:
    """Year-to-date: alleen dagen met ingrepen (de frontend tekent de lege vakjes zelf), het totaal en het aantal per lichaamsregio.

    `rijen`: (datum, domein, aantal) per dag en regio. Een ingreep zonder regio telt als "Overig".
    """
    per_dag: dict[date, int] = {}
    per_regio: dict[str, int] = {}
    for r in rijen:
        if not r["datum"] or not r["aantal"]:
            continue
        per_dag[r["datum"]] = per_dag.get(r["datum"], 0) + int(r["aantal"])
        regio = (r.get("domein") or "").strip() or ANDERE_REGIO
        per_regio[regio] = per_regio.get(regio, 0) + int(r["aantal"])
    # Grootste regio eerst; "Overig" altijd laatst.
    regios = sorted(per_regio.items(), key=lambda kv: (kv[0] == ANDERE_REGIO, -kv[1], kv[0]))
    return {
        "van": date(vandaag.year, 1, 1).isoformat(),
        "tot": vandaag.isoformat(),
        "totaal": sum(per_dag.values()),
        "dagen": [{"datum": d.isoformat(), "aantal": n} for d, n in sorted(per_dag.items())],
        "regios": [{"regio": r, "aantal": n} for r, n in regios],
    }


def vandaag() -> date:
    return datetime.now(TZ).date()


def maandag_van(d: date) -> date:
    return d - timedelta(days=d.weekday())


def tijd(starttijd: str | None) -> tuple[int, int] | None:
    """'7:45', '07:45' of '07:45:00' -> (7, 45). Onleesbaar of leeg -> None."""
    try:
        uur, minuut = (int(deel) for deel in (starttijd or "").split(":")[:2])
    except ValueError:
        return None
    return (uur, minuut) if 0 <= uur < 24 and 0 <= minuut < 60 else None


def _toon_tijd(starttijd: str | None) -> str:
    t = tijd(starttijd)
    return f"{t[0]}:{t[1]:02d}" if t else "–"


def _ingreep_json(r: dict) -> dict:
    return {
        "tijd": _toon_tijd(r["starttijd"]),
        "beschrijving": r["beschrijving"],
        "geslacht": r["geslacht"],
        "geboortedatum": r["geboortedatum"].isoformat() if r["geboortedatum"] else None,
        "patient_id": r["patient_id"],
        "planning_hash": r["planning_hash"],
    }


def ontbrekend_json(rows: list[dict]) -> list[dict]:
    return [{**_ingreep_json(r), "datum": r["datum"].isoformat()} for r in rows]


def weekoverzicht(rows: list[dict], maandag: date) -> dict:
    """Telt de week en groepeert de openstaande ingrepen per dag en per zaal (op starttijd).

    Geeft meteen de JSON-vorm terug (datums als ISO-tekst) voor /api/planning.
    """
    dagen = []
    for i in range(7):
        datum = maandag + timedelta(days=i)
        # Zonder leesbare starttijd achteraan.
        open_ = sorted(
            (r for r in rows if r["datum"] == datum and not r["gerapporteerd"]),
            key=lambda r: (r["zaal"] or "", tijd(r["starttijd"]) or (99, 0)),
        )
        zalen = [
            {"zaal": zaal, "ingrepen": [_ingreep_json(r) for r in items]}
            for zaal, items in groupby(open_, key=lambda r: r["zaal"])
        ]
        dagen.append({"datum": datum.isoformat(), "aantal_open": len(open_), "zalen": zalen})
    return {
        "totaal": len(rows),
        "gerapporteerd": sum(1 for r in rows if r["gerapporteerd"]),
        "dagen": dagen,
    }


def standaard_dag(vandaag: date, maandag: date, overzicht: dict | None) -> int:
    """Vandaag als die in de week valt, anders de eerste dag met open ingrepen."""
    if 0 <= (vandaag - maandag).days < 7:
        return (vandaag - maandag).days
    dagen = overzicht["dagen"] if overzicht else []
    return next((i for i, d in enumerate(dagen) if d["aantal_open"]), 0)
