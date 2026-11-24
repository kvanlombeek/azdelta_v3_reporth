import asyncio
from contextlib import asynccontextmanager
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import markers, db, detailformulier, ingrepen, opslag, planning, tarificatie, tarificatie_codes
from app.main import app
from tests.test_ingrepen import ARTSEN as HISTORIEK_ARTSEN
from tests.test_planning import ARTSEN as PLANNING_ARTSEN
from tests.test_planning import login

KNIE = detailformulier.FORMULIEREN["_3KnieTKP"]
from tests.test_tarificatie import CAMPUSSEN, PLAN

ARTS = {"naam": "dr. Test", "email": "Dr.Test@azdelta.be", "rizivnr": "1-23456-78-901", "internnummer": "11"}
COLLEGA = {"naam": "dr. Andere", "email": "andere@azdelta.be", "rizivnr": "1-11111-11-111", "internnummer": "22"}
PROCEDURE = {
    "procedure_key": "K1", "procedure_name": "TKP", "nc_main_a": "100001", "nc_main_h": "100002", "nc_extra": [], "nc_gips": [],
    "nc_beeldvorming": [], "verschillende_stralen": False, "detail_formulier": None,
}
NOMENCLATUUR = {
    "100001": {"label": "TKP amb", "n_waarde": "N 150", "verblijf": "ambulant", "partner": "100002"},
    "100002": {"label": "TKP hosp", "n_waarde": "N 150", "verblijf": "gehospitaliseerd", "partner": "100001"},
}
VERZOEK = {
    "datum": "2026-10-23", "campus_code": "1100", "opname_id": "204798102", "ambulant_gehospitaliseerd": "Gehospitaliseerd",
    "arts_email": "dr.test@azdelta.be", "hulp": "geen", "hulp_id": None, "regio": "Knie", "lateraliteit": "7771000",
    "procedures": [{"procedure_key": "K1", "selecties": [{"zijde": "Links", "straal": None}]}],
    "rijen": [{"code": "100002", "zijde": "Links", "straal": None}],
}
NIEUW = {**VERZOEK, "patient_id": "P1", "planning_hash": "abcdef123456", "comorbiditeit": {"codes": ["260413007"], "andere": None}}


def fake_voorbereiding(monkeypatch, groepen=None):
    async def arts_van(ortho_group, email):
        if groepen is not None:
            groepen.append(ortho_group)
        return {"dr.test@azdelta.be": ARTS, "andere@azdelta.be": COLLEGA}.get(email.lower())

    async def campussen(ortho_group):
        return CAMPUSSEN

    async def assistenten(ortho_group, datum):
        return [{"internnummer": "42", "naam": "dr. Assistent"}]

    async def laad(keys, streng=True):
        if keys != ["K1"]:
            raise tarificatie_codes.OnbekendeProcedure
        return [PROCEDURE], NOMENCLATUUR

    async def nomenclatuur_van(codes):
        return {c: NOMENCLATUUR[c] for c in codes if c in NOMENCLATUUR}

    monkeypatch.setattr(opslag, "arts_van", arts_van)
    monkeypatch.setattr(tarificatie, "campussen", campussen)
    monkeypatch.setattr(tarificatie, "assistenten", assistenten)
    monkeypatch.setattr(tarificatie_codes, "laad", laad)
    monkeypatch.setattr(tarificatie_codes, "nomenclatuur_van", nomenclatuur_van)


def invoer(**wijzigingen):
    v = {
        **VERZOEK, "datum": date(2026, 10, 23),
        "procedures": [{"procedure_key": "K1", "selecties": [("Links", None)]}],
        "rijen": [{"code": "100002", "zijde": "Links", "straal": None}],
    }
    return {**v, **wijzigingen}


def voorbereid(**wijzigingen):
    return asyncio.run(opslag.voorbereiden("AZDelta", invoer(**wijzigingen), "gebruiker@azdelta.be", "P1"))


