"""Rapport "Gemarkeerde ingrepen": de ingrepen met een algemene markering (`ingrepen.markering`) en een memo (`markering_tekst`).

Enkel lezen. **Persoonlijk** (Kasper, dec 2026), zoals de jaargrafiek: een arts ziet enkel de eigen gemarkeerde ingrepen, een admin die
van één arts van de groep naar keuze, een assistent nooit (zie `planning.mag_jaaroverzicht`). De toegang regelt `api.gemarkeerde_ingrepen`.
"""

from psycopg.rows import dict_row

from app import db, ingrepen

MAX_RIJEN = 500  # veiligheidsgrens; gemarkeerde ingrepen zijn er weinig

# Een ingreep heeft geen ortho_group: de grens is de arts (die `kies_arts` uit de artsen van de groep haalt).
GEMARKEERD_SQL = """
SELECT g.ingreep_id, g.date_procedure, g.patient_id, g.markering_tekst,
       p.geslacht, p.date_of_birth::date AS geboortedatum
FROM procedures_production.ingrepen g
LEFT JOIN procedures_production.patient p ON p.patient_id = g.patient_id
WHERE g.arts_email = %(arts_email)s
  AND g.markering = true
  AND g.markering_tekst <> ''
ORDER BY g.date_procedure DESC, g.ingreep_id DESC
LIMIT %(limit)s
"""


async def gemarkeerde_ingrepen(arts_email: str) -> tuple[list[dict], list[dict], set[int]]:
    """De gemarkeerde ingrepen van één arts, hun procedurerijen en de ingrepen met een bewaarde brief."""
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor(row_factory=dict_row)
        await cur.execute(GEMARKEERD_SQL, {"arts_email": arts_email.lower(), "limit": MAX_RIJEN})
        rijen = await cur.fetchall()
        if not rijen:
            return [], [], set()
        ids = [r["ingreep_id"] for r in rijen]
        await cur.execute(ingrepen.PROCEDURES_SQL, {"ids": ids})
        procedures = await cur.fetchall()
        # Zelfde regel als de historiek: een brief met enkel witruimte telt niet.
        await cur.execute(ingrepen.BRIEVEN_SQL, {"ids": ids})
        met_brief = {b["ingreep_id"] for b in await cur.fetchall() if (b["begin"] or "").strip()}
        return rijen, procedures, met_brief


def procedure_namen(procedures: list[dict]) -> dict[int, list[str]]:
    """Per ingreep de procedurenamen in volgorde, met de zijden erbij ("TKP (Links)"); groepering zoals in de historiek."""
    return {
        i: [f"{p['naam']} ({', '.join(p['zijden'])})" if p["zijden"] else p["naam"] for p in lijst if p["naam"]]
        for i, lijst in ingrepen.procedures_per_ingreep(procedures).items()
    }


def als_json(rijen: list[dict], procedures: list[dict], met_brief: set[int] = frozenset()) -> list[dict]:
    namen = procedure_namen(procedures)
    return [{
        "ingreep_id": r["ingreep_id"],
        "datum": r["date_procedure"].isoformat() if r["date_procedure"] else None,
        "patient_id": r["patient_id"],
        "geboortedatum": r["geboortedatum"].isoformat() if r.get("geboortedatum") else None,
        "geslacht": r.get("geslacht") or None,
        "procedures": namen.get(r["ingreep_id"], []),
        "markering_tekst": (r.get("markering_tekst") or "").strip(),
        "heeft_brief": r["ingreep_id"] in met_brief,
    } for r in rijen]
