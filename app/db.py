"""PostgreSQL-verbinding (Cloud SQL).

Lokaal via de Cloud SQL Auth Proxy (127.0.0.1:5432). Op Cloud Run via de
Unix-socket die --add-cloudsql-instances aanmaakt (/cloudsql/<instance>).
Enkel DATABASE_URL verschilt; de code is dezelfde.
"""

from psycopg_pool import AsyncConnectionPool

from app.config import settings

# open=False: de pool gaat open in de lifespan van de app (app/main.py).
# Het openen wacht niet op de database, zodat de app ook start als die even onbereikbaar is.
# application_name staat in pg_stat_activity, zodat zichtbaar is welke app hoeveel verbindingen heeft.
pool = AsyncConnectionPool(
    settings.database_url,
    min_size=1,
    max_size=10,
    open=False,
    kwargs={"application_name": "reporth-demo" if settings.demo_mode else "reporth-v3"},
)



def fout_tekst(exc: BaseException) -> str:
    """Voor het log: de foutklasse, bij een databasefout ook de SQLSTATE. Bij fouten in de query zelf (klasse 42, bv. AmbiguousParameter)
    ook de Postgres-melding ("could not determine data type of parameter $5"): die bevat geen gegevens. Andere meldingen kunnen
    waarden bevatten en worden nooit gelogd."""
    tekst = type(exc).__name__
    sqlstate = getattr(exc, "sqlstate", None)
    if not sqlstate:
        return tekst
    tekst += f" sqlstate={sqlstate}"
    if sqlstate.startswith("42"):
        tekst += f" melding={exc.diag.message_primary}"
    return tekst