# --- voorbereiden ---

def test_voorbereiden_bouwt_rijen_uit_de_database(monkeypatch):
    groepen = []
    fake_voorbereiding(monkeypatch, groepen)
    r = voorbereid(hulp="assistent", hulp_id="42")
    assert groepen == ["AZDelta"]
    i = r["ingreep"]
    assert (i["arts"], i["arts_riziv_nummer"], i["arts_email"]) == ("dr. Test", "1-23456-78-901", "dr.test@azdelta.be")
    assert (i["assistent_interne_nummer"], i["assistent"]) == ("42", "dr. Assistent")
    assert (i["ziekenhuis"], i["campus_naam"], i["lateraliteit"], i["cd_ltrlty"]) == ("AZ Delta", "AZ Delta Brugsesteenweg", "Links", "7771000")
    assert (i["procedure_key"], i["patient_id"], i["user_retool"]) == ("K1", "P1", "gebruiker@azdelta.be")
    assert r["procedures"] == [{
        "procedure_key": "K1", "procedure_name": "TKP", "nomenclatuur": "100002", "stralen": None, "n_waarde": "N 150", "lateraliteit": "7771000",
    }]
    assert r["tarief"] == [{
        "nomenclatuur": "100002", "n_waarde": "N 150", "lateraliteit": "Links", "straal": None,
        "ambulant_gehospitaliseerd": "Gehospitaliseerd", "label_short_nl": "TKP hosp",
    }]


def test_voorbereiden_collega_arts(monkeypatch):
    fake_voorbereiding(monkeypatch)
    i = voorbereid(hulp="collega", hulp_id="andere@azdelta.be")["ingreep"]
    assert (i["assistent_interne_nummer"], i["assistent"]) == ("22", "dr. Andere")


@pytest.mark.parametrize("wijziging", [
    {"arts_email": "vreemd@elders.be"},  # arts niet in de groep
    {"campus_code": "9999"},
    {"regio": "Oor"},
    {"lateraliteit": "1"},
    {"hulp": "assistent", "hulp_id": "99"},
    {"hulp": "collega", "hulp_id": "dr.test@azdelta.be"},  # zichzelf
    {"hulp": "collega", "hulp_id": None},
    {"procedures": [{"procedure_key": "ONBEKEND", "selecties": [("Links", None)]}]},
    {"procedures": [{"procedure_key": "K1", "selecties": [("Links", 2)]}]},  # straal bij procedure zonder stralen
    {"procedures": [{"procedure_key": "K1", "selecties": [("Links", None)]}] * 2},  # dubbele procedure
])
def test_voorbereiden_weigert_ongeldige_invoer(monkeypatch, wijziging):
    fake_voorbereiding(monkeypatch)
    with pytest.raises(opslag.OpslagFout):
        voorbereid(**wijziging)


def test_voorbereiden_bewaart_code_van_ander_verblijf_of_onbekende_code(monkeypatch):
    """Fouten in de catalogus mogen de tarificatie niet blokkeren: de gekozen code wordt bewaard."""
    fake_voorbereiding(monkeypatch, [])
    for code in ("100001", "999999"):  # ambulante code bij gehospitaliseerd; code zonder nomenclatuurrij
        tarief = voorbereid(rijen=[{"code": code, "zijde": None, "straal": None}])["tarief"]
        assert [t["nomenclatuur"] for t in tarief] == [code]


def test_voorbereiden_dubbele_rijen_worden_een_rij(monkeypatch):
    fake_voorbereiding(monkeypatch)
    rij = {"code": "100002", "zijde": "Links", "straal": None}
    assert len(voorbereid(rijen=[rij, rij])["tarief"]) == 1


# --- bewaar (transactie) ---

