from datetime import date

from app import detailformulier, ingrepen, planning, tarificatie
from tests.test_ingrepen import ARTSEN
from tests.test_planning import login

URL = "/api/detailformulier/_3KnieTKP/7"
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

    async def opties(formulier):
        return {"velden": {}, "algemeen": {}, "cementen": {}}

    monkeypatch.setattr(ingrepen, "artsen", artsen)
    monkeypatch.setattr(ingrepen, "is_assistent", is_assistent)
    monkeypatch.setattr(planning, "vandaag", lambda: date(2026, 10, 24))
    monkeypatch.setattr(detailformulier, "ingreep_met_details", ingreep_details)
    monkeypatch.setattr(tarificatie, "opgeslagen_rijen", rijen)
    monkeypatch.setattr(detailformulier, "opties", opties)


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


def test_onbekend_formulier_404(monkeypatch):
    fake(monkeypatch)
    assert login(monkeypatch).get("/api/detailformulier/_3Bestaatniet/7").status_code == 404
    assert login(monkeypatch).post("/api/detailformulier/_3Bestaatniet/7", json={"details": {}}).status_code == 404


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
    assert [o["waarde"] for o in detailformulier.algemene_opties(rijen, "Knie")["CA_ANESTESIE"]] == ["1", "2"]


def test_velden_json_eerste_rij_wint():
    rijen = [
        {"fields": "A", "technical_names": "CD_X", "waarden": [{"label": "ja", "TechnicalCode": "1"}], "verplicht": None},
        {"fields": "B", "technical_names": "CD_X", "waarden": [], "verplicht": None},
    ]
    assert detailformulier.velden_json(rijen) == {"CD_X": {"label": "A", "verplicht": None, "opties": [{"label": "ja", "waarde": "1"}]}}


def test_velden_json_opties_als_tekst():
    rijen = [{"fields": "Uur", "technical_names": "CD_UUR", "waarden": ["1u", {"label": "2u", "TechnicalCode": "u2"}, 5], "verplicht": None}]
    assert detailformulier.velden_json(rijen)["CD_UUR"]["opties"] == [{"label": "1u", "waarde": "1u"}, {"label": "2u", "waarde": "u2"}]


def test_sleutel_toegelaten():
    knie = detailformulier.FORMULIEREN["_3KnieTKP"]
    assert detailformulier.sleutel_toegelaten(knie, "_3KnieTKP_CD_X")
    assert not detailformulier.sleutel_toegelaten(knie, "_3HeupTHP_CD_X")
    assert not detailformulier.sleutel_toegelaten(knie, "CA_POSTOP_WB")  # enkel formulieren met een postoperatief blok


def test_opties_worden_gecachet(monkeypatch):
    import asyncio

    oproepen = []

    async def alle(sql, params):
        oproepen.append(sql)
        return []

    monkeypatch.setattr(tarificatie, "_alle", alle)
    eerste = asyncio.run(detailformulier.opties("_3KnieTKP"))
    assert asyncio.run(detailformulier.opties("_3KnieTKP")) is eerste
    assert len(oproepen) == 3  # één keer ophalen


def test_register_is_consistent():
    """Elk formulier heeft een voorvoegsel, een kenmerk en enkel toegelaten tabellen."""
    for naam, f in detailformulier.FORMULIEREN.items():
        assert f.naam == naam and naam.startswith("_3")
        assert f.voorvoegsel.startswith("_") and f.voorvoegsel.endswith("_") and f.kenmerk
        assert all(tabel in detailformulier.TABELLEN for tabel, _ in f.bronnen)


def test_algemene_labels_per_domein():
    rijen = [
        {"fieldname": "CA_POSTOP_PAINKILLERS", "fieldlabel": "Pijnstilling", "optionlabel": "x", "optionvalue": "1", "domeinen": "Knie, Schouder", "zindex": 1},
        {"fieldname": "CA_ANDERS", "fieldlabel": "Anders", "optionlabel": "y", "optionvalue": "2", "domeinen": "Heup", "zindex": 2},
    ]
    assert detailformulier.algemene_labels(rijen, "Schouder") == {"CA_POSTOP_PAINKILLERS": "Pijnstilling"}
