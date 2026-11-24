import asyncio
from datetime import date
from decimal import Decimal

import pytest

from app import demo, patienten, tarificatie_codes
from tests.conftest import OPTIES_COMORBIDITEIT as OPTIES
from tests.test_opslag import NIEUW, PROCEDURE, NOMENCLATUUR, VERZOEK, fake_api, fake_bestaande
from tests.test_planning import login

# De echte functies (de autouse-fixture in conftest vervangt ze op de module).
ECHTE_OPTIES = patienten.comorbiditeit_opties.__wrapped__
ECHTE_MOMENTOPNAME = patienten.momentopname
ECHTE_LAATSTE = patienten.laatste_comorbiditeit

URL = "/api/patient/P1/comorbiditeit"
PATIENT = {
    "patient_id": "P1", "geboortedatum": date(1950, 1, 17), "geslacht": "vrouw", "lengte": 164, "gewicht": 70,
    "bmi": Decimal("26.026174895895306"), "asa_klasse": "ASA klasse I",
    "cd_comorb": "56265001|74964007", "comorbiditeiten": "hartlijden|andere", "tx_comorb_oth": "Hypothyroïdie",
}


# --- valideer ---

def test_valideer_bewaart_in_volgorde_van_de_lijst():
    w = patienten.valideer(["19829001", "56265001"], None, OPTIES)
    assert w == {"cd_comorb": "56265001|19829001", "comorbiditeiten": "hartlijden|longlijden", "tx_comorb_oth": None}


def test_valideer_andere_vraagt_tekst_en_geen_staat_alleen():
    assert patienten.valideer(["74964007"], "  Roker ", OPTIES)["tx_comorb_oth"] == "Roker"
    assert patienten.valideer(["56265001"], "genegeerd", OPTIES)["tx_comorb_oth"] is None
    for codes, andere in [([], None), (["74964007"], " "), (["260413007", "56265001"], None), (["1"], None), (["56265001", "56265001"], None)]:
        with pytest.raises(patienten.ComorbiditeitFout):
            patienten.valideer(codes, andere, OPTIES)


def test_opties_uit_de_database(monkeypatch):
    async def alle(sql, params):
        return [{"waarden": [{"label": "geen", "TechnicalCode": "260413007"}, {"Label": "reuma", "Value": "DI0012"}, "x", {"label": "zonder code"}]}]

    monkeypatch.setattr(patienten, "_alle", alle)
    assert asyncio.run(ECHTE_OPTIES()) == [{"code": "260413007", "label": "geen"}, {"code": "DI0012", "label": "reuma"}]


# --- momentopname ---

def test_momentopname_is_een_kopie_van_de_patient_en_de_gekozen_comorbiditeit_zonder_postcode(monkeypatch):
    async def laad(groep, patient_id):
        assert (groep, patient_id) == ("AZDelta", "P1")
        return PATIENT

    monkeypatch.setattr(patienten, "laad", laad)
    gekozen = patienten.valideer(["56265001", "74964007"], "Hypothyroïdie", OPTIES)
    m = asyncio.run(ECHTE_MOMENTOPNAME("AZDelta", "P1", gekozen))
    assert m["cd_comorb"] == "56265001|74964007" and m["comorbiditeiten"] == "hartlijden|andere" and m["tx_comorb_oth"] == "Hypothyroïdie"
    assert m["patient_gegevens"].obj == {
        "geboortedatum": "1950-01-17", "geslacht": "vrouw", "lengte": 164, "gewicht": 70, "bmi": 26.0, "asa_klasse": "ASA klasse I",
        "comorbiditeiten": {"codes": ["56265001", "74964007"], "labels": ["hartlijden", "andere"], "andere": "Hypothyroïdie"},
    }


def test_momentopname_zonder_comorbiditeit_laat_de_kolommen_leeg(monkeypatch):
    async def laad(groep, patient_id):
        return PATIENT

    monkeypatch.setattr(patienten, "laad", laad)
    m = asyncio.run(ECHTE_MOMENTOPNAME("AZDelta", "P1", None))
    assert m["cd_comorb"] is None and m["patient_gegevens"].obj["comorbiditeiten"] is None and m["patient_gegevens"].obj["bmi"] == 26.0


def test_momentopname_onbekende_patient_zonder_comorbiditeit_is_leeg(monkeypatch):
    async def laad(groep, patient_id):
        return None

    monkeypatch.setattr(patienten, "laad", laad)
    assert asyncio.run(ECHTE_MOMENTOPNAME("AZDelta", "P1", None)) == patienten.LEGE_MOMENTOPNAME