class FakeCursor:
    def __init__(self, log, bestaat=True, stuk_bij=None, bestaande_details=()):
        self.log, self.bestaat, self.stuk_bij, self.laatste, self.bestaande_details = log, bestaat, stuk_bij, "", list(bestaande_details)

    async def execute(self, sql, params=None):
        if self.stuk_bij and self.stuk_bij in sql:
            raise RuntimeError("db")
        self.laatste = sql
        self.log.append(("execute", sql, params))

    async def executemany(self, sql, params):
        if self.stuk_bij and self.stuk_bij in sql:
            raise RuntimeError("db")
        self.log.append(("executemany", sql, list(params)))

    async def fetchall(self):
        return self.bestaande_details

    async def fetchone(self):
        if not self.bestaat:
            return None
        return (None, None, None, None, "true", "false", None, None, False, True, "memo") if "FOR UPDATE" in self.laatste else (5,)


class FakeConn:
    def __init__(self, log, **kw):
        self.log, self.kw = log, kw

    @asynccontextmanager
    async def transaction(self):
        self.log.append(("begin",))
        try:
            yield
        except BaseException:
            self.log.append(("rollback",))
            raise
        self.log.append(("commit",))

    def cursor(self, **kw):
        return FakeCursor(self.log, **self.kw)


class FakePool:
    def __init__(self, log, **kw):
        self.log, self.kw = log, kw

    @asynccontextmanager
    async def connection(self, timeout=None):
        yield FakeConn(self.log, **self.kw)


RIJEN = {"ingreep": {"patient_id": "P1"}, "procedures": [{"procedure_key": "K1"}], "tarief": [{"nomenclatuur": "100002"}]}


def test_nieuwe_ingreep_zet_imported_true_in_een_transactie(monkeypatch):
    log = []
    monkeypatch.setattr(db, "pool", FakePool(log))
    assert asyncio.run(opslag.bewaar(None, RIJEN)) == 5
    assert [e[0] for e in log] == ["begin", "execute", "executemany", "executemany", "commit"]
    insert = log[1][1]
    assert "INSERT INTO procedures_production.ingrepen" in insert and "imported" in insert and "true, %(cd_comorb)s" in insert and "%(markering_tekst)s" in insert and "patient_gegevens" in insert
    assert [r["ingreep_id"] for r in log[2][2] + log[3][2]] == [5, 5]


def test_bestaande_ingreep_vervangt_kindrijen_en_raakt_imported_niet_aan(monkeypatch):
    log = []
    monkeypatch.setattr(db, "pool", FakePool(log))
    asyncio.run(opslag.bewaar(5, RIJEN))
    sqls = [e[1].split()[0] + " " + e[1].split()[1] for e in log if e[0] != "begin" and e[0] != "commit"]
    assert sqls == ["SELECT cd_comorb,", "UPDATE procedures_production.ingrepen", "SELECT procedure_key,", "DELETE FROM", "DELETE FROM", "INSERT INTO", "INSERT INTO"]
    assert "imported" not in log[2][1]


def test_update_laat_comorbiditeit_en_momentopname_staan_als_er_geen_nieuwe_is():
    from psycopg.types.json import Jsonb

    bestaand = ("a|b", "x|y", "Roker", {"bmi": 26.0})
    assert opslag.samenvoegen(bestaand, {})["cd_comorb"] == "a|b"
    zonder = opslag.samenvoegen(bestaand, {"cd_comorb": None, "comorbiditeiten": None, "tx_comorb_oth": None, "patient_gegevens": None})
    assert (zonder["cd_comorb"], zonder["comorbiditeiten"], zonder["tx_comorb_oth"]) == ("a|b", "x|y", "Roker")
    assert zonder["patient_gegevens"].obj == {"bmi": 26.0}
    nieuw = opslag.samenvoegen(bestaand, {"cd_comorb": "c", "comorbiditeiten": "z", "tx_comorb_oth": None, "patient_gegevens": Jsonb({"bmi": 30})})
    assert (nieuw["cd_comorb"], nieuw["comorbiditeiten"], nieuw["tx_comorb_oth"]) == ("c", "z", None) and nieuw["patient_gegevens"].obj == {"bmi": 30}
    leeg = opslag.samenvoegen((None, None, None, None), {})
    assert leeg == {"cd_comorb": None, "comorbiditeiten": None, "tx_comorb_oth": None, "patient_gegevens": None}


