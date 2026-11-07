from datetime import date

from fastapi.testclient import TestClient

from app import ingrepen, patient_zoek, patienten, planning, tarificatie
from app.main import app
from tests.test_ingrepen import ARTSEN, RIJ
from tests.test_planning import login

PLAN = {"datum": "2026-10-24", "planning_hash": "0123456789ab", "beschrijving": "TKP", "domein": "Knie", "arts_email": "andere@azdelta.be"}
PATIENT = {"patient_id": "P1", "geboortedatum": date(1970, 10, 2), "geslacht": "Man", "lengte": "180", "gewicht": "80", "bmi": "24.7", "asa_klasse": "2"}
NIEUW = {"patient_id": "1234567890", "geslacht": "man", "geboortedatum": "1980-05-01", "lengte": 180, "gewicht": 80}


def fake(monkeypatch, patient=PATIENT, rijen=(), plan=PLAN, assistent=False):
    gezien = {}

    async def artsen(ortho_group):
        return ARTSEN

    async def is_assistent(ortho_group, email, vandaag):
        return assistent

    async def laad(ortho_group, patient_id):
        gezien["laad"] = (ortho_group, patient_id)
        return patient

    async def zoek(emails, regio, van, tot, q, pagina, ids=None, patient_id=None):
        gezien["zoek"] = (emails, patient_id)
        return {"totaal": len(rijen), "rijen": list(rijen), "procedures": {}}

    async def geplande(ortho_group, patient_id, van):
        return plan

    async def maak_aan(*args):
        gezien["aangemaakt"] = args
        return "abcdefabcdef"

    async def planning_artsen(ortho_group):
        return [{"naam": "dr. Test", "email": "Dr.Test@azdelta.be"}]

    async def zet_planning(ortho_group, patient_id, arts_email, vandaag):
        gezien["planning_gezet"] = (patient_id, arts_email)
        return "feedfeedfeed"

    monkeypatch.setattr(planning, "artsen", planning_artsen)
    monkeypatch.setattr(patient_zoek, "zet_planning", zet_planning)
    monkeypatch.setattr(ingrepen, "artsen", artsen)
    monkeypatch.setattr(ingrepen, "is_assistent", is_assistent)
    monkeypatch.setattr(ingrepen, "zoek", zoek)
    monkeypatch.setattr(patienten, "laad", laad)
    monkeypatch.setattr(tarificatie, "geplande_ingreep", geplande)
    monkeypatch.setattr(patient_zoek, "maak_aan", maak_aan)
    monkeypatch.setattr(planning, "vandaag", lambda: date(2026, 10, 24))
    return gezien


def test_zonder_sessie_401():
    c = TestClient(app)
    assert c.get("/api/patienten/P1").status_code == 401
    assert c.post("/api/patienten", json=NIEUW).status_code == 401


def test_buiten_de_groep_403(monkeypatch):
    fake(monkeypatch)

    async def andere_groep(ortho_group):
        return [{"naam": "x", "email": "x@azdelta.be", "actief": True}]

    monkeypatch.setattr(ingrepen, "artsen", andere_groep)
    assert login(monkeypatch).get("/api/patienten/P1").status_code == 403
    assert login(monkeypatch).post("/api/patienten", json=NIEUW).status_code == 403


def test_ongeldig_patientnummer_422(monkeypatch):
    fake(monkeypatch)
    assert login(monkeypatch).get("/api/patienten/a%20b;x").status_code == 422


def test_met_ingreep_toont_geen_planning_van_dezelfde_dag(monkeypatch):
    gezien = fake(monkeypatch, rijen=[{**RIJ, "date_procedure": date(2026, 10, 25)}])
    r = login(monkeypatch).get("/api/patienten/P1").json()
    assert gezien["laad"] == ("AZDelta", "P1") and gezien["zoek"][1] == "P1"
    assert len(r["ingrepen"]) == 1 and r["planning"] is None and r["patient"]["geslacht"] == "Man"


def test_zonder_ingreep_maar_met_planning(monkeypatch):
    fake(monkeypatch)
    r = login(monkeypatch).get("/api/patienten/P1").json()
    assert r["ingrepen"] == [] and r["planning"]["planning_hash"] == "0123456789ab"
    assert r["planning"]["arts"] == "dr. Andere"  # naam van de geplande arts, onder de titel


def test_planning_van_arts_buiten_de_groep_blijft_verborgen(monkeypatch):
    fake(monkeypatch, plan={**PLAN, "arts_email": "vreemd@elders.be"})
    assert login(monkeypatch).get("/api/patienten/P1").json()["planning"] is None


def test_onbekende_patient(monkeypatch):
    fake(monkeypatch, patient=None)
    r = login(monkeypatch).get("/api/patienten/P9").json()
    assert (r["patient"], r["ingrepen"], r["planning"]) == (None, [], None)


def test_nieuwe_patient_aanmaken(monkeypatch):
    gezien = fake(monkeypatch, patient=None)
    r = login(monkeypatch).post("/api/patienten", json=NIEUW)
    assert r.json() == {"patient_id": "1234567890", "planning_hash": "abcdefabcdef"}
    assert gezien["aangemaakt"][0] == "AZDelta" and gezien["aangemaakt"][6] == "dr.test@azdelta.be"


def test_nieuwe_patient_bestaat_al_409(monkeypatch):
    fake(monkeypatch)
    assert login(monkeypatch).post("/api/patienten", json=NIEUW).status_code == 409


