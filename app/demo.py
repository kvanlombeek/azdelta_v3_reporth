"""Demo-modus (demo.reporth.be): zonder login, acht fictieve patiënten, alles in de groep AZDemo.

De bezoeker kiest een patiënt, de server zet de geplande ingreep van die patiënt op vandaag, en vanaf dan loopt de
gewone flow (tarificatie, detailformulier, brief). Wat de bezoeker bewaart, hoort enkel bij zijn eigen sessie: de
ingreep-id's staan in de sessiecookie en elk endpoint met een ingreep-id weigert andere (404).
"""

import logging
import time
from datetime import date

from fastapi import HTTPException, Request
from psycopg.types.json import Jsonb

from app import db
from app.config import ORTHO_GROUP, settings

DEMO_URL = "https://demo.reporth.be"
DEMO_TITEL = "Demo Reporth"
DEMO_TAGLINE = "Fast and efficient procedure based reporting"


def head_tags() -> str:
    """Titel en deelvoorbeeld (WhatsApp, LinkedIn, ...) voor de demo. Vaste waarden, dus niets om te escapen.
    Crawlers voeren geen JavaScript uit: dit moet in de HTML staan die de server teruggeeft."""
    return "\n    ".join(
        [
            f"<title>{DEMO_TITEL}</title>",
            f'<meta name="description" content="{DEMO_TAGLINE}" />',
            '<meta name="robots" content="noindex, nofollow" />',
            '<meta name="theme-color" content="#003545" />',
            '<meta property="og:type" content="website" />',
            '<meta property="og:site_name" content="Reporth" />',
            f'<meta property="og:title" content="{DEMO_TITEL}" />',
            f'<meta property="og:description" content="{DEMO_TAGLINE}" />',
            f'<meta property="og:url" content="{DEMO_URL}/" />',
            f'<meta property="og:image" content="{DEMO_URL}/og-demo.png" />',
            '<meta property="og:image:type" content="image/png" />',
            '<meta property="og:image:width" content="1200" />',
            '<meta property="og:image:height" content="630" />',
            '<meta property="og:image:alt" content="Reporth-logo" />',
            '<meta name="twitter:card" content="summary_large_image" />',
            f'<meta name="twitter:title" content="{DEMO_TITEL}" />',
            f'<meta name="twitter:description" content="{DEMO_TAGLINE}" />',
            f'<meta name="twitter:image" content="{DEMO_URL}/og-demo.png" />',
        ]
    )

# SNOMED-codes zoals in de planning (zie tarificatie.LATERALITEIT).
LINKS, RECHTS, GEEN = "7771000", "24028007", "24847006"

# Een opnamenummer heeft 8 cijfers; alle demopatiënten krijgen hetzelfde.
OPNAME_ID = "11111111"

# Geplande tijden en zaal: enkel sfeer; de demo toont geen weekplanning.
ZAAL = "Zaal 1"

# De acht fictieve patiënten. `nr` is stabiel (staat in de URL van de kaart); patient_id staat ook in demo/seed_patienten.sql.
# De procedure_keys van de planning zijn leeg: de arts zoekt de procedure zelf, vertrekkend van de beschrijving.
PROFIELEN = [
    {"nr": 1, "geslacht": "Man", "leeftijd": 68, "comorbiditeiten": ["Arteriële hypertensie", "Hypercholesterolemie"],
     "planning": "Totale heupprothese rechts met robot", "beschrijving": "THP rechts robot",
     "domein": "Heup", "lateraliteit": RECHTS, "verblijf": "Gehospitaliseerd"},
    {"nr": 2, "geslacht": "Vrouw", "leeftijd": 72, "comorbiditeiten": ["Diabetes type 2", "Obesitas (BMI 33)"],
     "planning": "Unicompartimentele knieprothese links", "beschrijving": "UKP links",
     "domein": "Knie", "lateraliteit": LINKS, "verblijf": "Gehospitaliseerd"},
    {"nr": 3, "geslacht": "Man", "leeftijd": 24, "comorbiditeiten": [],
     "planning": "Voorste kruisbandreconstructie rechts na voetbaltrauma", "beschrijving": "VKB reconstructie rechts",
     "domein": "Knie", "lateraliteit": RECHTS, "verblijf": "Ambulant"},
    {"nr": 4, "geslacht": "Vrouw", "leeftijd": 55, "comorbiditeiten": ["Hypothyroïdie"],
     "planning": "Rotatorcuffherstel schouder links, artroscopisch", "beschrijving": "Rotatorcuff herstel links",
     "domein": "Schouder", "lateraliteit": LINKS, "verblijf": "Ambulant"},
    {"nr": 5, "geslacht": "Vrouw", "leeftijd": 61, "comorbiditeiten": ["Diabetes type 2"],
     "planning": "Carpaletunnelrelease rechts, open", "beschrijving": "Cts release open rechts",
     "domein": "Hand/Pols", "lateraliteit": RECHTS, "verblijf": "Ambulant"},
    {"nr": 6, "geslacht": "Man", "leeftijd": 79, "comorbiditeiten": ["Voorkamerfibrillatie met anticoagulantia", "Milde cognitieve stoornis"],
     "planning": "Heupfractuur links, hemiprothese", "beschrijving": "Hemiprothese heup links",
     "domein": "Heup", "lateraliteit": LINKS, "verblijf": "Gehospitaliseerd"},
    {"nr": 7, "geslacht": "Vrouw", "leeftijd": 47, "comorbiditeiten": [],
     "planning": "Hallux valgus correctie rechts", "beschrijving": "Hallux valgus rechts",
     "domein": "Enkel/Voet", "lateraliteit": RECHTS, "verblijf": "Ambulant"},
    {"nr": 8, "geslacht": "Man", "leeftijd": 58, "comorbiditeiten": ["COPD", "Actieve roker"],
     "planning": "Artroscopische partiële meniscectomie knie links", "beschrijving": "Meniscectomie scopie links",
     "domein": "Knie", "lateraliteit": LINKS, "verblijf": "Ambulant"},
]