def test_nieuwe_ingreep_zonder_markers_start_met_alles_uit(monkeypatch):
    log = []
    monkeypatch.setattr(db, "pool", FakePool(log))
    asyncio.run(opslag.bewaar(None, RIJEN))
    p = log[1][2]
    assert (p["revisie"], p["infectie"], p["amyloidose_biopsie"], p["markering"]) == ("false", "false", False, False)


def test_update_zonder_markers_laat_ze_staan_en_met_markers_vervangt_ze(monkeypatch):
    log = []
    monkeypatch.setattr(db, "pool", FakePool(log))
    asyncio.run(opslag.bewaar(5, RIJEN))
    p = next(e[2] for e in log if e[0] == "execute" and e[1].lstrip().startswith("UPDATE"))
    assert (p["revisie"], p["infectie"], p["markering"], p["markering_tekst"]) == ("true", "false", True, "memo")

    log.clear()
    nieuw = markers.valideer({"revisie": False, "infectie": False, "amyloidose": False, "markering": False})
    asyncio.run(opslag.bewaar(5, {**RIJEN, "ingreep": {**RIJEN["ingreep"], **nieuw}}))
    p = next(e[2] for e in log if e[0] == "execute" and e[1].lstrip().startswith("UPDATE"))
    assert (p["revisie"], p["markering"], p["markering_tekst"]) == ("false", False, "")


def test_update_sql_heeft_geen_coalesce_of_case_met_parameters():
    assert "COALESCE" not in opslag.UPDATE_INGREEP_SQL and "CASE" not in opslag.UPDATE_INGREEP_SQL


def test_fout_halverwege_geeft_rollback(monkeypatch):
    log = []
    monkeypatch.setattr(db, "pool", FakePool(log, stuk_bij="tarificaties_ingrepen_autoid"))
    with pytest.raises(RuntimeError):
        asyncio.run(opslag.bewaar(None, RIJEN))
    assert log[-1] == ("rollback",) and ("commit",) not in log


def test_onbekende_ingreep_bij_update(monkeypatch):
    monkeypatch.setattr(db, "pool", FakePool([], bestaat=False))
    with pytest.raises(opslag.IngreepOnbekend):
        asyncio.run(opslag.bewaar(5, RIJEN))


# --- details ---

def test_details_vorm_en_lege_waarden():
    ok = opslag.valideer_details(KNIE, {"_3KnieTKP_CD_DIAGS": "x", "_3KnieTKP_CD_LEEG": "", "_3KnieTKP_CD_LIJST": ["a"], "_3KnieTKP_CD_NIKS": []})
    assert ok == {"_3KnieTKP_CD_DIAGS": "x", "_3KnieTKP_CD_LIJST": ["a"]}


@pytest.mark.parametrize("details", [{"CD_DIAGS": "x"}, {"_3KnieTKP_cd-diags": "x"}, {"_3KnieTKP_A": "x" * 2001}, {"_3KnieTKP_A": [1]}])
def test_details_ongeldig(details):
    with pytest.raises(opslag.OpslagFout):
        opslag.valideer_details(KNIE, details)


# --- API ---