def test_laatste_comorbiditeit(monkeypatch):
    async def alle(sql, params):
        assert params == {"patient_id": "P1"} and "ORDER BY date_procedure DESC" in sql
        return [{"cd_comorb": "260413007", "tx_comorb_oth": None}]

    monkeypatch.setattr(patienten, "_alle", alle)
    assert asyncio.run(ECHTE_LAATSTE("P1")) == {"cd_comorb": "260413007", "tx_comorb_oth": None}


def test_gegevens_voor_de_kaart():
    g = patienten.gegevens(PATIENT)
    assert g["geboortedatum"] == "1950-01-17" and g["bmi"] == 26.0 and "postcode" not in g
    assert g["comorbiditeit"] == {"codes": ["56265001", "74964007"], "andere": "Hypothyroïdie"}
    leeg = patienten.gegevens({"geslacht": None, "geboortedatum": None})
    assert leeg["comorbiditeit"] == {"codes": [], "andere": None} and leeg["bmi"] is None


# --- API ---

def test_ingreep_opslaan_neemt_comorbiditeit_en_momentopname_mee(monkeypatch):
    gezien = fake_api(monkeypatch)
    aangevraagd = []

    async def momentopname(groep, patient_id, comorbiditeit):
        aangevraagd.append((groep, patient_id, comorbiditeit))
        return {"cd_comorb": "x", "comorbiditeiten": "y", "tx_comorb_oth": None, "patient_gegevens": "snapshot"}

    monkeypatch.setattr(patienten, "momentopname", momentopname)
    client = login(monkeypatch)
    nieuw = {**NIEUW, "comorbiditeit": {"codes": ["74964007", "56265001"], "andere": "Roker"}}
    assert client.post("/api/tarificatie/opslaan", json=nieuw).status_code == 200
    assert gezien["bewaar"][1]["ingreep"]["patient_gegevens"] == "snapshot"
    assert aangevraagd[0] == ("AZDelta", "P1", {"cd_comorb": "56265001|74964007", "comorbiditeiten": "hartlijden|andere", "tx_comorb_oth": "Roker"})
    fake_bestaande(monkeypatch)
    assert client.put("/api/tarificatie/ingreep/7", json={**VERZOEK, "comorbiditeit": {"codes": ["260413007"]}}).status_code == 200
    assert aangevraagd[1][1:] == ("P1", {"cd_comorb": "260413007", "comorbiditeiten": "geen", "tx_comorb_oth": None})  # patiënt van de ingreep
    assert client.put("/api/tarificatie/ingreep/7", json=VERZOEK).status_code == 200
    assert aangevraagd[2][2] is None  # niets meegestuurd: de bestaande waarde blijft (COALESCE in de opslag)


@pytest.mark.parametrize("comorbiditeit", [{"codes": []}, {"codes": ["74964007"]}, {"codes": ["260413007", "56265001"]}, {"codes": ["x"]}])
def test_ongeldige_comorbiditeit_422(monkeypatch, comorbiditeit):
    gezien = fake_api(monkeypatch)
    assert login(monkeypatch).post("/api/tarificatie/opslaan", json={**NIEUW, "comorbiditeit": comorbiditeit}).status_code == 422
    assert "bewaar" not in gezien


def test_nieuwe_gehospitaliseerde_ingreep_zonder_comorbiditeit_422(monkeypatch):
    gezien = fake_api(monkeypatch)
    client = login(monkeypatch)
    zonder = {k: v for k, v in NIEUW.items() if k != "comorbiditeit"}
    assert zonder["ambulant_gehospitaliseerd"] == "Gehospitaliseerd"
    r = client.post("/api/tarificatie/opslaan", json=zonder)
    assert r.status_code == 422 and "comorbiditeiten" in r.json()["detail"] and "bewaar" not in gezien
    # Ambulant mag zonder, en een bestaande ingreep wordt niet geblokkeerd.
    assert client.post("/api/tarificatie/opslaan", json={**zonder, "ambulant_gehospitaliseerd": "Ambulant"}).status_code == 200
    fake_bestaande(monkeypatch)
    assert client.put("/api/tarificatie/ingreep/7", json=VERZOEK).status_code == 200


