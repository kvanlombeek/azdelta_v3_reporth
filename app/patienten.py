"""Patiëntgegevens: de popup bij de tarificatie, de comorbiditeit op de patiënt en de momentopname per ingreep.

De comorbiditeit staat op `patient` (de actuele stand, door de arts bevestigd in de popup). Bij het opslaan van een
ingreep gaat een kopie naar `ingrepen` (`cd_comorb`, `comorbiditeiten`, `tx_comorb_oth`, zoals Retool en Metabase ze kennen)
en een momentopname van alle patiëntgegevens in `ingrepen.patient_gegevens` (jsonb): wat gold op het moment van de ingreep.
"""

from datetime import date, datetime
from decimal import Decimal

from psycopg.types.json import Jsonb

from app.cache import gecached
from app.tarificatie import _alle

# SNOMED-codes uit de keuzelijst CD_COMORB (curated_form_fields.thptkp, domein 'algemeen').
GEEN = "260413007"
ANDERE = "74964007"
SCHEIDING = "|"  # meerdere waarden in één kolom, zoals Retool ze bewaarde: 56265001|19829001
OPTIES_CACHE_SECONDEN = 24 * 3600  # de lijst verandert zelden

OPTIES_SQL = """
SELECT waarden
FROM curated_form_fields.thptkp
WHERE domein = 'algemeen' AND technical_names = 'CD_COMORB'
LIMIT 1
"""

PATIENT_SQL = """
SELECT patient_id, date_of_birth::date AS geboortedatum, geslacht, lengte, gewicht, bmi, asa_klasse
FROM procedures_production.patient
WHERE patient_id = %(patient_id)s AND ortho_group = %(ortho_group)s
"""

# De laatste ingreep van de patiënt met een comorbiditeit (voorinvulling voor een nieuwe ingreep).
LAATSTE_COMORBIDITEIT_SQL = """
SELECT cd_comorb, tx_comorb_oth
FROM procedures_production.ingrepen
WHERE patient_id = %(patient_id)s AND cd_comorb IS NOT NULL AND cd_comorb <> ''
ORDER BY date_procedure DESC, ingreep_id DESC
LIMIT 1
"""


class ComorbiditeitFout(ValueError):
    """Ongeldige keuze; de boodschap is voor de arts bedoeld."""


@gecached(OPTIES_CACHE_SECONDEN)
async def comorbiditeit_opties() -> list[dict]:
    """[{code, label}] in de volgorde van de lijst."""
    rijen = await _alle(OPTIES_SQL, {})
    uit = []
    for o in (rijen[0]["waarden"] if rijen else None) or []:
        if not isinstance(o, dict):
            continue
        code = o.get("TechnicalCode") or o.get("Value") or o.get("value")
        label = o.get("label") or o.get("Label")
        if code and label:
            uit.append({"code": str(code), "label": str(label)})
    return uit


def codes_van(waarde: str | None) -> list[str]:
    return [c for c in (waarde or "").split(SCHEIDING) if c]


def valideer(codes: list[str], andere: str | None, opties: list[dict]) -> dict:
    """De kolomwaarden {cd_comorb, comorbiditeiten, tx_comorb_oth} voor een keuze van de arts, of ComorbiditeitFout."""
    if not codes:
        raise ComorbiditeitFout("Kies minstens één optie.")
    toegelaten = {o["code"] for o in opties}
    if len(set(codes)) != len(codes) or not set(codes) <= toegelaten:
        raise ComorbiditeitFout("Ongeldige keuze.")
    if GEEN in codes and len(codes) > 1:
        raise ComorbiditeitFout("'Geen' kan niet samen met een andere keuze.")
    andere = (andere or "").strip() or None
    if ANDERE in codes and not andere:
        raise ComorbiditeitFout("Vul de andere comorbiditeit in.")
    gekozen = [o for o in opties if o["code"] in codes]  # volgorde van de lijst
    return {
        "cd_comorb": SCHEIDING.join(o["code"] for o in gekozen),
        "comorbiditeiten": SCHEIDING.join(o["label"] for o in gekozen),
        "tx_comorb_oth": andere if ANDERE in codes else None,
    }


async def laad(ortho_group: str, patient_id: str) -> dict | None:
    rijen = await _alle(PATIENT_SQL, {"ortho_group": ortho_group, "patient_id": patient_id})
    return rijen[0] if rijen else None


async def laatste_comorbiditeit(patient_id: str) -> dict:
    """{cd_comorb, tx_comorb_oth} van de laatste ingreep met een comorbiditeit, of {}."""
    rijen = await _alle(LAATSTE_COMORBIDITEIT_SQL, {"patient_id": patient_id})
    return rijen[0] if rijen else {}


def _bmi(waarde) -> float | None:
    try:
        return round(float(waarde), 1) if waarde not in (None, "") else None
    except (TypeError, ValueError):
        return None


def gegevens(rij: dict) -> dict:
    """Wat de kaart toont: de patiëntgegevens (niet te wijzigen) en de voorgestelde comorbiditeit (`cd_comorb`, `tx_comorb_oth` in `rij`)."""
    geboortedatum = rij.get("geboortedatum")
    return {
        "geslacht": rij.get("geslacht"),
        "geboortedatum": geboortedatum.isoformat() if geboortedatum else None,
        "lengte": rij.get("lengte"),
        "gewicht": rij.get("gewicht"),
        "bmi": _bmi(rij.get("bmi")),
        "asa_klasse": rij.get("asa_klasse") or None,
        "comorbiditeit": {"codes": codes_van(rij.get("cd_comorb")), "andere": rij.get("tx_comorb_oth") or None},
    }


def _json(waarde):
    if isinstance(waarde, Decimal):
        return float(waarde)
    if isinstance(waarde, (date, datetime)):
        return waarde.isoformat()
    return waarde


LEGE_MOMENTOPNAME = {"cd_comorb": None, "comorbiditeiten": None, "tx_comorb_oth": None, "patient_gegevens": None}


async def momentopname(ortho_group: str, patient_id: str | None, comorbiditeit: dict | None) -> dict:
    """De parameters voor `ingrepen`: de gekozen comorbiditeit (uit `valideer`, of None) en de momentopname van de patiënt.

    De patiëntgegevens worden nu uit de database gelezen (nooit van de client). Zonder comorbiditeit blijft bij een update
    bewaard wat er al stond (zie opslag).
    """
    rij = (await laad(ortho_group, patient_id) if patient_id else None) or {}
    gekozen = comorbiditeit or {}
    codes = codes_van(gekozen.get("cd_comorb"))
    snapshot = {
        "geboortedatum": _json(rij.get("geboortedatum")),
        "geslacht": rij.get("geslacht"),
        "lengte": _json(rij.get("lengte")),
        "gewicht": _json(rij.get("gewicht")),
        "bmi": _bmi(rij.get("bmi")),
        "asa_klasse": rij.get("asa_klasse") or None,
        "comorbiditeiten": {"codes": codes, "labels": codes_van(gekozen.get("comorbiditeiten")), "andere": gekozen.get("tx_comorb_oth")} if codes else None,
    }
    if not rij and not codes:
        return dict(LEGE_MOMENTOPNAME)
    return {
        "cd_comorb": gekozen.get("cd_comorb") or None,
        "comorbiditeiten": gekozen.get("comorbiditeiten") or None,
        "tx_comorb_oth": gekozen.get("tx_comorb_oth") or None,
        "patient_gegevens": Jsonb(snapshot),
    }
