from datetime import date

from app import detailformulier, ingrepen, planning, tarificatie
from tests.test_ingrepen import ARTSEN
from tests.test_planning import login

URL = "/api/detailformulier/knie-tkp/7"
INGREEP = {"ingreep_id": 7, "date_procedure": date(2026, 10, 1), "patient_id": "P1", "arts_email": "dr.test@azdelta.be"}


def fake(monkeypatch, ingreep=INGREEP, formulier="_3KnieTKP", details=None):
    async def artsen(groep):
        return ARTSEN

    async def is_assistent(groep, email, vandaag):
        return False

    async def ingreep_details(ingreep_id):
        return {**ingreep, "procedure_key": "K1", "detailformulier": formulier, "details": details if details is not None else {"_3KnieTKP_CD_DIAGS": "x"}}

    async def rijen(ingreep_id):
        return [{"procedure_key": "K1", "procedure_name": "TKP"}], []

    async def opties():
        return {"velden": {}, "algemeen": {}, "cementen": {}}

    monkeypatch.setattr(ingrepen, "artsen", artsen)
    monkeypatch.setattr(ingrepen, "is_assistent", is_assistent)
    monkeypatch.setattr(planning, "vandaag", lambda: date(2026, 10, 24))
    monkeypatch.setattr(detailformulier, "ingreep_met_details", ingreep_details)
    monkeypatch.setattr(tarificatie, "opgeslagen_rijen", rijen)
    monkeypatch.setattr(detailformulier, "opties_knie_tkp", opties)


def test_zonder_sessie_401():
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).get(URL).status_code == 401


def test_eigen_ingreep_geeft_details(monkeypatch):
    fake(monkeypatch)
    r = login(monkeypatch).get(URL)
    assert r.status_code == 200
    assert r.json()["details"] == {"_3KnieTKP_CD_DIAGS": "x"}
    assert r.json()["procedures"] == [{"procedure_key": "K1", "naam": "TKP"}]
    assert r.json()["ingreep"]["datum"] == "2026-10-01"


def test_ingreep_van_andere_arts_van_de_groep_mag(monkeypatch):
    fake(monkeypatch, ingreep={**INGREEP, "arts_email": "andere@azdelta.be"})
    assert login(monkeypatch).get(URL).status_code == 200


def test_ingreep_van_andere_groep_404(monkeypatch):
    fake(monkeypatch, ingreep={**INGREEP, "arts_email": "vreemd@ander.be"})
    assert login(monkeypatch).get(URL).status_code == 404


def test_ander_detailformulier_404(monkeypatch):
    fake(monkeypatch, formulier="_1HeupTHP")
    assert login(monkeypatch).get(URL).status_code == 404


def test_db_fout_503(monkeypatch):
    fake(monkeypatch)

    async def stuk(ingreep_id):
        raise RuntimeError("db")

    monkeypatch.setattr(detailformulier, "ingreep_met_details", stuk)
    assert login(monkeypatch).get(URL).status_code == 503


def test_details_geen_object_geeft_leeg_formulier():
    assert detailformulier.details_json(None) == {}
    assert detailformulier.details_json([1]) == {}


def test_algemene_opties_filtert_op_domein_en_sorteert():
    rijen = [
        {"fieldname": "CA_ANESTESIE", "optionlabel": "b", "optionvalue": "2", "domeinen": "Heup, Knie", "zindex": 2},
        {"fieldname": "CA_ANESTESIE", "optionlabel": "a", "optionvalue": "1", "domeinen": "Knie", "zindex": 1},
        {"fieldname": "CA_ANESTESIE", "optionlabel": "c", "optionvalue": "3", "domeinen": "Heup", "zindex": 3},
        {"fieldname": "CA_ANESTESIE", "optionlabel": "d", "optionvalue": "4", "domeinen": None, "zindex": 4},
    ]
    assert [o["waarde"] for o in detailformulier.algemene_opties(rijen)["CA_ANESTESIE"]] == ["1", "2"]


def test_opties_worden_gecachet(monkeypatch):
    import asyncio

    oproepen = []

    async def alle(sql, params):
        oproepen.append(sql)
        return []

    monkeypatch.setattr(tarificatie, "_alle", alle)
    eerste = asyncio.run(detailformulier.opties_knie_tkp())
    assert asyncio.run(detailformulier.opties_knie_tkp()) is eerste
    assert len(oproepen) == 3  # één keer ophalen
