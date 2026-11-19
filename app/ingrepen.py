"""Historiek: de ingrepen die al geregistreerd zijn (procedures_production.ingrepen), met filters.

Enkel lezen. Een ingreep heeft geen ortho_group; de isolatie loopt via de artsen van de groep:
alleen ingrepen van artsen uit de eigen groep komen terug.
"""

from datetime import date

from psycopg.rows import dict_row

from app import db
from app.cache import gecached
from app.config import settings
from app.tarificatie import LATERALITEIT, leeftijd

PER_PAGINA = 50

ARTSEN_SQL = """
SELECT naam, email, actief
FROM procedures_production.artsen
WHERE ortho_group = %(ortho_group)s AND email IS NOT NULL AND email <> ''
ORDER BY naam
"""

# Assistenten (actief op de opgegeven datum) horen bij de groep.
ASSISTENT_SQL = """
SELECT 1
FROM procedures_production.assistenten
WHERE ortho_group = %(ortho_group)s AND lower(email) = %(email)s
  AND actief_vanaf <= %(vandaag)s AND (actief_tot IS NULL OR actief_tot >= %(vandaag)s)
LIMIT 1
"""

# Filters zijn optioneel (NULL = geen filter) en altijd parameters, nooit in de SQL-tekst.
# Zoekterm (één veld): ingreep-id (exact), patiënt- of opnamenummer (begint met), of procedurenaam/-key (bevat).
INGREPEN_SQL = """
SELECT g.ingreep_id, g.date_procedure, g.patient_id, g.arts_email, g.domein, g.lateraliteit, g.campus_naam,
       g.ambulant_gehospitaliseerd, g.detailformulier, g.procedure_key AS hoofd_key,
       h.procedure_name AS hoofd_naam, p.geslacht, p.date_of_birth::date AS geboortedatum,
       count(*) OVER () AS totaal
FROM procedures_production.ingrepen g
LEFT JOIN procedures_production.patient p ON p.patient_id = g.patient_id
LEFT JOIN curated_form_fields.procedures h ON h.procedure_key = g.procedure_key
WHERE g.arts_email = ANY(%(emails)s)
  AND (%(ids)s::int[] IS NULL OR g.ingreep_id = ANY(%(ids)s))  -- demo: enkel de eigen ingrepen van de bezoeker
  AND (%(patient_id)s::text IS NULL OR g.patient_id = %(patient_id)s)  -- Zoek patiënt: exact patiëntnummer
  AND (%(regio)s::text IS NULL OR g.domein = %(regio)s)
  AND (%(van)s::date IS NULL OR g.date_procedure >= %(van)s)
  AND (%(tot)s::date IS NULL OR g.date_procedure <= %(tot)s)
  AND (%(q)s::text IS NULL
       OR g.ingreep_id = %(ingreep_id)s::int
       OR g.patient_id ILIKE %(begint)s OR g.opname_id ILIKE %(begint)s
       OR h.procedure_name ILIKE %(bevat)s OR g.procedure_key ILIKE %(bevat)s
       OR EXISTS (SELECT 1 FROM procedures_production.procedures_ingrepen_autoid i
                  WHERE i.ingreep_id = g.ingreep_id
                    AND (i.procedure_name ILIKE %(bevat)s OR i.procedure_key ILIKE %(bevat)s)))
ORDER BY g.date_procedure DESC, g.ingreep_id DESC
LIMIT %(limit)s OFFSET %(offset)s
"""

PROCEDURES_SQL = """
SELECT ingreep_id, procedure_key, procedure_name, lateraliteit, stralen
FROM procedures_production.procedures_ingrepen_autoid
WHERE ingreep_id = ANY(%(ids)s)
ORDER BY procedure_id
"""


# Welke van de getoonde ingrepen een bewaarde brief hebben. Apart van INGREPEN_SQL en enkel voor de ±50 rijen van de pagina:
# als subquery in INGREPEN_SQL las PostgreSQL de (grote) brieftekst van álle ±12 000 brieven om `btrim(aibrief)` te testen (±3 s).
# Ook hier geen functie op `aibrief` in de WHERE (de planner test die dan vóór de id-filter, ±0,3 s): het begin van de tekst
# komt mee en "enkel witruimte" wordt in Python afgevangen.
BRIEVEN_SQL = """
SELECT ingreep_id, left(aibrief, 500) AS begin
FROM procedures_production.aibrieven_ingrepen
WHERE ingreep_id = ANY(%(ids)s) AND aibrief <> ''
"""


async def _alle(sql: str, params: dict) -> list[dict]:
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor(row_factory=dict_row)
        await cur.execute(sql, params)
        return await cur.fetchall()


@gecached(300)  # artsenlijst: bij elke API-aanroep nodig voor de toegangscontrole
async def artsen(ortho_group: str) -> list[dict]:
    return await _alle(ARTSEN_SQL, {"ortho_group": ortho_group})