def sciensano_procedure(monkeypatch, formulier):
    async def laad(keys, streng=True):
        return [{**PROCEDURE, "detail_formulier": formulier}], NOMENCLATUUR

    monkeypatch.setattr(tarificatie_codes, "laad", laad)


@pytest.mark.parametrize("formulier", ["_3KnieTKP", "_3KnieTKPRevisie", "_3KnieTKPRSpacer", "_3HeupTHP", "_3HeupTHPR", "_3HeupTHPRSpacer", "_3Rug"])
def test_nieuwe_ambulante_sciensano_ingreep_zonder_comorbiditeit_422(monkeypatch, formulier):
    gezien = fake_api(monkeypatch)
    sciensano_procedure(monkeypatch, formulier)
    client = login(monkeypatch)
    zonder = {**{k: v for k, v in NIEUW.items() if k != "comorbiditeit"}, "ambulant_gehospitaliseerd": "Ambulant"}
    r = client.post("/api/tarificatie/opslaan", json=zonder)
    assert r.status_code == 422 and "Sciensano" in r.json()["detail"] and "bewaar" not in gezien
    assert client.post("/api/tarificatie/opslaan", json={**zonder, "comorbiditeit": NIEUW["comorbiditeit"]}).status_code == 200


def test_niet_sciensano_formulier_blijft_ambulant_zonder_comorbiditeit_mogelijk(monkeypatch):
    fake_api(monkeypatch)
    sciensano_procedure(monkeypatch, "_3KnieArtro")
    client = login(monkeypatch)
    zonder = {**{k: v for k, v in NIEUW.items() if k != "comorbiditeit"}, "ambulant_gehospitaliseerd": "Ambulant"}
    assert client.post("/api/tarificatie/opslaan", json=zonder).status_code == 200


def test_bestaande_sciensano_ingreep_wordt_niet_geblokkeerd(monkeypatch):
    fake_api(monkeypatch)
    sciensano_procedure(monkeypatch, "_3KnieTKP")
    fake_bestaande(monkeypatch)
    assert login(monkeypatch).put("/api/tarificatie/ingreep/7", json={**VERZOEK, "ambulant_gehospitaliseerd": "Ambulant"}).status_code == 200


def test_sciensano_formulieren_bestaan_in_het_register():
    from app import detailformulier, sciensano

    assert sciensano.SCIENSANO_FORMULIEREN <= set(detailformulier.FORMULIEREN)


def test_tarificatie_toont_de_comorbiditeit_van_de_laatste_ingreep_als_voorstel(monkeypatch):
    from tests.test_tarificatie import URL, fake_db

    fake_db(monkeypatch)

    async def laatste(patient_id):
        assert patient_id == "P1"
        return {"cd_comorb": "56265001|74964007", "tx_comorb_oth": "Roker"}

    monkeypatch.setattr(patienten, "laatste_comorbiditeit", laatste)
    d = login(monkeypatch).get(URL).json()
    assert d["patient"]["comorbiditeit"] == {"codes": ["56265001", "74964007"], "andere": "Roker"}


def test_demo_gebruikt_het_demovoorstel_en_leest_geen_ingrepen(monkeypatch):
    from tests.test_tarificatie import fake_db

    fake_db(monkeypatch)

    async def nooit(patient_id):
        raise AssertionError("de demo leest geen eerdere ingrepen van anderen")

    monkeypatch.setattr(patienten, "laatste_comorbiditeit", nooit)
    assert demo.comorbiditeit_voorstel("DEMO-P04") == {"cd_comorb": "74964007", "tx_comorb_oth": "Hypothyroïdie"}
    assert demo.comorbiditeit_voorstel("P1") == {}
    assert all(patienten.codes_van(demo.comorbiditeit_voorstel(demo.patient_id(n))["cd_comorb"]) for n in range(1, 9))


def test_demo_tarificatie_toont_het_demovoorstel(monkeypatch):
    from fastapi.testclient import TestClient

    from app.config import settings
    from app.main import app
    from tests.test_tarificatie import PLAN, fake_db

    fake_db(monkeypatch, plan={**PLAN, "patient_id": "DEMO-P04"})

    async def nooit(patient_id):
        raise AssertionError("de demo leest geen eerdere ingrepen van anderen")

    monkeypatch.setattr(patienten, "laatste_comorbiditeit", nooit)
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "demo_arts_email", "dr.test@azdelta.be")
    demo._globaal.clear()
    d = TestClient(app, follow_redirects=False).get("/api/tarificatie/nieuw/DEMO-P04/abcdef123456").json()
    assert d["patient"]["comorbiditeit"] == {"codes": ["74964007"], "andere": "Hypothyroïdie"}


