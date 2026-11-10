"""Zoek patiënt: de ingrepen en de planning van één patiënt, en een nieuwe patiënt aanmaken (spoedopname).

Een patiënt die niet in `patient` staat is meestal een spoedopname: de arts geeft geboortedatum, geslacht, lengte en gewicht
zelf in. We maken dan de rij aan met een minimale planning (vandaag, de arts zelf), zodat de gewone flow
`/tarificatie/nieuw/{patient_id}/{hash}` ongewijzigd werkt.
"""

import re
from datetime import date, timedelta

from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb

from app import db

PATIENT_ID_PATROON = r"^[A-Za-z0-9._-]{1,40}$"
PATIENT_ID_RE = re.compile(PATIENT_ID_PATROON)
GESLACHTEN = ("man", "vrouw")  # zoals in `patient.geslacht` (kleine letters)
ASA_KLASSEN = ("ASA klasse I", "ASA klasse II", "ASA klasse III", "ASA klasse IV", "ASA klasse V")  # zoals in `patient.asa_klasse`

# Het patiëntnummer uit het EPD per groep (nieuwe patiënten worden hieraan getoetst; zoeken blijft tolerant, want enkele oude
# nummers wijken af). AZDelta: 10 cijfers (±99,5 % van de bestaande nummers).
PATIENT_ID_REGELS = {
    "AZDelta": {"patroon": r"^\d{10}$", "uitleg": "10 cijfers"},
    "MM": {"patroon": r"^\d+$", "uitleg": "enkel cijfers"},
}


def patient_id_regel(ortho_group: str) -> dict | None:
    return PATIENT_ID_REGELS.get(ortho_group)


def klopt_patient_id(ortho_group: str, patient_id: str) -> bool:
    regel = patient_id_regel(ortho_group)
    return regel is None or bool(re.match(regel["patroon"], patient_id))

# Zelfde ISO-tekstvergelijking en hash als de planning (PLANNING_HASH_SQL), zodat de link klopt.
INSERT_SQL = """
INSERT INTO procedures_production.patient
    (patient_id, ortho_group, geslacht, date_of_birth, gewicht, lengte, bmi, asa_klasse, geplande_procedure)
VALUES
    (%(patient_id)s, %(ortho_group)s, %(geslacht)s, %(geboortedatum)s, %(gewicht)s, %(lengte)s, %(bmi)s, %(asa_klasse)s, %(planning)s)
RETURNING left(md5(geplande_procedure::text), 12)
"""

# De aanroeper controleert vooraf dat er geen openstaande planning is (zichtbare_planning); een al getarificeerde planning mag vervangen worden.
PLANNING_ZETTEN_SQL = """
UPDATE procedures_production.patient
SET geplande_procedure = %(planning)s
WHERE patient_id = %(patient_id)s AND ortho_group = %(ortho_group)s
RETURNING left(md5(geplande_procedure::text), 12)
"""

BESTAAT_SQL = "SELECT 1 FROM procedures_production.patient WHERE patient_id = %(patient_id)s"


class PatientFout(ValueError):
    """Ongeldige invoer of bestaat al; de boodschap is voor de arts bedoeld."""


def bmi(gewicht: float, lengte: float) -> float:
    return round(gewicht / (lengte / 100) ** 2, 1)


def valideer(geboortedatum: date, lengte: int | None, gewicht: int | None, vandaag: date) -> None:
    """Lengte en gewicht zijn optioneel (hele getallen, zoals de kolommen)."""
    if geboortedatum > vandaag:
        raise PatientFout("De geboortedatum ligt in de toekomst.")
    if geboortedatum < vandaag - timedelta(days=366 * 120):
        raise PatientFout("Controleer de geboortedatum.")
    if lengte is not None and not 30 <= lengte <= 250:
        raise PatientFout("De lengte moet tussen 30 en 250 cm liggen.")
    if gewicht is not None and not 1 <= gewicht <= 400:
        raise PatientFout("Het gewicht moet tussen 1 en 400 kg liggen.")


def planning_json(arts_email: str | None, vandaag: date) -> dict:
    """Minimale planning: vandaag en (als de gebruiker zelf arts is) de arts; de rest vult de arts in de tarificatie in."""
    return {"date_procedure": vandaag.isoformat(), **({"arts_email": arts_email} if arts_email else {}), "geplande_procedure_keys": []}


def zichtbare_planning(plan: dict | None, ingrepen: list[dict], artsen_emails: set[str], namen: dict[str, str] | None = None) -> dict | None:
    """De geplande ingreep die nog getarificeerd moet worden: niet als er al een ingreep is tot 1 dag voor of na de datum
    (zelfde 'gerapporteerd'-regel als de planning), en enkel van een arts uit de groep."""
    arts = (plan.get("arts_email") or "").lower() if plan else ""
    if plan is None or (arts and arts not in artsen_emails):  # zonder arts (nieuwe ingreep uit Zoek patiënt) kiest de arts in de tarificatie
        return None
    try:
        datum = date.fromisoformat(plan["datum"])
    except (TypeError, ValueError):
        return None
    for i in ingrepen:
        if i["datum"] and abs((date.fromisoformat(i["datum"]) - datum).days) <= 1:
            return None
    return {
        "datum": plan["datum"], "planning_hash": plan["planning_hash"], "beschrijving": plan["beschrijving"],
        "regio": plan["domein"], "arts_email": arts, "arts": (namen or {}).get(arts),
    }


async def zet_planning(ortho_group: str, patient_id: str, arts_email: str | None, vandaag: date) -> str | None:
    """Zet de planning van een bestaande patiënt op vandaag en de arts; geeft de planning_hash, of None als de patiënt niet in de groep staat."""
    params = {"planning": Jsonb(planning_json(arts_email, vandaag)), "patient_id": patient_id, "ortho_group": ortho_group}
    async with db.pool.connection(timeout=5) as conn:
        rij = await (await conn.execute(PLANNING_ZETTEN_SQL, params)).fetchone()
    return rij[0] if rij else None


async def maak_aan(ortho_group: str, patient_id: str, geslacht: str, geboortedatum: date, lengte: int | None, gewicht: int | None,
                   arts_email: str | None, vandaag: date, asa_klasse: str | None = None) -> str:
    """Maakt de patiënt aan en geeft de planning_hash terug. PatientFout als het patiëntnummer al bestaat (ook in een andere groep)."""
    params = {
        "patient_id": patient_id, "ortho_group": ortho_group, "geslacht": geslacht, "geboortedatum": geboortedatum.isoformat(),
        "gewicht": gewicht, "lengte": lengte, "asa_klasse": asa_klasse,
        "bmi": bmi(gewicht, lengte) if gewicht and lengte else None,
        "planning": Jsonb(planning_json(arts_email, vandaag)),
    }
    bestaat = "Dit patiëntnummer bestaat al. Zoek de patiënt opnieuw."
    try:
        async with db.pool.connection(timeout=5) as conn:
            if await (await conn.execute(BESTAAT_SQL, {"patient_id": patient_id})).fetchone():
                raise PatientFout(bestaat)
            rij = await (await conn.execute(INSERT_SQL, params)).fetchone()
    except UniqueViolation:
        raise PatientFout(bestaat)
    return rij[0]