def fake_api(monkeypatch, plan=PLAN):
    fake_voorbereiding(monkeypatch)
    opgeslagen = {}

    async def artsen(groep):
        return PLANNING_ARTSEN

    async def geplande_ingreep(groep, patient_id, van):
        opgeslagen["groep"] = groep
        return plan

    async def is_assistent(groep, email, vandaag):
        return False

    async def ingrepen_artsen(groep):
        return HISTORIEK_ARTSEN

    async def bewaar(ingreep_id, rijen):
        opgeslagen["bewaar"] = (ingreep_id, rijen)
        return ingreep_id or 99

    async def bewaar_details(ingreep_id, formulier, details):
        opgeslagen["details"] = (ingreep_id, formulier, details)

    monkeypatch.setattr(planning, "artsen", artsen)
    monkeypatch.setattr(planning, "vandaag", lambda: date(2026, 10, 24))
    monkeypatch.setattr(tarificatie, "geplande_ingreep", geplande_ingreep)
    monkeypatch.setattr(ingrepen, "artsen", ingrepen_artsen)
    monkeypatch.setattr(ingrepen, "is_assistent", is_assistent)
    monkeypatch.setattr(opslag, "bewaar", bewaar)
    monkeypatch.setattr(opslag, "bewaar_details", bewaar_details)
    return opgeslagen


def fake_bestaande(monkeypatch, arts_email="dr.test@azdelta.be", formulier=None, heeft=True):
    async def bestaande(ingreep_id):
        return {"ingreep_id": ingreep_id, "arts_email": arts_email, "patient_id": "P1"}

    async def met_details(ingreep_id):
        return {"ingreep_id": ingreep_id, "arts_email": arts_email, "detailformulier": formulier, "details": None}

    async def heeft_formulier(sql, params):
        return [{"procedure_key": "X", "detail_formulier": "_3KnieTKP"}] if heeft else []

    monkeypatch.setattr(tarificatie, "bestaande_ingreep", bestaande)
    monkeypatch.setattr(detailformulier, "ingreep_met_details", met_details)
    monkeypatch.setattr(tarificatie, "_alle", heeft_formulier)


@pytest.mark.parametrize("methode, url", [
    ("post", "/api/tarificatie/opslaan"), ("put", "/api/tarificatie/ingreep/7"), ("post", "/api/detailformulier/_3KnieTKP/7"),
])
def test_opslaan_zonder_sessie_401(methode, url):
    assert getattr(TestClient(app), methode)(url, json={}).status_code == 401


def test_nieuwe_tarificatie_opslaan(monkeypatch):
    gezien = fake_api(monkeypatch)
    r = login(monkeypatch).post("/api/tarificatie/opslaan", json=NIEUW)
    assert r.status_code == 200 and r.json() == {"ingreep_id": 99}
    assert gezien["groep"] == "AZDelta"
    ingreep_id, rijen = gezien["bewaar"]
    assert ingreep_id is None and rijen["ingreep"]["patient_id"] == "P1"  # patiënt uit de planning, niet van de client


def test_nieuwe_tarificatie_planning_gewijzigd_409(monkeypatch):
    fake_api(monkeypatch)
    assert login(monkeypatch).post("/api/tarificatie/opslaan", json={**NIEUW, "planning_hash": "000000000000"}).status_code == 409


def test_nieuwe_tarificatie_onbekende_patient_404(monkeypatch):
    fake_api(monkeypatch, plan=None)
    assert login(monkeypatch).post("/api/tarificatie/opslaan", json=NIEUW).status_code == 404


def test_nieuwe_tarificatie_arts_buiten_groep_404(monkeypatch):
    fake_api(monkeypatch, plan={**PLAN, "arts_email": "vreemd@elders.be"})
    assert login(monkeypatch).post("/api/tarificatie/opslaan", json=NIEUW).status_code == 404


def test_ongeldige_invoer_422(monkeypatch):
    gezien = fake_api(monkeypatch)
    client = login(monkeypatch)
    assert client.post("/api/tarificatie/opslaan", json={**NIEUW, "opname_id": "12"}).status_code == 422
    assert "bewaar" not in gezien


def test_db_fout_bij_opslaan_503(monkeypatch):
    fake_api(monkeypatch)

    async def stuk(ingreep_id, rijen):
        raise RuntimeError("db")

    monkeypatch.setattr(opslag, "bewaar", stuk)
    assert login(monkeypatch).post("/api/tarificatie/opslaan", json=NIEUW).status_code == 503


