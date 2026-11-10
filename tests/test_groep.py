"""De groep (ortho_group) per aanvraag: afgeleid uit de gebruiker, of gekozen door een admin."""

from datetime import date

from app import groep, ingrepen, patient_zoek, planning
from app.config import settings
from tests.test_planning import login

ARTSEN_PER_GROEP = {
    "AZDelta": [{"naam": "dr. Test", "email": "dr.test@azdelta.be", "actief": True}],
    "MM": [{"naam": "dr. Mahieu", "email": "peter.mahieu@mijnziekenhuis.be", "actief": True}],
}


def fake(monkeypatch, eigen_groep=None, admin=False):
    gezien = []

    async def artsen(ortho_group):
        gezien.append(ortho_group)
        return ARTSEN_PER_GROEP.get(ortho_group, [])

    async def is_assistent(ortho_group, email, vandaag):
        return False

    async def van_gebruiker(email, vandaag):
        return eigen_groep

    async def zoek(emails, regio, van, tot, q, pagina):
        return {"totaal": 0, "rijen": [], "procedures": {}}

    monkeypatch.setattr(ingrepen, "artsen", artsen)
    monkeypatch.setattr(ingrepen, "is_assistent", is_assistent)
    monkeypatch.setattr(ingrepen, "zoek", zoek)
    monkeypatch.setattr(groep, "groep_van_gebruiker", van_gebruiker)
    monkeypatch.setattr(planning, "vandaag", lambda: date(2026, 10, 24))
    monkeypatch.setattr(settings, "admin_emails", frozenset({"dr.test@azdelta.be"}) if admin else frozenset())
    return gezien


def test_gebruiker_werkt_in_de_eigen_groep(monkeypatch):
    gezien = fake(monkeypatch, eigen_groep="MM")
    # login() meldt dr.test@azdelta.be aan, die in MM geen arts is: 403 én de query liep op MM
    assert login(monkeypatch).get("/api/ingrepen").status_code == 403
    assert gezien == ["MM"]


def test_gebruiker_zonder_groep_valt_terug_op_de_standaard(monkeypatch):
    gezien = fake(monkeypatch, eigen_groep=None)
    assert login(monkeypatch).get("/api/ingrepen").status_code == 200
    assert gezien == ["AZDelta"]


def test_niet_admin_kan_groep_niet_kiezen(monkeypatch):
    fake(monkeypatch)
    c = login(monkeypatch)
    assert c.get("/api/groepen").status_code == 403
    assert c.put("/api/groep", json={"groep": "MM"}).status_code == 403
    assert c.get("/api/ingrepen").status_code == 200  # blijft in de eigen groep


def test_admin_wisselt_van_groep(monkeypatch):
    gezien = fake(monkeypatch, admin=True)
    c = login(monkeypatch)
    assert c.get("/api/groepen").json() == {"groepen": ["AZDelta", "MM"], "gekozen": "AZDelta", "standaard": "AZDelta"}
    assert c.put("/api/groep", json={"groep": "MM"}).json() == {"gekozen": "MM"}
    assert c.get("/api/groepen").json()["gekozen"] == "MM"
    c.get("/api/ingrepen")
    assert gezien[-1] == "MM"  # admin ziet MM, niet AZDelta
    c.put("/api/groep", json={"groep": "AZDelta"})
    c.get("/api/ingrepen")
    assert gezien[-1] == "AZDelta"


def test_onbekende_groep_422(monkeypatch):
    fake(monkeypatch, admin=True)
    c = login(monkeypatch)
    assert c.put("/api/groep", json={"groep": "Onbestaand"}).status_code == 422
    assert c.get("/api/groepen").json()["gekozen"] == "AZDelta"


def test_me_meldt_of_de_gebruiker_admin_is(monkeypatch):
    fake(monkeypatch, admin=True)
    assert login(monkeypatch).get("/auth/me").json()["admin"] is True
    fake(monkeypatch, admin=False)
    assert login(monkeypatch).get("/auth/me").json()["admin"] is False


def test_patientnummer_mm_enkel_cijfers():
    assert patient_zoek.klopt_patient_id("MM", "12345")
    assert patient_zoek.klopt_patient_id("MM", "1234567")
    assert not patient_zoek.klopt_patient_id("MM", "12A45")
    assert not patient_zoek.klopt_patient_id("MM", "")
    assert not patient_zoek.klopt_patient_id("AZDelta", "12345")