# De voorinvulling van de detailformulieren leent in de demo de gewoontes van de artsen van deze groep; de bezoeker
# kiest in een popup of hij die gebruikt of blanco start.
# Enkel geaggregeerde waarden (minstens 3 keer en bij meer dan de helft gekozen), nooit gegevens van een patiënt of arts.
# Een bewuste uitzondering op de isolatie per groep, beslist door Kasper (okt 2026) en enkel in de demo.
PREFILL_GROEP = "AZDelta"

MAX_ONTHOUDEN = 50  # ingreep-id's in de sessiecookie (de cookie is maximaal ±4 kB)

# (per sessie, per dag per serverinstantie). De Gemini-calls kosten geld en zijn publiek bereikbaar.
LIMIETEN = {"brief": (5, 100), "zoek": (150, 3000)}
_globaal: dict[tuple[str, str], int] = {}


# Voorgestelde comorbiditeit per demopatiënt (SNOMED-codes uit de keuzelijst CD_COMORB, zoals ze in de patiëntkaart staan).
# In de demo komt die niet uit eerdere ingrepen: bezoekers zien elkaars ingrepen niet.
COMORBIDITEIT = {
    1: ("56265001|74964007", "Hypercholesterolemie"),   # hartlijden, andere
    2: ("73211009|74964007", "Obesitas"),                # diabetes mellitus, andere
    3: ("260413007", None),                              # geen
    4: ("74964007", "Hypothyroïdie"),                    # andere
    5: ("73211009", None),                               # diabetes mellitus
    6: ("56265001|118940003", None),                     # hartlijden, neurologisch
    7: ("260413007", None),                              # geen
    8: ("19829001|74964007", "Actieve roker"),           # longlijden, andere
}


def comorbiditeit_voorstel(patient: str) -> dict:
    """{cd_comorb, tx_comorb_oth} voor een demopatiënt (DEMO-P01…08), anders {}."""
    nr = next((n for n in COMORBIDITEIT if patient_id(n) == patient), None)
    return {} if nr is None else {"cd_comorb": COMORBIDITEIT[nr][0], "tx_comorb_oth": COMORBIDITEIT[nr][1]}


def patient_id(nr: int) -> str:
    return f"DEMO-P{nr:02d}"


def profiel(nr: int) -> dict | None:
    return next((p for p in PROFIELEN if p["nr"] == nr), None)


def kaarten() -> list[dict]:
    """Wat de landingspagina toont."""
    return [{k: p[k] for k in ("nr", "geslacht", "leeftijd", "comorbiditeiten", "planning")} for p in PROFIELEN]


def planning_json(p: dict, vandaag: date) -> dict:
    """De geplande ingreep van een demopatiënt, op vandaag en met de demo-arts (zelfde sleutels als in de Retool-planning)."""
    return {
        "date_procedure": vandaag.isoformat(),
        "geplande_start_tijd": f"{7 + p['nr']}:00",
        "operatie_zaal": ZAAL,
        "campus": settings.demo_campus_code or None,
        "opname_id": OPNAME_ID,
        "ambulant_gehospitaliseerd": p["verblijf"],
        "arts_email": settings.demo_arts_email,
        "domein": p["domein"],
        "beschrijving": p["beschrijving"],
        "lateraliteit": p["lateraliteit"],
        "geplande_procedure_keys": [],
    }