def test_bestaande_tarificatie_bijwerken(monkeypatch):
    gezien = fake_api(monkeypatch)
    fake_bestaande(monkeypatch)
    r = login(monkeypatch).put("/api/tarificatie/ingreep/7", json=VERZOEK)
    assert r.status_code == 200 and r.json() == {"ingreep_id": 7}
    assert gezien["bewaar"][0] == 7 and gezien["bewaar"][1]["ingreep"]["patient_id"] is None  # patiënt blijft ongemoeid


def test_bestaande_tarificatie_van_andere_groep_404(monkeypatch):
    gezien = fake_api(monkeypatch)
    fake_bestaande(monkeypatch, arts_email="vreemd@ander.be")
    assert login(monkeypatch).put("/api/tarificatie/ingreep/7", json=VERZOEK).status_code == 404
    assert "bewaar" not in gezien


def test_details_opslaan(monkeypatch):
    gezien = fake_api(monkeypatch)
    fake_bestaande(monkeypatch)  # nog geen detailformulier gekozen, wel een procedure die het heeft
    r = login(monkeypatch).post("/api/detailformulier/_3KnieTKP/7", json={"details": {"_3KnieTKP_CD_DIAGS": "x", "_3KnieTKP_LEEG": ""}})
    assert r.status_code == 200
    assert gezien["details"] == (7, "_3KnieTKP", {"_3KnieTKP_CD_DIAGS": "x"})


def test_details_opslaan_ongeldige_sleutel_422(monkeypatch):
    gezien = fake_api(monkeypatch)
    fake_bestaande(monkeypatch)
    assert login(monkeypatch).post("/api/detailformulier/_3KnieTKP/7", json={"details": {"CD_DIAGS": "x"}}).status_code == 422
    assert "details" not in gezien


@pytest.mark.parametrize("kwargs", [{"arts_email": "vreemd@ander.be"}, {"formulier": "_1HeupTHP"}, {"heeft": False}])
def test_details_opslaan_404(monkeypatch, kwargs):
    gezien = fake_api(monkeypatch)
    fake_bestaande(monkeypatch, **kwargs)
    assert login(monkeypatch).post("/api/detailformulier/_3KnieTKP/7", json={"details": {}}).status_code == 404
    assert "details" not in gezien


# --- verwijderen ---

@pytest.mark.parametrize("ingreep_id", [7])
def test_verwijderen_zonder_sessie_401(ingreep_id):
    assert TestClient(app).delete(f"/api/ingrepen/{ingreep_id}").status_code == 401


def fake_verwijder(monkeypatch, **kwargs):
    gezien = fake_api(monkeypatch)
    fake_bestaande(monkeypatch, **kwargs)

    async def verwijder(ingreep_id):
        gezien["verwijderd"] = ingreep_id

    monkeypatch.setattr(opslag, "verwijder", verwijder)
    return gezien


def test_eigen_ingreep_verwijderen(monkeypatch):
    gezien = fake_verwijder(monkeypatch)
    r = login(monkeypatch).delete("/api/ingrepen/7")
    assert r.status_code == 200 and gezien["verwijderd"] == 7


def test_ingreep_van_andere_groep_niet_verwijderen(monkeypatch):
    gezien = fake_verwijder(monkeypatch, arts_email="vreemd@ander.be")
    assert login(monkeypatch).delete("/api/ingrepen/7").status_code == 404
    assert "verwijderd" not in gezien


def test_onbekende_ingreep_verwijderen_404(monkeypatch):
    fake_verwijder(monkeypatch)

    async def weg(ingreep_id):
        return None

    monkeypatch.setattr(tarificatie, "bestaande_ingreep", weg)
    assert login(monkeypatch).delete("/api/ingrepen/7").status_code == 404


