"""Laat de echte database elke SQL-constante in `app/` controleren (parse en plan), zonder iets te schrijven.

Waarom: de tests mocken de database en zien dus niet dat PostgreSQL een query weigert (bv. `AmbiguousParameter`, een kolom
die niet bestaat). Draai dit voor elke deploy, met de proxy aan:

    python scripts/controleer_sql.py

Elke parameter krijgt de waarde NULL (type onbekend, zodat de database het type uit de context moet afleiden: precies
waar het fout kan gaan). Alles gebeurt met `EXPLAIN` in een read-only transactie: er wordt niets uitgevoerd of bewaard.
Statements die niet met SELECT/INSERT/UPDATE/DELETE/WITH beginnen of waar de structuur dynamisch bij komt, worden overgeslagen.
"""

import asyncio
import importlib
import pkgutil
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psycopg  # noqa: E402

import app  # noqa: E402
from app.config import settings  # noqa: E402

PARAMETER = re.compile(r"%\((\w+)\)s")
DML = re.compile(r"^\s*(SELECT|INSERT|UPDATE|DELETE|WITH)\b", re.I)


def sql_constanten() -> list[tuple[str, str]]:
    """(module.naam, sql) van elke hoofdletter-constante in app/ die op SQL lijkt en parameters heeft of een volledig statement is."""
    gevonden = []
    for info in pkgutil.iter_modules(app.__path__):
        module = importlib.import_module(f"app.{info.name}")
        for naam, waarde in vars(module).items():
            if naam.isupper() and isinstance(waarde, str) and DML.match(waarde) and "{" not in waarde:
                gevonden.append((f"{info.name}.{naam}", waarde))
    return gevonden


async def main() -> int:
    fouten = 0
    constanten = sql_constanten()
    for naam, sql in constanten:
        params = {p: None for p in PARAMETER.findall(sql)}
        async with await psycopg.AsyncConnection.connect(settings.database_url) as conn:
            await conn.execute("SET TRANSACTION READ ONLY")
            try:
                await conn.execute("EXPLAIN " + sql, params)
            except Exception as exc:
                fouten += 1
                print(f"FOUT  {naam}: {type(exc).__name__}: {str(exc).splitlines()[0]}")
    print(f"{len(constanten)} statements gecontroleerd, {fouten} met een fout.")
    return 1 if fouten else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
