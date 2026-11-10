import os

# Testconfiguratie vóór app.config geïmporteerd wordt (overschrijft een lokale .env).
os.environ.update(
    {
        "ENTRA_CLIENT_ID": "test-client-id",
        "ENTRA_CLIENT_SECRET": "test-client-secret",
        "ENTRA_AUTHORITY": "organizations",
        "ENTRA_REDIRECT_URI": "http://testserver/auth/callback",
        "ENTRA_POST_LOGOUT_URI": "http://testserver/auth/logged-out",
        "ENTRA_ALLOWED_TENANTS": "de5dcc4b-b4d4-4eca-8851-2cb8bdd62c7b,0d2411fc-02b6-455e-86db-122a475d9273",
        "ENTRA_ALLOWED_EMAILS": "",
        "SESSION_SECRET": "test-session-secret",
        "SESSION_HTTPS_ONLY": "false",
        "FRONTEND_URL": "/",
        "DEV_LOGIN_EMAIL": "",
        "GEMINI_API_KEY": "",
        # Poort 1 op localhost: bestaat niet, dus de tests raken nooit een echte database.
        "DATABASE_URL": "postgresql://test:test@127.0.0.1:1/test?connect_timeout=1",
    }
)


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def lege_cache():
    """Elke test start met een lege cache (app/cache.py), anders beïnvloeden tests elkaar."""
    from app import cache

    cache.leegmaken()
    cache.omzeilen.set(False)


OPTIES_COMORBIDITEIT = [
    {"code": "73211009", "label": "diabetes mellitus"},
    {"code": "56265001", "label": "hartlijden"},
    {"code": "19829001", "label": "longlijden"},
    {"code": "74964007", "label": "andere"},
    {"code": "260413007", "label": "geen"},
]


@pytest.fixture(autouse=True)
def geen_patientendatabase(monkeypatch):
    """De opties, de laatste comorbiditeit en de momentopname komen uit de database: standaard een vaste, lege variant."""
    from app import patienten

    async def opties():
        return OPTIES_COMORBIDITEIT

    async def momentopname(ortho_group, patient_id, comorbiditeit):
        return {**patienten.LEGE_MOMENTOPNAME, **(comorbiditeit or {})}

    async def laatste(patient_id):
        return {}

    monkeypatch.setattr(patienten, "comorbiditeit_opties", opties)
    monkeypatch.setattr(patienten, "momentopname", momentopname)
    monkeypatch.setattr(patienten, "laatste_comorbiditeit", laatste)


@pytest.fixture(autouse=True)
def geen_groepsdatabase(monkeypatch):
    """De groep van de gebruiker komt uit de database: standaard geen resultaat (dus `ORTHO_GROUP`) en een vaste groepenlijst."""
    from app import groep

    async def van_gebruiker(email, vandaag):
        return None

    async def groepen():
        return ["AZDelta", "MM"]

    monkeypatch.setattr(groep, "groep_van_gebruiker", van_gebruiker)
    monkeypatch.setattr(groep, "groepen", groepen)
