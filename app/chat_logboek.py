"""Logboek van de chat: elke vraag met antwoord, gebruikte gereedschappen, duur en tokens (procedures_production.chat_logboek).

Enkel de admins zien dit (`/api/chat/logboek`). Dit staat bewust in een tabel en niet in Cloud Logging: de stdout-log bevat nooit vragen of
antwoorden (zie CLAUDE.md). Bewaartermijn 12 maanden; `ruim_op` verwijdert oudere rijen (hoogstens eens per dag per instantie).
Schrijven mislukt nooit luid: ontbreekt de tabel (tabel nog niet aangemaakt), dan werkt de chat gewoon zonder logboek.
"""

import time
from datetime import date

from psycopg.types.json import Jsonb

from app import db
from app.auth import log
from app.db import fout_tekst
from app.tarificatie import _alle

BEWAARTERMIJN = "12 months"
PER_PAGINA = 50
MAX_TEKST = 20000
_laatste_opruiming = 0.0

INSERT_SQL = """
INSERT INTO procedures_production.chat_logboek
    (ortho_group, gebruiker_email, vraag, antwoord, gereedschappen, model, duur_ms, tokens_in, tokens_uit, fout)
VALUES (%(groep)s, %(email)s, %(vraag)s, %(antwoord)s, %(gereedschappen)s, %(model)s, %(duur_ms)s, %(tokens_in)s, %(tokens_uit)s, %(fout)s)
RETURNING id
"""
BEOORDEEL_SQL = "UPDATE procedures_production.chat_logboek SET beoordeling = %(waarde)s WHERE id = %(id)s AND gebruiker_email = %(email)s"
AANTAL_SQL = "SELECT count(*) AS n FROM procedures_production.chat_logboek WHERE gebruiker_email = %(email)s AND tijdstip > now() - interval '1 day'"
OPRUIMEN_SQL = f"DELETE FROM procedures_production.chat_logboek WHERE tijdstip < now() - interval '{BEWAARTERMIJN}'"


async def schrijf(groep: str, email: str, vraag: str, antwoord: str | None, gereedschappen: list[dict], model: str,
                  duur_ms: int, tokens_in: int | None, tokens_uit: int | None, fout: str | None) -> int | None:
    """Bewaart één vraag; geeft het logboek-id (voor de beoordeling) of None als het niet lukte."""
    try:
        async with db.pool.connection(timeout=5) as conn:
            cur = await conn.execute(INSERT_SQL, {
                "groep": groep, "email": email.lower(), "vraag": vraag[:MAX_TEKST], "antwoord": (antwoord or "")[:MAX_TEKST] or None,
                "gereedschappen": Jsonb(gereedschappen), "model": model, "duur_ms": duur_ms, "tokens_in": tokens_in, "tokens_uit": tokens_uit, "fout": fout,
            })
            rij = await cur.fetchone()
        await ruim_op()
        return rij[0] if rij else None
    except Exception as exc:
        log.warning("chatlogboek niet bewaard fout=%s", fout_tekst(exc))
        return None


async def ruim_op() -> None:
    global _laatste_opruiming
    if time.monotonic() - _laatste_opruiming < 86400 and _laatste_opruiming:
        return
    _laatste_opruiming = time.monotonic()
    try:
        async with db.pool.connection(timeout=5) as conn:
            await conn.execute(OPRUIMEN_SQL)
    except Exception as exc:
        log.warning("chatlogboek opruimen mislukt fout=%s", fout_tekst(exc))


async def beoordeel(logboek_id: int, email: str, waarde: int) -> bool:
    """Duim omhoog (1) of omlaag (-1) op een eigen vraag. Geeft False als de rij niet van deze gebruiker is."""
    async with db.pool.connection(timeout=5) as conn:
        cur = await conn.execute(BEOORDEEL_SQL, {"waarde": waarde, "id": logboek_id, "email": email.lower()})
        return cur.rowcount > 0


async def vragen_laatste_dag(email: str) -> int:
    """Voor de dagelijkse limiet; bij een fout (tabel ontbreekt) geldt de limiet niet."""
    try:
        return (await _alle(AANTAL_SQL, {"email": email.lower()}))[0]["n"]
    except Exception:
        return 0


def bouw_filter(groep: str, gebruiker: str | None, van: date | None, tot: date | None, fouten: bool, beoordeling: int | None, q: str | None) -> tuple[str, dict]:
    delen = ["ortho_group = %(groep)s"]
    params: dict = {"groep": groep}
    if gebruiker:
        delen.append("gebruiker_email = %(gebruiker)s")
        params["gebruiker"] = gebruiker.lower()
    if van:
        delen.append("tijdstip >= %(van)s")
        params["van"] = van
    if tot:
        delen.append("tijdstip < %(tot)s::date + 1")
        params["tot"] = tot
    if fouten:
        delen.append("fout IS NOT NULL")
    if beoordeling in (-1, 1):
        delen.append("beoordeling = %(beoordeling)s")
        params["beoordeling"] = beoordeling
    if q and q.strip():
        delen.append("(vraag ILIKE %(q)s OR antwoord ILIKE %(q)s)")
        params["q"] = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return " AND ".join(delen), params


async def lijst(groep: str, gebruiker: str | None, van: date | None, tot: date | None, fouten: bool, beoordeling: int | None, q: str | None, pagina: int) -> dict:
    where, params = bouw_filter(groep, gebruiker, van, tot, fouten, beoordeling, q)
    samenvatting = (await _alle(f"""
        SELECT count(*) AS vragen, count(*) FILTER (WHERE fout IS NOT NULL) AS fouten, coalesce(sum(tokens_in), 0) AS tokens_in,
               coalesce(sum(tokens_uit), 0) AS tokens_uit, count(*) FILTER (WHERE beoordeling = 1) AS positief,
               count(*) FILTER (WHERE beoordeling = -1) AS negatief, count(DISTINCT gebruiker_email) AS gebruikers,
               coalesce(round(avg(duur_ms)), 0) AS gemiddelde_duur_ms
        FROM procedures_production.chat_logboek WHERE {where}""", params))[0]
    rijen = await _alle(f"""
        SELECT id, tijdstip, gebruiker_email, vraag, antwoord, gereedschappen, model, duur_ms, tokens_in, tokens_uit, fout, beoordeling
        FROM procedures_production.chat_logboek WHERE {where} ORDER BY tijdstip DESC, id DESC LIMIT %(limit)s OFFSET %(offset)s""",
        {**params, "limit": PER_PAGINA, "offset": (pagina - 1) * PER_PAGINA})
    return {"samenvatting": {k: int(v) for k, v in samenvatting.items()}, "rijen": rijen, "per_pagina": PER_PAGINA}


async def gebruikers(groep: str) -> list[str]:
    return [r["gebruiker_email"] for r in await _alle(
        "SELECT DISTINCT gebruiker_email FROM procedures_production.chat_logboek WHERE ortho_group = %(groep)s ORDER BY 1", {"groep": groep})]


def tabel_ontbreekt(exc: BaseException) -> bool:
    return getattr(exc, "sqlstate", None) == "42P01"
