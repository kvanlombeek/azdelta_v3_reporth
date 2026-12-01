from datetime import date

from fastapi.testclient import TestClient

from app import gemarkeerd, planning
from app.main import app
from tests.test_planning import ARTSEN, login

RIJ = {"ingreep_id": 7, "date_procedure": date(2026, 11, 20), "patient_id": "0123456789", "markering_tekst": " Opvolgen: wondinfectie? ",
       "geslacht": "vrouw", "geboortedatum": date(1960, 3, 4)}
PROCEDURES = [
    {"ingreep_id": 7, "procedure_key": "tkp", "procedure_name": "Totale knieprothese", "lateraliteit": "7771000", "stralen": None},
    {"ingreep_id": 7, "procedure_key": "tkp", "procedure_name": "Totale knieprothese", "lateraliteit": "24028007", "stralen": None},
    {"ingreep_id": 7, "procedure_key": "x", "procedure_name": "Infiltratie", "lateraliteit": "24847006", "stralen": None},
]


def fake(monkeypatch, artsen=ARTSEN):
    calls = []

    async def lijst(ortho_group):
        return artsen

    async def gemarkeerde_ingrepen(arts_email):
        calls.append(arts_email)
        return [RIJ, {**RIJ, "ingreep_id": 8}], PROCEDURES, {7}

    monkeypatch.setattr(planning, "artsen", lijst)
    monkeypatch.setattr(gemarkeerd, "gemarkeerde_ingrepen", gemarkeerde_ingrepen)
    return calls


def test_zonder_sessie_401():
    assert TestClient(app).get("/api/gemarkeerde-ingrepen").status_code == 401


def test_arts_ziet_eigen_gemarkeerde_ingrepen(monkeypatch):
    calls = fake(monkeypatch)
    d = login(monkeypatch).get("/api/gemarkeerde-ingrepen").json()
    assert calls == ["dr.test@azdelta.be"]
    assert d["arts_email"] == "dr.test@azdelta.be" and d["artsen"] == []  # een arts krijgt geen lijst van collega's
    assert d["ingrepen"] == [{
        "ingreep_id": 7, "datum": "2026-11-20", "patient_id": "0123456789", "geboortedatum": "1960-03-04", "geslacht": "vrouw",
        "procedures": ["Totale knieprothese (Links, Rechts)", "Infiltratie"], "markering_tekst": "Opvolgen: wondinfectie?",
        "heeft_brief": True,
    }, {
        "ingreep_id": 8, "datum": "2026-11-20", "patient_id": "0123456789", "geboortedatum": "1960-03-04", "geslacht": "vrouw",
        "procedures": [], "markering_tekst": "Opvolgen: wondinfectie?", "heeft_brief": False,
    }]


def test_arts_ziet_niet_de_ingrepen_van_een_collega(monkeypatch):
    calls = fake(monkeypatch)
    client = login(monkeypatch)
    assert client.get("/api/gemarkeerde-ingrepen?arts=andere@azdelta.be").status_code == 403
    assert client.get("/api/gemarkeerde-ingrepen?arts=ANDERE@azdelta.be").status_code == 403
    assert client.get("/api/gemarkeerde-ingrepen?arts=iemand@elders.be").json()["arts_email"] == "dr.test@azdelta.be"  # nooit buiten de groep
    assert calls == ["dr.test@azdelta.be"]


def test_assistent_of_buitenstaander_403(monkeypatch):
    calls = fake(monkeypatch, artsen=[ARTSEN[1]])  # Dr.Test is geen arts van de groep
    client = login(monkeypatch)
    for q in ("", "?arts=andere@azdelta.be"):
        assert client.get(f"/api/gemarkeerde-ingrepen{q}").status_code == 403
    assert calls == []


def test_admin_kiest_een_arts_van_de_groep(monkeypatch):
    from app.config import settings
    calls = fake(monkeypatch, artsen=[ARTSEN[1]])  # admin is zelf geen arts
    monkeypatch.setattr(settings, "admin_emails", frozenset({"dr.test@azdelta.be"}))
    client = login(monkeypatch)
    d = client.get("/api/gemarkeerde-ingrepen").json()
    assert d["arts_email"] == "andere@azdelta.be" and d["artsen"] == [{"email": "andere@azdelta.be", "naam": "dr. Andere Arts"}]
    assert client.get("/api/gemarkeerde-ingrepen?arts=iemand@elders.be").json()["arts_email"] == "andere@azdelta.be"
    assert calls == ["andere@azdelta.be", "andere@azdelta.be"]


def test_niet_in_de_demo(monkeypatch):
    from app.config import settings
    fake(monkeypatch)
    client = login(monkeypatch)
    monkeypatch.setattr(settings, "demo_mode", True)
    assert client.get("/api/gemarkeerde-ingrepen").status_code == 404


def test_onthouden_arts_enkel_voor_admin(monkeypatch):
    from app.config import settings
    calls = fake(monkeypatch)
    client = login(monkeypatch)
    # Een arts blijft bij zichzelf, ook met een onthouden collega in de browser (geen 403).
    assert client.get("/api/gemarkeerde-ingrepen?onthouden=andere@azdelta.be").json()["arts_email"] == "dr.test@azdelta.be"
    monkeypatch.setattr(settings, "admin_emails", frozenset({"dr.test@azdelta.be"}))
    fake(monkeypatch, artsen=[ARTSEN[1], {"naam": "dr. Derde", "email": "derde@azdelta.be"}])
    assert client.get("/api/gemarkeerde-ingrepen?onthouden=derde@azdelta.be").json()["arts_email"] == "derde@azdelta.be"
    assert client.get("/api/gemarkeerde-ingrepen?onthouden=iemand@elders.be").json()["arts_email"] == "andere@azdelta.be"  # nooit buiten de groep