def test_db_fout_bij_verwijderen_503(monkeypatch):
    fake_verwijder(monkeypatch)

    async def stuk(ingreep_id):
        raise RuntimeError("db")

    monkeypatch.setattr(opslag, "verwijder", stuk)
    assert login(monkeypatch).delete("/api/ingrepen/7").status_code == 503


def test_verwijder_sql_enkel_op_ingrepen(monkeypatch):
    log = []
    monkeypatch.setattr(db, "pool", FakePool(log))
    asyncio.run(opslag.verwijder(5))
    assert len(log) == 1 and "DELETE FROM procedures_production.ingrepen" in log[0][1] and log[0][2] == {"ingreep_id": 5}
    monkeypatch.setattr(db, "pool", FakePool([], bestaat=False))
    with pytest.raises(opslag.IngreepOnbekend):
        asyncio.run(opslag.verwijder(5))


def test_details_sleutels_per_formulier():
    heup = detailformulier.Formulier("_3Test", "_3Test_", "CD_X", (("heup", None),), postop=True)
    assert opslag.valideer_details(heup, {"_3Test_CD_X": "1", "CA_POSTOP_WB": ["a"], "DT_DISCHARGE": "2026-01-01"}) == {
        "_3Test_CD_X": "1", "CA_POSTOP_WB": ["a"], "DT_DISCHARGE": "2026-01-01"}
    with pytest.raises(opslag.OpslagFout):
        opslag.valideer_details(KNIE, {"CA_POSTOP_WB": ["a"]})  # knie-TKP heeft geen postoperatief blok
    with pytest.raises(opslag.OpslagFout):
        opslag.valideer_details(heup, {"_3KnieTKP_CD_X": "1"})  # sleutel van een ander formulier


def test_fout_tekst_toont_enkel_veilige_details():
    from types import SimpleNamespace

    from app.db import fout_tekst

    class Fout(Exception):
        def __init__(self, sqlstate, melding):
            self.sqlstate, self.diag = sqlstate, SimpleNamespace(message_primary=melding)

    assert fout_tekst(RuntimeError("geheim")) == "RuntimeError"
    assert fout_tekst(Fout("42P18", "could not determine data type of parameter $5")) == "Fout sqlstate=42P18 melding=could not determine data type of parameter $5"
    assert fout_tekst(Fout("22P02", 'invalid input syntax for type integer: "123456"')) == "Fout sqlstate=22P02"  # kan een waarde bevatten


# --- Details en notitie per procedurerij (zie procedure_details.py) ---

def _inserts(log):
    return [e[2][0] for e in log if e[0] == "executemany" and "procedures_ingrepen_autoid" in e[1]]


def test_nieuwe_rijen_zonder_details_hebben_lege_kolommen(monkeypatch):
    log = []
    monkeypatch.setattr(db, "pool", FakePool(log))
    asyncio.run(opslag.bewaar(None, RIJEN))
    r = _inserts(log)[0]
    assert (r["detailformulier"], r["details"], r["notitie"]) == (None, None, None)


def test_details_per_rij_en_spiegel_worden_bewaard(monkeypatch):
    from psycopg.types.json import Jsonb

    log = []
    monkeypatch.setattr(db, "pool", FakePool(log))
    rijen = {
        **RIJEN, "procedure_details": {},
        "procedures": [{"procedure_key": "K1", "lateraliteit": "7771000", "detailformulier": "_3HeupTHP", "details": {"_3HeupTHP_X": "1"}, "notitie": "snel"}],
        "spiegel": {"formulier": "_3HeupTHP", "details": {"_3HeupTHP_X": "1"}},
    }
    asyncio.run(opslag.bewaar(None, rijen))
    r = _inserts(log)[0]
    assert r["detailformulier"] == "_3HeupTHP" and isinstance(r["details"], Jsonb) and r["details"].obj == {"_3HeupTHP_X": "1"} and r["notitie"] == "snel"
    spiegel = next(e for e in log if e[0] == "execute" and e[1].lstrip().startswith("UPDATE procedures_production.ingrepen SET details"))
    assert spiegel[2]["formulier"] == "_3HeupTHP" and spiegel[2]["details"].obj == {"_3HeupTHP_X": "1"}


