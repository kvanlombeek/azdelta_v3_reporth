"""Ontslagformulier voor rugpatiënten (`/ontslagen`, `/ontslag/{opname_id}`), opvolger van de Retool-pagina `_3Ontslag`.

**Per opname** (`ingrepen.opname_id`), niet per ingreep: één opname kan meerdere ingrepen hebben (heringreep). Opslag ongewijzigd zoals
Retool in `procedures_production.opnames` (upsert op `opname_id`): `ontslag_datum`, `ontslag_details` (jsonb met sleutels
`_3Ontslag_<TECHNISCHE_NAAM>`; keuzelijsten met vinkjes als array, keuzerondjes en tekst als string; lege velden weggelaten),
`patient_id`, `user_retool` (e-mail van wie bewaart) en `date_entry`. Keuzelijsten uit `curated_form_fields.spine` (via de gecachete
opties van `_3Rug`).

Lijst "open dossiers" zoals Retool `QueryTeOntslagenRugPatienten`: ingrepen in domein Rug, gehospitaliseerd, na `VANAF`, van de artsen
van de groep, zonder rij in `opnames` (met `afgewerkt` ook die met een rij, om een ontslag achteraf te corrigeren).

`valideer` is de spiegel van de regels in `frontend/src/Ontslag.tsx`: pas je het ene aan, pas het andere aan.
"""

import re
from datetime import date

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app import db, detailformulier, gemarkeerd, ingrepen

VOORVOEGSEL = "_3Ontslag_"
VANAF = date(2026, 3, 1)  # zoals Retool: oudere rugingrepen hebben geen ontslagformulier
MAX_INGREPEN = 2000  # veiligheidsgrens voor de lijst (±400 opnames per jaar)
OPNAME_RE = re.compile(r"^[0-9A-Za-z-]{1,30}$")
TEKST_MAX = 2000

VINKJES = (
    "CD_REINTVENT_IDX_SURG", "CD_POSTOP_SURG_COMPLIC", "CD_POSTOP_GEN_COMPLIC", "CD_DISCHARGE_CLINICAL_STATUS",
    "CD_DISCHARGE_NEURO_STATUS", "CD_HOSP_STAY", "CD_DISCHARGE_WOUND_STATUS", "CD_DISCHARGE_PARACLINICAL_STATUS", "CD_DISCHARGE_PLAN",
)
RONDJES = ("CD_STA_SURG_COMPLIC", "CD_THERPC_GOA_DISCH")
TEKSTEN = ("TX_REINTVENT_IDX_SURG", "TX_POSTOP_SURG_COMPLIC_OTH", "TX_POSTOP_GEN_COMPLIC_OTH", "TX_DISCHARGE_NEURO_COMMENT", "TX_DISCHARGE_WOUND_CARE")
KEUZEVELDEN = VINKJES + RONDJES
VERPLICHT = ("CD_REINTVENT_IDX_SURG", "CD_POSTOP_SURG_COMPLIC", "CD_POSTOP_GEN_COMPLIC", "CD_THERPC_GOA_DISCH", "CD_HOSP_STAY")

NEURO_UITVAL = {"sensory_deficit", "motor_deficit", "foot_drop", "other"}
WONDE_ZORG = {"blood_on_dressing", "wound_leakage", "redon_present", "second_redon", "other"}


class OngeldigOntslag(ValueError):
    pass


# --- Regels (spiegel van Ontslag.tsx) ---

def _lijst(details: dict, veld: str) -> list[str]:
    w = details.get(veld)
    return w if isinstance(w, list) else ([w] if isinstance(w, str) and w else [])


def actief(details: dict) -> dict[str, bool]:
    """Welke afhankelijke velden actief zijn; de rest is altijd actief. Een niet-actief veld heeft nooit een waarde."""
    chir = _lijst(details, "CD_POSTOP_SURG_COMPLIC")
    return {
        "TX_REINTVENT_IDX_SURG": "other" in _lijst(details, "CD_REINTVENT_IDX_SURG"),
        "TX_POSTOP_SURG_COMPLIC_OTH": "other" in chir,
        "TX_POSTOP_GEN_COMPLIC_OTH": "other" in _lijst(details, "CD_POSTOP_GEN_COMPLIC"),
        # Retool: actief zodra er een chirurgische complicatie is die niet "Geen" is.
        "CD_STA_SURG_COMPLIC": any(w != "none" for w in chir),
        "TX_DISCHARGE_NEURO_COMMENT": bool(NEURO_UITVAL & set(_lijst(details, "CD_DISCHARGE_NEURO_STATUS"))),
        "TX_DISCHARGE_WOUND_CARE": bool(WONDE_ZORG & set(_lijst(details, "CD_DISCHARGE_WOUND_STATUS"))),
    }


