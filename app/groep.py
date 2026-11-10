"""De ortho_group (ziekenhuis) waarbinnen een aanvraag werkt.

Een gewone gebruiker werkt in de groep waar zijn e-mailadres staat (artsen, of actieve assistenten). Een admin (`ADMIN_EMAILS`)
kiest zelf een groep (bovenaan de pagina) en bekijkt de applicatie dan zoals de artsen van die groep. De demo blijft op `ORTHO_GROUP`.

De groep staat in een `ContextVar` die `kies` per aanvraag zet (zoals `cache.omzeilen`): `groep.huidig.get()` in de routes.
Is er geen groep te vinden (onbekende gebruiker, database onbereikbaar), dan geldt `ORTHO_GROUP`; `api._groep` weigert (403)
wie daar niet bij hoort.
"""

from contextvars import ContextVar
from datetime import date

from fastapi import Request

from app import planning
from app.cache import gecached
from app.config import ORTHO_GROUP, settings
from app.tarificatie import _alle

huidig: ContextVar[str] = ContextVar("ortho_group", default=ORTHO_GROUP)

GROEP_VAN_GEBRUIKER_SQL = """
SELECT ortho_group
FROM procedures_production.artsen
WHERE lower(email) = %(email)s AND ortho_group IS NOT NULL AND ortho_group <> ''
UNION
SELECT ortho_group
FROM procedures_production.assistenten
WHERE lower(email) = %(email)s AND ortho_group IS NOT NULL AND ortho_group <> ''
  AND actief_vanaf <= %(vandaag)s AND (actief_tot IS NULL OR actief_tot >= %(vandaag)s)
"""

GROEPEN_SQL = """
SELECT DISTINCT ortho_group
FROM procedures_production.artsen
WHERE ortho_group IS NOT NULL AND ortho_group <> ''
ORDER BY ortho_group
"""


@gecached(300)
async def groepen() -> list[str]:
    """Alle groepen met artsen (voor de keuze van een admin)."""
    return [r["ortho_group"] for r in await _alle(GROEPEN_SQL, {})]


@gecached(300)
async def groep_van_gebruiker(email: str, vandaag: date) -> str | None:
    """De groep van een arts of actieve assistent; staat hij in meerdere groepen, dan wint `ORTHO_GROUP`, anders de eerste."""
    gevonden = sorted(r["ortho_group"] for r in await _alle(GROEP_VAN_GEBRUIKER_SQL, {"email": email, "vandaag": vandaag}))
    if not gevonden:
        return None
    return ORTHO_GROUP if ORTHO_GROUP in gevonden else gevonden[0]


def is_admin(request: Request) -> bool:
    """Admins kiezen zelf een groep; niet in de demo."""
    user = request.session.get("user") or {}
    return not settings.demo_mode and (user.get("email") or "").lower() in settings.admin_emails


async def bepaal(request: Request) -> str:
    if settings.demo_mode:
        return ORTHO_GROUP
    if is_admin(request):
        return request.session.get("admin_groep") or ORTHO_GROUP
    email = (request.session.get("user") or {}).get("email", "").lower()
    try:
        return await groep_van_gebruiker(email, planning.vandaag()) or ORTHO_GROUP
    except Exception:
        return ORTHO_GROUP


async def kies(request: Request) -> None:
    """Router-afhankelijkheid. (Moet `async` zijn: dan geldt de instelling voor de rest van de aanvraag.)"""
    huidig.set(await bepaal(request))