async def is_assistent(ortho_group: str, email: str, vandaag: date) -> bool:
    return bool(await _alle(ASSISTENT_SQL, {"ortho_group": ortho_group, "email": email.lower(), "vandaag": vandaag}))


def mag_alle_artsen(email: str, assistent: bool) -> bool:
    """Admins (ADMIN_EMAILS) en actieve assistenten horen ook bij de groep, zonder zelf arts te zijn."""
    return assistent or email.lower() in settings.admin_emails


def like_escape(tekst: str) -> str:
    """% en _ in de zoekterm zijn gewone tekens."""
    return tekst.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def procedures_per_ingreep(rijen: list[dict]) -> dict[int, list[dict]]:
    """Groepeert de procedurerijen per ingreep: één regel per procedure, met de zijden en stralen erbij."""
    per_ingreep: dict[int, dict[str, dict]] = {}
    for r in rijen:
        p = per_ingreep.setdefault(r["ingreep_id"], {}).setdefault(
            r["procedure_key"], {"procedure_key": r["procedure_key"], "naam": r["procedure_name"], "zijden": [], "stralen": []}
        )
        # Opgeslagen als SNOMED-code ('7771000') en 'straal3'; de frontend krijgt "Links" en 3. "Niet van toepassing" blijft weg.
        zijde = LATERALITEIT.get(r["lateraliteit"] or "")
        if zijde and zijde != LATERALITEIT["24847006"] and zijde not in p["zijden"]:
            p["zijden"].append(zijde)
        straal = int(r["stralen"][6:]) if (r["stralen"] or "").startswith("straal") and r["stralen"][6:].isdigit() else None
        if straal and straal not in p["stralen"]:
            p["stralen"].append(straal)
    return {i: list(p.values()) for i, p in per_ingreep.items()}


def ingreep_id_uit(q: str) -> int | None:
    """De zoekterm als ingreep-id, als hij enkel uit cijfers bestaat en in een integer past."""
    return int(q) if q.isascii() and q.isdigit() and int(q) < 2**31 else None


async def zoek(emails: list[str], regio: str | None, van: date | None, tot: date | None, q: str, pagina: int, ids: list[int] | None = None, patient_id: str | None = None) -> dict:
    q = q.strip()
    params = {
        "emails": emails, "ids": ids, "patient_id": patient_id, "regio": regio, "van": van, "tot": tot, "q": q or None, "ingreep_id": ingreep_id_uit(q),
        "begint": like_escape(q) + "%", "bevat": "%" + like_escape(q) + "%",
        "limit": PER_PAGINA, "offset": (pagina - 1) * PER_PAGINA,
    }
    rijen = await _alle(INGREPEN_SQL, params)
    ids_pagina = [r["ingreep_id"] for r in rijen]
    procs = procedures_per_ingreep(await _alle(PROCEDURES_SQL, {"ids": ids_pagina})) if rijen else {}
    met_brief = {b["ingreep_id"] for b in await _alle(BRIEVEN_SQL, {"ids": ids_pagina}) if b["begin"].strip()} if rijen else set()
    for r in rijen:
        r["heeft_brief"] = r["ingreep_id"] in met_brief
    return {"totaal": rijen[0]["totaal"] if rijen else 0, "rijen": rijen, "procedures": procs}


def ingreep_json(r: dict, procs: dict[int, list[dict]], arts_namen: dict[str, str]) -> dict:
    # Ingrepen zonder kindrijen (komt voor bij oudere Retool-opslag): val terug op de hoofdprocedure.
    lijst = procs.get(r["ingreep_id"]) or (
        [{"procedure_key": r["hoofd_key"], "naam": r["hoofd_naam"], "zijden": [], "stralen": []}] if r["hoofd_key"] else []
    )
    return {
        "ingreep_id": r["ingreep_id"],
        "datum": r["date_procedure"].isoformat() if r["date_procedure"] else None,
        "patient_id": r["patient_id"],
        "geslacht": r["geslacht"],
        "leeftijd": leeftijd(r["geboortedatum"], r["date_procedure"]) if r["date_procedure"] else None,
        "arts": arts_namen.get((r["arts_email"] or "").lower()),
        "regio": r["domein"],
        "lateraliteit": r["lateraliteit"],
        "campus": r["campus_naam"],
        "verblijf": r["ambulant_gehospitaliseerd"],
        "detailformulier": r["detailformulier"] or None,
        "heeft_brief": r["heeft_brief"],
        "hoofd_key": r["hoofd_key"] or None,  # de hoofdprocedure (ingrepen.procedure_key) en haar naam
        "hoofd_naam": r["hoofd_naam"] or None,
        "procedures": lijst,
    }