def test_catalogusregel_markeert_sciensano_procedures():
    from app import procedures

    rij = {
        "procedure_key": "X", "procedure_name": "n", "domein": "Knie", "nc_main_a": None, "nc_main_h": None, "nc_extra": [], "nc_gips": [],
        "nc_beeldvorming": [], "infiltratie": False, "courant": True, "revisie": False, "verschillende_stralen": False,
    }
    assert procedures.catalogusregel({**rij, "detail_formulier": "_3KnieTKP"})["comorbiditeit_verplicht"] is True
    assert procedures.catalogusregel({**rij, "detail_formulier": "_3KnieArtro"})["comorbiditeit_verplicht"] is False
    assert procedures.catalogusregel({**rij, "detail_formulier": None})["comorbiditeit_verplicht"] is False


def n_waarde(monkeypatch, n):
    nomenclatuur = {c: {**i, "n_waarde": n} for c, i in NOMENCLATUUR.items()}

    async def laad(keys, streng=True):
        return [PROCEDURE], nomenclatuur

    monkeypatch.setattr(tarificatie_codes, "laad", laad)


def test_nieuwe_ingreep_met_n_waarde_boven_200_zonder_assistent_422(monkeypatch):
    gezien = fake_api(monkeypatch)
    n_waarde(monkeypatch, "N 201")
    client = login(monkeypatch)
    r = client.post("/api/tarificatie/opslaan", json=NIEUW)
    assert NIEUW["hulp"] == "geen"
    assert r.status_code == 422 and "assistent" in r.json()["detail"] and "bewaar" not in gezien
    # Een assistent of een collega arts volstaat.
    assert client.post("/api/tarificatie/opslaan", json={**NIEUW, "hulp": "assistent", "hulp_id": "42"}).status_code == 200
    assert client.post("/api/tarificatie/opslaan", json={**NIEUW, "hulp": "collega", "hulp_id": "andere@azdelta.be"}).status_code == 200


def test_n_waarde_200_of_lager_vraagt_geen_assistent(monkeypatch):
    fake_api(monkeypatch)
    n_waarde(monkeypatch, "N 200")
    assert login(monkeypatch).post("/api/tarificatie/opslaan", json=NIEUW).status_code == 200


def test_bestaande_ingreep_met_hoge_n_waarde_wordt_niet_geblokkeerd(monkeypatch):
    fake_api(monkeypatch)
    n_waarde(monkeypatch, "N 300")
    fake_bestaande(monkeypatch)
    assert login(monkeypatch).put("/api/tarificatie/ingreep/7", json=VERZOEK).status_code == 200


def test_assistentregel_geldt_niet_in_de_demo(monkeypatch):
    from app import api

    fake_api(monkeypatch)
    n_waarde(monkeypatch, "N 300")
    monkeypatch.setattr(api, "ASSISTENT_BOVEN_N", None)
    assert login(monkeypatch).post("/api/tarificatie/opslaan", json=NIEUW).status_code == 200


def test_detail_verplicht_voor_sciensano_en_extra_formulieren():
    from app import procedures

    rij = {
        "procedure_key": "p", "procedure_name": "P", "domein": None, "nc_main_a": None, "nc_main_h": None, "nc_extra": [], "nc_gips": [],
        "nc_beeldvorming": [], "infiltratie": False, "courant": True, "revisie": False, "verschillende_stralen": False, "detail_formulier": None,
    }
    for formulier, verplicht, comorb in [
        ("_3KnieTKP", True, True), ("_3SchouderArtro", True, False), ("_3SchouderTSPR", True, False), ("_3SchouderTSP", True, False),
        ("_3DuimCMC", True, False), ("_3PolsArtro", True, False), ("_3KnieArtro", True, False), ("_3HeupArtro", True, False), ("_3SchouderInstabiliteit", True, False), ("_3KnieTKPRSpacer", True, True), ("_3Rug", True, True), ("_3IngreepDetails", False, False), (None, False, False),
    ]:
        r = procedures.catalogusregel({**rij, "detail_formulier": formulier})
        assert (r["detail_verplicht"], r["comorbiditeit_verplicht"]) == (verplicht, comorb), formulier