def verplicht(details: dict) -> set[str]:
    """Verplichte velden: de vaste plus de actieve afhankelijke (behalve de twee vrije opmerkingen neuro en wonde)."""
    a = actief(details)
    extra = {v for v in ("TX_REINTVENT_IDX_SURG", "TX_POSTOP_SURG_COMPLIC_OTH", "TX_POSTOP_GEN_COMPLIC_OTH", "CD_STA_SURG_COMPLIC") if a[v]}
    return set(VERPLICHT) | extra


def valideer(details: dict, opties: dict[str, set[str]]) -> dict:
    """Controleert het formulier (sleutels zonder voorvoegsel) en geeft de opslagvorm terug (met voorvoegsel, lege en niet-actieve
    velden weggelaten). `opties`: per keuzeveld de toegelaten codes. Fout = OngeldigOntslag."""
    onbekend = set(details) - set(KEUZEVELDEN) - set(TEKSTEN)
    if onbekend:
        raise OngeldigOntslag("Onbekend veld in het ontslagformulier.")
    schoon: dict[str, str | list[str]] = {}
    for veld, waarde in details.items():
        if veld in VINKJES:
            if not isinstance(waarde, list) or not all(isinstance(w, str) for w in waarde):
                raise OngeldigOntslag("Ongeldige waarde in het ontslagformulier.")
            waarde = list(dict.fromkeys(waarde))
        elif not isinstance(waarde, str):
            raise OngeldigOntslag("Ongeldige waarde in het ontslagformulier.")
        elif veld in TEKSTEN:
            waarde = waarde.strip()
            if len(waarde) > TEKST_MAX:
                raise OngeldigOntslag("Een tekstveld is te lang.")
        if veld in KEUZEVELDEN:
            for w in (waarde if isinstance(waarde, list) else [waarde] if waarde else []):
                if w not in opties.get(veld, set()):
                    raise OngeldigOntslag("Ongeldige keuze in het ontslagformulier.")
        if waarde:
            schoon[veld] = waarde
    a = actief(schoon)
    schoon = {v: w for v, w in schoon.items() if a.get(v, True)}
    for veld in verplicht(schoon):
        if not schoon.get(veld):
            raise OngeldigOntslag("Vul alle verplichte velden in.")
    return {VOORVOEGSEL + v: w for v, w in schoon.items()}


def uit_opslag(ontslag_details) -> dict:
    """Bewaarde details naar de formuliervorm (zonder voorvoegsel). Retool bewaarde vinkjes soms als losse tekst (`CD_HOSP_STAY`) en
    lege velden als null; enkel velden van het formulier komen mee (WYSIWYG: wat er niet in staat, verdwijnt bij het opslaan)."""
    uit: dict = {}
    for sleutel, waarde in (ontslag_details or {}).items():
        veld = sleutel.removeprefix(VOORVOEGSEL)
        if not sleutel.startswith(VOORVOEGSEL) or waarde in (None, "", []):
            continue
        if veld in VINKJES:
            uit[veld] = [w for w in (waarde if isinstance(waarde, list) else [waarde]) if isinstance(w, str)]
        elif veld in RONDJES + TEKSTEN and isinstance(waarde, str):
            uit[veld] = waarde
    return uit


def geldige_keuzes(details: dict, opties: dict[str, set[str]]) -> dict:
    """Bij het openen: een bewaarde code die geen keuze meer is van haar veld valt weg (zoals `metGeldigeKeuzes`)."""
    uit = {}
    for veld, waarde in details.items():
        if veld in VINKJES:
            waarde = [w for w in waarde if w in opties.get(veld, set())]
        elif veld in RONDJES and waarde not in opties.get(veld, set()):
            continue
        if waarde:
            uit[veld] = waarde
    return uit


