from datetime import date

from app import brieven_overzicht, ingrepen, planning
from tests.test_ingrepen import ARTSEN
from tests.test_planning import login

RIJ = {
    "ingreep_id": 7, "patient_id": "P1", "procedure_key": "H1", "domein": "Knie", "arts_email": "andere@azdelta.be",
    "datum": date(2026, 10, 27), "type_ai_brief": "selfLearning", "aibrief_origineel": "Dit is een brief.",
    "aibrief": "Dit is een betere brief.", "user_retool": "assistent@azdelta.be", "detailformulier": "_3KnieTKP",
    "procedure_name": "TKP",
}


def fake(monkeypatch, assistent=False):
    gezien = {}

    async def artsen(ortho_group):
        return ARTSEN

    async def is_assistent(ortho_group, email, vandaag):
        return assistent

    async def brieven(emails, arts, procedure_key, domein):
        gezien["brieven"] = (emails, arts, procedure_key, domein)
        return [RIJ]

    async def domeinen(emails):
        return ["Knie"]

    monkeypatch.setattr(ingrepen, "artsen", artsen)
    monkeypatch.setattr(ingrepen, "is_assistent", is_assistent)
    monkeypatch.setattr(brieven_overzicht, "brieven", brieven)
    monkeypatch.setattr(brieven_overzicht, "domeinen", domeinen)
    monkeypatch.setattr(planning, "vandaag", lambda: date(2026, 10, 27))
    return gezien


def test_zonder_sessie_401():
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).get("/api/brieven-overzicht").status_code == 401


def test_diff_segmenten():
    segmenten = brieven_overzicht.diff_segmenten("Dit is een brief.", "Dit is een betere brief.")
    assert "".join(s["tekst"] for s in segmenten if s["soort"] != "toegevoegd") == "Dit is een brief."
    assert "".join(s["tekst"] for s in segmenten if s["soort"] != "verwijderd") == "Dit is een betere brief."
    assert any(s["soort"] == "toegevoegd" for s in segmenten)
    assert brieven_overzicht.diff_segmenten("zelfde", "zelfde") == [{"soort": "gelijk", "tekst": "zelfde"}]


def test_arts_ziet_alle_brieven_van_de_groep(monkeypatch):
    gezien = fake(monkeypatch)
    r = login(monkeypatch).get("/api/brieven-overzicht?arts=andere@azdelta.be&domein=Knie")
    assert r.status_code == 200
    assert gezien["brieven"][0] == ["dr.test@azdelta.be", "andere@azdelta.be"]  # alle artsen van de groep
    assert gezien["brieven"][1:] == ("andere@azdelta.be", None, "Knie")
    brief = r.json()["brieven"][0]
    assert brief["arts"] == "dr. Andere" and brief["aantal_correcties"] == 1
    assert brief["bewaarde_brief"] == "Dit is een betere brief."


def test_onbekende_arts_422(monkeypatch):
    fake(monkeypatch)
    assert login(monkeypatch).get("/api/brieven-overzicht?arts=vreemd@ander.be").status_code == 422


def test_gebruiker_buiten_de_groep_403(monkeypatch):
    fake(monkeypatch)

    async def andere_groep(ortho_group):
        return [{"naam": "dr. Ander", "email": "ander@x.be", "actief": True}]

    monkeypatch.setattr(ingrepen, "artsen", andere_groep)
    assert login(monkeypatch).get("/api/brieven-overzicht").status_code == 403


def test_aantal_correcties_telt_aaneengesloten_wijzigingen():
    assert brieven_overzicht.aantal_correcties(brieven_overzicht.diff_segmenten("zelfde", "zelfde")) == 0
    segmenten = brieven_overzicht.diff_segmenten("Eerste zin. Tweede zin. Derde zin.", "Eerste zin. Andere zin. Derde zin!")
    assert brieven_overzicht.aantal_correcties(segmenten) == 2
