"""Annulatie van een geplande ingreep (patiënt niet opgedaagd of ingreep geannuleerd).

Zoals in Retool: de planning van de patiënt wordt leeggemaakt en in `verwijderde_planningen` komt een archiefrij. Nieuw: de reden en
de gebruiker die annuleerde (kolommen `reden` en `geannuleerd_door`, zie `migraties/verwijderde_planningen_kolommen.sql`; Retool
vult ze niet in). Beide schrijfacties gebeuren in één transactie, en enkel als de planning nog is zoals de arts ze zag (hash).
"""

from datetime import date

from app import db

# Opgeslagen als code (stabiel voor Metabase); de frontend toont de tekst erbij.
REDENEN = {
    "niet_opgedaagd": "Patiënt niet opgedaagd",
    "geannuleerd": "Ingreep geannuleerd",
    "andere": "Andere reden",
}

# FOR UPDATE: twee gelijktijdige annulaties van dezelfde planning geven maar één archiefrij.
PLANNING_SQL = """
SELECT left(md5(geplande_procedure::text), 12) AS planning_hash, geplande_procedure->>'date_procedure' AS datum
FROM procedures_production.patient
WHERE patient_id = %(patient_id)s AND ortho_group = %(ortho_group)s
FOR UPDATE
"""

ARCHIEF_SQL = """
INSERT INTO procedures_production.verwijderde_planningen (patient_id, date_procedure, date_entry, reden, geannuleerd_door)
VALUES (%(patient_id)s, %(datum)s, NOW(), %(reden)s, %(door)s)
"""

LEEGMAKEN_SQL = """
UPDATE procedures_production.patient
SET geplande_procedure = '{}'::jsonb
WHERE patient_id = %(patient_id)s AND ortho_group = %(ortho_group)s
"""


def planning_datum(tekst: str | None) -> date | None:
    try:
        return date.fromisoformat(tekst or "")
    except ValueError:
        return None


async def annuleer(ortho_group: str, patient_id: str, planning_hash: str, reden: str, door_email: str) -> str:
    """Geeft 'ok', 'onbekend' (patiënt niet in de groep) of 'gewijzigd' (de planning is niet meer die van de arts)."""
    params = {"patient_id": patient_id, "ortho_group": ortho_group}
    async with db.pool.connection(timeout=5) as conn:
        async with conn.transaction():
            rij = await (await conn.execute(PLANNING_SQL, params)).fetchone()
            if not rij:
                return "onbekend"
            if rij[0] != planning_hash:
                return "gewijzigd"
            await conn.execute(ARCHIEF_SQL, {"patient_id": patient_id, "datum": planning_datum(rij[1]), "reden": reden, "door": door_email.lower()})
            await conn.execute(LEEGMAKEN_SQL, params)
    return "ok"