# --- Keuzelijsten ---

async def velden() -> dict[str, dict]:
    """{technische naam: {label, opties:[{label, waarde}]}} voor de velden van het ontslagformulier (uit `spine`, gecachet)."""
    alle = (await detailformulier.opties("_3Rug"))["velden"]
    return {v: {"label": alle[v]["label"], "opties": alle[v]["opties"]} for v in KEUZEVELDEN + TEKSTEN if v in alle}


def toegelaten(velden_: dict[str, dict]) -> dict[str, set[str]]:
    return {v: {o["waarde"] for o in d["opties"] if o.get("waarde")} for v, d in velden_.items()}


# --- Lijst ---

_LIJST_BASIS = """
SELECT i.opname_id, i.ingreep_id, i.patient_id, i.date_procedure, i.arts_email, i.assistent,
       p.geslacht, p.date_of_birth::date AS geboortedatum, o.ontslag_datum
FROM procedures_production.ingrepen i
LEFT JOIN procedures_production.patient p ON p.patient_id = i.patient_id
LEFT JOIN procedures_production.opnames o ON o.opname_id = i.opname_id
WHERE i.domein = 'Rug'
  AND i.ambulant_gehospitaliseerd = 'Gehospitaliseerd'
  AND i.date_procedure > %(vanaf)s
  AND i.opname_id IS NOT NULL AND i.opname_id <> ''
  AND lower(i.arts_email) = ANY(%(emails)s)
"""
_LIJST_EINDE = """
ORDER BY i.date_procedure DESC, i.ingreep_id DESC
LIMIT %(limit)s
"""
OPEN_SQL = _LIJST_BASIS + "  AND o.opname_id IS NULL" + _LIJST_EINDE
ALLE_SQL = _LIJST_BASIS + _LIJST_EINDE


# Telling voor de melding op de planning: aantal open opnames en de datum van de oudste eerste ingreep.
AANTAL_OPEN_SQL = """
SELECT count(DISTINCT i.opname_id) AS aantal, min(i.date_procedure) AS oudste
FROM procedures_production.ingrepen i
LEFT JOIN procedures_production.opnames o ON o.opname_id = i.opname_id
WHERE i.domein = 'Rug'
  AND i.ambulant_gehospitaliseerd = 'Gehospitaliseerd'
  AND i.date_procedure > %(vanaf)s
  AND i.opname_id IS NOT NULL AND i.opname_id <> ''
  AND lower(i.arts_email) = ANY(%(emails)s)
  AND o.opname_id IS NULL
"""


async def aantal_open(emails: list[str]) -> tuple[int, date | None]:
    rij = (await _alle(AANTAL_OPEN_SQL, {"vanaf": VANAF, "emails": [e.lower() for e in emails]}))[0]
    return rij["aantal"], rij["oudste"]


async def _alle(sql: str, params: dict) -> list[dict]:
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor(row_factory=dict_row)
        await cur.execute(sql, params)
        return await cur.fetchall()


async def lijst(emails: list[str], afgewerkt: bool) -> tuple[list[dict], list[dict]]:
    """De ingrepen van de (open of alle) rugopnames en hun procedurerijen."""
    rijen = await _alle(ALLE_SQL if afgewerkt else OPEN_SQL, {"vanaf": VANAF, "emails": [e.lower() for e in emails], "limit": MAX_INGREPEN})
    procedures = await _alle(ingrepen.PROCEDURES_SQL, {"ids": [r["ingreep_id"] for r in rijen]}) if rijen else []
    return rijen, procedures


def _iso(d) -> str | None:
    return d.isoformat() if d else None


