"""Dagoverzicht: alle geplande ingrepen van één dag voor de hele groep, gegroepeerd per campus, operatiezaal en arts.

Alleen lezen. Alle artsen van de groep mogen dit zien (zelfde regel als de historiek); de ortho_group is de enige grens.
Het patiëntnummer en de geboortedatum gaan bewust niet mee: een overzicht per zaal heeft ze niet nodig.
"""

from datetime import date, timedelta
from itertools import groupby

from psycopg.rows import dict_row

from app import db
from app.planning import PLANNING_KOLOMMEN, tijd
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

# Zelfde "gerapporteerd"-regel als de weekplanning (ingreep tot 1 dag voor of na de geplande datum), maar met de gebruiker die ze opsloeg.
INGREPEN_SQL = """
SELECT ingreep_id, patient_id, date_procedure, user_retool, imported
FROM procedures_production.ingrepen
WHERE patient_id = ANY(%(patient_ids)s)
"""

# Per gevonden ingreep: is er een detailformulier ingevuld (de spiegel in `ingrepen.details` of details op een procedurerij) en een bewaarde brief?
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


async def ingrepen_van_dag(ortho_group: str, dag: date) -> list[dict]:
    params = {"ortho_group": ortho_group, "van": dag.isoformat(), "tot": (dag + timedelta(days=1)).isoformat()}
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor(row_factory=dict_row)
        await cur.execute(DAG_SQL, params)
        rijen = await cur.fetchall()
        if not rijen:
            return []
        await cur.execute(INGREPEN_SQL, {"patient_ids": sorted({r["patient_id"] for r in rijen})})
        ingrepen = await cur.fetchall()
        # Enkel voor de ingrepen die bij een planning horen.
        ids = sorted({i["ingreep_id"] for i in ingrepen if any(i["patient_id"] == r["patient_id"] for r in rijen)})
        details, brieven = set(), set()
        if ids:
            await cur.execute(DETAILS_SQL, {"ids": ids})
            details = {r["ingreep_id"] for r in await cur.fetchall()}
            await cur.execute(BRIEVEN_SQL, {"ids": ids})
            brieven = {r["ingreep_id"] for r in await cur.fetchall() if r["begin"].strip()}
        return koppel_ingrepen(rijen, ingrepen, details, brieven)


def koppel_ingrepen(rijen: list[dict], ingrepen: list[dict], met_details: set[int] = frozenset(), met_brief: set[int] = frozenset()) -> list[dict]:
    """Zet `gerapporteerd` en `getarificeerd_door` (user_retool) op elke planningsrij; bij meerdere ingrepen telt de dichtstbijzijnde."""
    per_patient: dict[str, list[dict]] = {}
    for i in ingrepen:
        per_patient.setdefault(i["patient_id"], []).append(i)
    uit = []
    for r in rijen:
        dichtbij = [i for i in per_patient.get(r["patient_id"], []) if abs((i["date_procedure"] - r["datum"]).days) <= 1]
        eerste = min(dichtbij, key=lambda i: abs((i["date_procedure"] - r["datum"]).days)) if dichtbij else None
        uit.append({**r, "gerapporteerd": bool(dichtbij), "getarificeerd_door": eerste["user_retool"] if eerste else None,
                   "in_v3": bool(eerste and eerste.get("imported")),
                   "ingreep_id": eerste["ingreep_id"] if eerste else None,
                   "heeft_details": bool(eerste and eerste["ingreep_id"] in met_details),
                   "heeft_brief": bool(eerste and eerste["ingreep_id"] in met_brief)})
    return uit


def _ingreep_json(r: dict) -> dict:
    t = tijd(r["starttijd"])
    return {
        "tijd": f"{t[0]}:{t[1]:02d}" if t else "–",
        "domein": (r.get("domein") or "").strip() or None,
        "lateraliteit": LATERALITEIT.get(r.get("lateraliteit") or "") or (r.get("lateraliteit") or None),
        "beschrijving": r["beschrijving"],
        "gerapporteerd": bool(r["gerapporteerd"]),
        "ingreep_id": r.get("ingreep_id") if r["gerapporteerd"] else None,  # de ingreep die bij deze planning hoort (voor de link naar de tarificatie)
        "getarificeerd_door": (r.get("getarificeerd_door") or None) if r["gerapporteerd"] else None,
        "heeft_details": bool(r.get("heeft_details")),
        "heeft_brief": bool(r.get("heeft_brief")),
        "in_v3": bool(r["gerapporteerd"] and r.get("in_v3")),  # ingrepen.imported: nieuwe registraties in v3 (Retool laat het leeg)
    }


def groepeer(rijen: list[dict], campussen: dict[str, str], artsen: dict[str, str]) -> dict:
    """Campus -> zaal -> arts -> ingrepen (op starttijd; zonder leesbare tijd achteraan).

    `campussen`: campuscode -> naam; `artsen`: e-mail (kleine letters) -> naam. Onbekende waarden krijgen een vaste tekst en komen achteraan.
    """
    def campus_naam(r):
        return campussen.get(r["campus_code"] or "") or ONBEKENDE_CAMPUS

    def sleutel(r):
        arts = artsen.get(r["arts_email"] or "") or ONBEKENDE_ARTS
        return (
            campus_naam(r) == ONBEKENDE_CAMPUS, campus_naam(r),
            not r["zaal"], r["zaal"] or "",
            arts == ONBEKENDE_ARTS, arts,
            tijd(r["starttijd"]) or (99, 0),
        )

    campus_lijst = []
    gesorteerd = sorted(rijen, key=sleutel)
    for campus, c_rijen in groupby(gesorteerd, key=campus_naam):
        zalen = []
        for zaal, z_rijen in groupby(c_rijen, key=lambda r: r["zaal"] or ONBEKENDE_ZAAL):
            artsenlijst = []
            for arts, a_rijen in groupby(z_rijen, key=lambda r: artsen.get(r["arts_email"] or "") or ONBEKENDE_ARTS):
                items = [_ingreep_json(r) for r in a_rijen]
                artsenlijst.append({"arts": arts, "ingrepen": items})
            zalen.append({"zaal": zaal, "aantal": sum(len(a["ingrepen"]) for a in artsenlijst), "artsen": artsenlijst})
        campus_lijst.append({"campus": campus, "aantal": sum(z["aantal"] for z in zalen), "zalen": zalen})
    return {"totaal": len(rijen), "campussen": campus_lijst}