# Enkel de acht demopatiënten van de groep AZDemo; nooit een andere rij.
START_SQL = """
UPDATE procedures_production.patient p
SET geplande_procedure = %(planning)s
WHERE p.patient_id = %(patient_id)s AND p.ortho_group = %(ortho_group)s
RETURNING p.patient_id, left(md5(p.geplande_procedure::text), 12) AS planning_hash
"""


async def start(p: dict, vandaag: date) -> dict | None:
    """Zet de planning van de patiënt op vandaag. None als de demopatiënt niet in de database staat (seed niet gedraaid)."""
    await opruimen()
    params = {"planning": Jsonb(planning_json(p, vandaag)), "patient_id": patient_id(p["nr"]), "ortho_group": ORTHO_GROUP}
    async with db.pool.connection(timeout=5) as conn:
        cur = await conn.execute(START_SQL, params)
        rij = await cur.fetchone()
    return {"patient_id": rij[0], "planning_hash": rij[1]} if rij else None


# --- Opruiming ---

# Dubbele grendel: enkel ingrepen van v3 (imported), van een demopatiënt (DEMO-P…) in groep AZDemo, ouder dan 24 uur.
# De kindrijen (procedures, tarificatie, brieven) verdwijnen via ON DELETE CASCADE.
OPRUIMEN_SQL = """
DELETE FROM procedures_production.ingrepen i
WHERE i.imported
  AND i.date_entry < now() - interval '24 hours'
  AND i.patient_id IN (
      SELECT p.patient_id FROM procedures_production.patient p
      WHERE p.ortho_group = %(ortho_group)s AND p.patient_id LIKE 'DEMO-P%%'
  )
"""
OPRUIM_INTERVAL = 600  # seconden; hoogstens eens per 10 minuten per serverinstantie
_laatste_opruiming = 0.0
log = logging.getLogger("reporth.auth")


async def opruimen() -> int | None:
    """Verwijdert oude demo-ingrepen. Draait vanuit `start` (zolang er bezoekers zijn); een fout houdt de demo niet tegen."""
    global _laatste_opruiming
    if time.monotonic() - _laatste_opruiming < OPRUIM_INTERVAL and _laatste_opruiming:
        return None
    _laatste_opruiming = time.monotonic()
    try:
        async with db.pool.connection(timeout=5) as conn:
            cur = await conn.execute(OPRUIMEN_SQL, {"ortho_group": ORTHO_GROUP})
            aantal = cur.rowcount
    except Exception as exc:
        log.warning("demo-opruiming mislukt fout=%s", type(exc).__name__)
        return None
    log.info("demo-opruiming verwijderd=%d", aantal)
    return aantal


# --- Eigen ingrepen van de bezoeker (sessie) ---

def eigen_ingrepen(request: Request) -> list[int]:
    return [i for i in request.session.get("demo_ingrepen", []) if isinstance(i, int)]


def onthoud(request: Request, ingreep_id: int) -> None:
    if not settings.demo_mode:
        return
    ids = [i for i in eigen_ingrepen(request) if i != ingreep_id] + [ingreep_id]
    request.session["demo_ingrepen"] = ids[-MAX_ONTHOUDEN:]


def controleer_ingreep(request: Request) -> None:
    """Router-afhankelijkheid: in demo-modus enkel de eigen ingrepen (andere = 404, ook als ze bestaan)."""
    if not settings.demo_mode:
        return
    ruw = request.path_params.get("ingreep_id")
    if ruw is None:
        return
    try:
        eigen = int(ruw) in eigen_ingrepen(request)
    except ValueError:
        eigen = False
    if not eigen:
        raise HTTPException(404)


def verbruik(request: Request, soort: str) -> None:
    """Telt een dure aanroep (Gemini) en geeft 429 boven de limiet per sessie of per dag. Geen effect buiten demo-modus."""
    if not settings.demo_mode:
        return
    from app import planning  # hier om een kring met planning te vermijden

    dag = planning.vandaag().isoformat()
    for sleutel in [k for k in _globaal if k[0] != dag]:
        del _globaal[sleutel]
    per_sessie, per_dag = LIMIETEN[soort]
    teller = request.session.get("demo_teller", {})
    if teller.get("dag") != dag:
        teller = {"dag": dag}
    if teller.get(soort, 0) >= per_sessie or _globaal.get((dag, soort), 0) >= per_dag:
        raise HTTPException(429, "Je hebt de limiet van deze demo bereikt. Probeer het morgen opnieuw.")
    teller[soort] = teller.get(soort, 0) + 1
    _globaal[(dag, soort)] = _globaal.get((dag, soort), 0) + 1
    request.session["demo_teller"] = teller
