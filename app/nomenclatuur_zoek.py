"""RIZIV-nummers opzoeken in nomenclatuur_paar_latest (tarificatie: "RIZIV-nummer zoeken").

Het verblijf (ambulant of gehospitaliseerd) staat al vast bij de ingreep: de arts kiest het niet.
Per resultaat komt de code van dat verblijf terug, ook als de arts de code van de andere variant typte.
Geen patiëntgegevens: enkel referentiedata.
"""

import re

from psycopg.rows import dict_row

from app import db

LIMIET = 25
MIN_TEKENS = 2
MAX_WOORDEN = 6

# Kolomnamen volgen uit het verblijf (whitelist, nooit uit de invoer).
KOLOMMEN = {
    "ambulant": {"code": "riziv_ambulant", "andere": "riziv_gehospitaliseerd", "waarde": "waarde",
                 "actief": "actief_ambulant", "label": "label_short_nl"},
    "gehospitaliseerd": {"code": "riziv_gehospitaliseerd", "andere": "riziv_ambulant", "waarde": "waarde_gehospitaliseerd",
                         "actief": "actief_gehospitaliseerd",
                         "label": "label_short_nl_gehospitaliseerd"},
}


def _sql(verblijf: str, aantal_woorden: int, met_code: bool) -> str:
    k = KOLOMMEN[verblijf]
    woorden = " AND ".join(f"(label_short_nl || ' ' || omschrijving_nl) ILIKE %(w{i})s" for i in range(aantal_woorden)) or "false"
    code = f"({k['code']} LIKE %(prefix)s OR {k['andere']} LIKE %(prefix)s)" if met_code else "false"
    return f"""
        SELECT {k['code']} AS code, {k['andere']} AS andere_code,
               COALESCE({k['label']}, label_short_nl) AS label, COALESCE({k['waarde']}, waarde) AS n_waarde,
               groep_n_nl AS groep,
               ({k['code']} = %(exact)s OR {k['andere']} = %(exact)s) AS exact
        FROM curated_form_fields.nomenclatuur_paar_latest
        WHERE COALESCE({k['actief']}, true) AND ({code} OR ({woorden}))
        ORDER BY exact DESC, ({k['code']} LIKE %(prefix)s) DESC, label_short_nl, {k['code']}
        LIMIT {LIMIET}
    """


def _like(tekst: str) -> str:
    """Letterlijke tekst voor ILIKE: % en _ en \\ worden geëscaped."""
    return "%" + re.sub(r"([\\%_])", r"\\\1", tekst) + "%"


def bouw(q: str, verblijf: str) -> tuple[str, dict] | None:
    """(SQL, parameters) of None als de zoekvraag te kort is. Cijfers zoeken ook op nummer (begin van de code)."""
    q = q.strip()
    if verblijf not in KOLOMMEN or len(q) < MIN_TEKENS:
        return None
    woorden = q.split()[:MAX_WOORDEN]
    cijfers = re.fullmatch(r"\d{2,}", q) is not None
    params: dict = {"prefix": re.sub(r"([\\%_])", r"\\\1", q) + "%" if cijfers else "", "exact": q if cijfers else ""}
    if not cijfers:
        params.update({f"w{i}": _like(w) for i, w in enumerate(woorden)})
    return _sql(verblijf, 0 if cijfers else len(woorden), cijfers), params


async def zoek(q: str, verblijf: str) -> list[dict]:
    opdracht = bouw(q, verblijf)
    if not opdracht:
        return []
    sql, params = opdracht
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor(row_factory=dict_row)
        await cur.execute(sql, params)
        return await cur.fetchall()