def test_zonder_details_in_het_verzoek_blijven_bestaande_details_staan(monkeypatch):
    log = []
    bestaand = [("K1", "7771000", "_3HeupTHP", {"_3HeupTHP_X": "1"}, "oude notitie")]
    monkeypatch.setattr(db, "pool", FakePool(log, bestaande_details=bestaand))
    rijen = {**RIJEN, "procedures": [{"procedure_key": "K1", "lateraliteit": "7771000"}, {"procedure_key": "K2", "lateraliteit": "7771000"}]}
    asyncio.run(opslag.bewaar(5, rijen))
    k1, k2 = [e[2] for e in log if e[0] == "executemany" and "procedures_ingrepen_autoid" in e[1]][0]
    assert k1["detailformulier"] == "_3HeupTHP" and k1["details"].obj == {"_3HeupTHP_X": "1"} and k1["notitie"] == "oude notitie"
    assert (k2["detailformulier"], k2["details"], k2["notitie"]) == (None, None, None)  # een andere procedure erft niets


def test_met_details_in_het_verzoek_worden_bestaande_niet_overgenomen(monkeypatch):
    log = []
    monkeypatch.setattr(db, "pool", FakePool(log, bestaande_details=[("K1", "7771000", "_3HeupTHP", {"x": "1"}, "n")]))
    asyncio.run(opslag.bewaar(5, {**RIJEN, "procedure_details": {}, "procedures": [{"procedure_key": "K1", "lateraliteit": "7771000"}]}))
    assert not any(e[0] == "execute" and "details IS NOT NULL" in e[1] for e in log)
    assert _inserts(log)[0]["details"] is None


def test_alle_details_weggehaald_wist_ook_de_kopie_bij_een_bestaande_ingreep(monkeypatch):
    log = []
    monkeypatch.setattr(db, "pool", FakePool(log))
    asyncio.run(opslag.bewaar(5, {**RIJEN, "procedure_details": {}, "spiegel": {"leeg": True, "beheerd": ["_3HeupTHP"]}}))
    wis = next(e for e in log if e[0] == "execute" and "details = NULL" in e[1])
    assert "detailformulier = ANY" in wis[1] and wis[2]["beheerd"] == ["_3HeupTHP"]  # alleen formulieren die v3 beheert
    log.clear()
    asyncio.run(opslag.bewaar(None, {**RIJEN, "procedure_details": {}, "spiegel": {"leeg": True, "beheerd": ["_3HeupTHP"]}}))  # nieuw: er valt niets te wissen
    assert not any(e[0] == "execute" and "details = NULL" in e[1] for e in log)


def test_voorbereiden_straal_verplicht_bij_nieuwe_ingreep_met_straalkeuze(monkeypatch):
    import pytest

    fake_voorbereiding(monkeypatch, [])
    monkeypatch.setitem(PROCEDURE, "verschillende_stralen", True)
    monkeypatch.setitem(PROCEDURE, "straalkeuze", True)
    with pytest.raises(opslag.OpslagFout, match="stralen"):
        voorbereid()  # nieuwe ingreep zonder straal
    ok = voorbereid(procedures=[{"procedure_key": "K1", "selecties": [("Links", 2), ("Links", 3)]}])
    assert [r["stralen"] for r in ok["procedures"]] == ["2", "3"] or len(ok["procedures"]) == 2
    # een bestaande ingreep (zonder patient_id) mag zonder straal blijven
    asyncio.run(opslag.voorbereiden("AZDelta", invoer(), "gebruiker@azdelta.be", None))