def test_nieuwe_patient_ongeldige_waarden_422(monkeypatch):
    fake(monkeypatch, patient=None)
    c = login(monkeypatch)
    assert c.post("/api/patienten", json={**NIEUW, "geboortedatum": "2030-01-01"}).status_code == 422
    assert c.post("/api/patienten", json={**NIEUW, "lengte": 5}).status_code == 422
    assert c.post("/api/patienten", json={**NIEUW, "geslacht": "Man"}).status_code == 422
    assert c.post("/api/patienten", json={**NIEUW, "patient_id": "a b"}).status_code == 422


def niet_arts(monkeypatch):
    async def andere(ortho_group):
        return [{"naam": "x", "email": "x@azdelta.be", "actief": True}]

    async def andere_artsen(ortho_group):
        return [{"naam": "dr. Andere", "email": "Andere@azdelta.be"}]

    monkeypatch.setattr(ingrepen, "artsen", andere)
    monkeypatch.setattr(planning, "artsen", andere_artsen)  # de aangemelde gebruiker is zelf geen arts


def test_assistent_maakt_patient_aan_zonder_arts_in_de_planning(monkeypatch):
    gezien = fake(monkeypatch, patient=None, assistent=True)
    niet_arts(monkeypatch)
    r = login(monkeypatch).post("/api/patienten", json=NIEUW)
    assert r.status_code == 200 and gezien["aangemaakt"][6] is None  # de arts kiest in de tarificatie


def test_nieuwe_ingreep_voor_bestaande_patient(monkeypatch):
    gezien = fake(monkeypatch, plan=None)
    r = login(monkeypatch).post("/api/patienten/P1/nieuwe-ingreep")
    assert r.json() == {"patient_id": "P1", "planning_hash": "feedfeedfeed"}
    assert gezien["planning_gezet"] == ("P1", "dr.test@azdelta.be")


def test_nieuwe_ingreep_naast_getarificeerde_planning_mag(monkeypatch):
    fake(monkeypatch, rijen=[{**RIJ, "date_procedure": date(2026, 10, 24)}])  # planning van vandaag is al gerapporteerd
    assert login(monkeypatch).post("/api/patienten/P1/nieuwe-ingreep").status_code == 200


def test_nieuwe_ingreep_met_openstaande_planning_409(monkeypatch):
    gezien = fake(monkeypatch)
    assert login(monkeypatch).post("/api/patienten/P1/nieuwe-ingreep").status_code == 409
    assert "planning_gezet" not in gezien


def test_nieuwe_ingreep_onbekende_patient_404_en_assistent_zonder_arts(monkeypatch):
    fake(monkeypatch, patient=None)
    assert login(monkeypatch).post("/api/patienten/P9/nieuwe-ingreep").status_code == 404
    gezien = fake(monkeypatch, plan=None, assistent=True)
    niet_arts(monkeypatch)
    assert login(monkeypatch).post("/api/patienten/P1/nieuwe-ingreep").status_code == 200
    assert gezien["planning_gezet"][1] is None


def test_planning_zonder_arts_blijft_zichtbaar_en_planning_json():
    plan = {**PLAN, "arts_email": None}
    assert patient_zoek.zichtbare_planning(plan, [], {"dr.test@azdelta.be"})["arts_email"] == ""
    assert "arts_email" not in patient_zoek.planning_json(None, date(2026, 10, 24))


def test_nieuwe_ingreep_buiten_de_groep_403_en_zonder_sessie_401(monkeypatch):
    fake(monkeypatch)
    niet_arts(monkeypatch)
    assert login(monkeypatch).post("/api/patienten/P1/nieuwe-ingreep").status_code == 403
    assert TestClient(app).post("/api/patienten/P1/nieuwe-ingreep").status_code == 401


def test_patientnummer_van_azdelta_heeft_10_cijfers(monkeypatch):
    gezien = fake(monkeypatch, patient=None)
    c = login(monkeypatch)
    for fout in ("12345678", "123456789", "12345678901", "O123456789", "1234 56789"):
        r = c.post("/api/patienten", json={**NIEUW, "patient_id": fout})
        assert r.status_code == 422, fout
        if fout.isascii() and " " not in fout:  # een spatie of een ander teken stuit al op de algemene controle van het formaat
            assert "10 cijfers" in r.json()["detail"], fout
    assert "aangemaakt" not in gezien
    assert c.post("/api/patienten", json=NIEUW).status_code == 200


def test_zoeken_blijft_tolerant_en_geeft_de_regel_mee(monkeypatch):
    fake(monkeypatch, patient=None)
    r = login(monkeypatch).get("/api/patienten/12345678").json()  # oude nummers van 8 tekens bestaan echt
    assert r["patient"] is None and r["patient_id_regel"] == {"patroon": r"^\d{10}$", "uitleg": "10 cijfers"}


def test_lengte_gewicht_en_asa_zijn_optioneel(monkeypatch):
    gezien = fake(monkeypatch, patient=None)
    c = login(monkeypatch)
    r = c.post("/api/patienten", json={"patient_id": "1234567890", "geslacht": "vrouw", "geboortedatum": "1980-05-01", "asa_klasse": "ASA klasse II"})
    assert r.status_code == 200 and gezien["aangemaakt"][4:6] == (None, None) and gezien["aangemaakt"][-1] == "ASA klasse II"
    assert c.post("/api/patienten", json={**NIEUW, "asa_klasse": "ASA 9"}).status_code == 422
    assert c.post("/api/patienten", json={**NIEUW, "gewicht": 72.5}).status_code == 422  # kolom is bigint: hele getallen


def test_bmi_en_planning():
    assert patient_zoek.bmi(80, 180) == 24.7
    assert patient_zoek.planning_json("a@b.be", date(2026, 10, 24)) == {
        "date_procedure": "2026-10-24", "arts_email": "a@b.be", "geplande_procedure_keys": []}