def per_opname(rijen: list[dict], procedures: list[dict], namen: dict[str, str]) -> list[dict]:
    """Eén regel per opname, de nieuwste eerste ingreep eerst; per opname de ingrepen in volgorde van datum."""
    procs = gemarkeerd.procedure_namen(procedures)
    opnames: dict[str, list[dict]] = {}
    for r in rijen:
        opnames.setdefault(r["opname_id"], []).append(r)
    uit = []
    for opname_id, lijst_ in opnames.items():
        lijst_.sort(key=lambda r: (r["date_procedure"] or date.min, r["ingreep_id"]))
        eerste = lijst_[0]
        uit.append({
            "opname_id": opname_id,
            "patient_id": eerste["patient_id"],
            "geslacht": eerste.get("geslacht") or None,
            "geboortedatum": _iso(eerste.get("geboortedatum")),
            "eerste_ingreep": _iso(eerste["date_procedure"]),
            "arts": namen.get((eerste["arts_email"] or "").lower(), eerste["arts_email"]),
            "assistent": next((r["assistent"] for r in lijst_ if r.get("assistent")), None),
            "ontslag_datum": _iso(eerste.get("ontslag_datum")),
            "ingrepen": [{"ingreep_id": r["ingreep_id"], "datum": _iso(r["date_procedure"]), "procedures": procs.get(r["ingreep_id"], [])} for r in lijst_],
        })
    uit.sort(key=lambda o: (o["eerste_ingreep"] or "", o["opname_id"]), reverse=True)
    return uit


# --- Eén opname ---

OPNAME_INGREPEN_SQL = """
SELECT ingreep_id, patient_id, date_procedure, arts_email, assistent
FROM procedures_production.ingrepen
WHERE opname_id = %(opname_id)s
ORDER BY date_procedure, ingreep_id
"""
OPNAME_SQL = """
SELECT ontslag_datum, ontslag_details
FROM procedures_production.opnames
WHERE opname_id = %(opname_id)s
"""
# De recentste brief per ingreep (zie AI-brief in CLAUDE.md: lees altijd de recentste).
BRIEVEN_SQL = """
SELECT DISTINCT ON (ingreep_id) ingreep_id, aibrief
FROM procedures_production.aibrieven_ingrepen
WHERE ingreep_id = ANY(%(ids)s)
ORDER BY ingreep_id, date_entry DESC
"""
UPSERT_SQL = """
INSERT INTO procedures_production.opnames (opname_id, patient_id, ontslag_datum, ontslag_details, user_retool, date_entry)
VALUES (%(opname_id)s, %(patient_id)s, %(ontslag_datum)s, %(ontslag_details)s, %(user)s, NOW())
ON CONFLICT (opname_id) DO UPDATE SET
  ontslag_datum = EXCLUDED.ontslag_datum,
  ontslag_details = EXCLUDED.ontslag_details,
  patient_id = EXCLUDED.patient_id,
  user_retool = EXCLUDED.user_retool,
  date_entry = EXCLUDED.date_entry
"""


async def opname_ingrepen(opname_id: str) -> list[dict]:
    return await _alle(OPNAME_INGREPEN_SQL, {"opname_id": opname_id})


async def gegevens(opname_id: str, ids: list[int]) -> tuple[dict | None, list[dict], dict[int, str]]:
    """Bewaard ontslag (of None), procedurerijen en de recentste brief per ingreep."""
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor(row_factory=dict_row)
        await cur.execute(OPNAME_SQL, {"opname_id": opname_id})
        opname = await cur.fetchone()
        await cur.execute(ingrepen.PROCEDURES_SQL, {"ids": ids})
        procedures = await cur.fetchall()
        await cur.execute(BRIEVEN_SQL, {"ids": ids})
        brieven = {b["ingreep_id"]: b["aibrief"] for b in await cur.fetchall() if (b["aibrief"] or "").strip()}
    return opname, procedures, brieven


def controleer_opname(rijen: list[dict], groep_emails: set[str]) -> None:
    """Een opname hoort bij de groep als ze ingrepen heeft en die allemaal van artsen van de groep zijn; anders LookupError (404).
    Een opname-id met meerdere patiënten (oude data) wordt geweigerd (ValueError)."""
    if not rijen or any((r["arts_email"] or "").lower() not in groep_emails for r in rijen):
        raise LookupError
    if len({r["patient_id"] for r in rijen}) > 1:
        raise ValueError


async def bewaar(opname_id: str, patient_id: str, ontslag_datum: date, details: dict, email: str) -> None:
    async with db.pool.connection(timeout=5) as conn:
        await conn.execute(UPSERT_SQL, {
            "opname_id": opname_id, "patient_id": patient_id, "ontslag_datum": ontslag_datum,
            "ontslag_details": Jsonb(details), "user": email,
        })
