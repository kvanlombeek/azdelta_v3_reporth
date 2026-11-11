import asyncio

from app import detailformulier, prefills
from tests.test_detailformulier import INGREEP, URL, fake
from tests.test_planning import login

P = "_3KnieTKP_"


def rij(arts, **details):
    return {"arts_email": arts, "details": {P + k: v for k, v in details.items()}}


def test_arts_wint_van_groep_als_voldoende_data():
    rijen = [rij("a@x.be", CD_IMPLANT="UNI")] * 3 + [rij("b@x.be", CD_IMPLANT="TOTAAL")] * 5
    assert prefills.bereken(rijen, "A@x.be", P)[P + "CD_IMPLANT"] == {"waarde": "UNI", "bron": "arts"}


def test_te_weinig_eigen_ingrepen_valt_terug_op_groep():
    rijen = [rij("a@x.be", CD_IMPLANT="UNI")] * 2 + [rij("b@x.be", CD_IMPLANT="TOTAAL")] * 5
    assert prefills.bereken(rijen, "a@x.be", P)[P + "CD_IMPLANT"] == {"waarde": "TOTAAL", "bron": "groep"}


def test_drempels_aantal_en_meer_dan_de_helft():
    assert prefills.bereken([rij("b@x.be", F="x")] * 2, "a@x.be", P) == {}  # minder dan 3
    gelijk = [rij("b@x.be", F="x")] * 3 + [rij("b@x.be", F="y")] * 3
    assert prefills.bereken(gelijk, "a@x.be", P) == {}  # precies de helft is niet genoeg


def test_lege_waarden_tellen_niet_mee_voor_het_aandeel():
    rijen = [rij("b@x.be", F="x")] * 3 + [rij("b@x.be", F=""), rij("b@x.be", F=[]), rij("b@x.be", F=[""])]
    assert prefills.bereken(rijen, "a@x.be", P)[P + "F"]["waarde"] == "x"


def test_lijsten_zijn_onafhankelijk_van_de_volgorde():
    rijen = [rij("b@x.be", F=["a", "b"]), rij("b@x.be", F=["b", "a"]), rij("b@x.be", F=["a", "b"])]
    assert prefills.bereken(rijen, "a@x.be", P)[P + "F"] == {"waarde": ["a", "b"], "bron": "groep"}


def test_enkel_sleutels_van_het_formulier():
    rijen = [{"arts_email": "b@x.be", "details": {"detailsPerProcedure": "x", "DT_DISCHARGE": "d"}}] * 5
    assert prefills.bereken(rijen, "a@x.be", P) == {}


def test_sql_beperkt_tot_groep_en_procedure(monkeypatch):
    gezien = {}

    async def alle(sql, params):
        gezien.update(params)
        return []

    monkeypatch.setattr(prefills, "_alle", alle)
    assert asyncio.run(prefills.voor_formulier("K1", "a@x.be", ["A@x.be", "b@x.be"], P, P + "CD_IMPLANT")) == {}
    assert gezien["emails"] == ["a@x.be", "b@x.be"] and gezien["procedure_key"] == "K1"
    assert asyncio.run(prefills.voor_formulier(None, "a@x.be", ["a@x.be"], P, P + "CD_IMPLANT")) == {}


def test_endpoint_geeft_prefills_enkel_bij_leeg_formulier(monkeypatch):
    vragen = []

    async def voor(procedure_key, arts, emails, voorvoegsel, kenmerk):
        vragen.append((procedure_key, arts, emails))
        return {P + "CD_DIAGS": {"waarde": "x", "bron": "groep"}}

    fake(monkeypatch, details={})
    monkeypatch.setattr(prefills, "voor_formulier", voor)
    r = login(monkeypatch).get(URL).json()
    assert r["prefills"] == {P + "CD_DIAGS": {"waarde": "x", "bron": "groep"}}
    assert vragen[0][1] == INGREEP["arts_email"] and "dr.test@azdelta.be" in vragen[0][2]

    fake(monkeypatch, details={P + "CD_DIAGS": "al bewaard"})
    assert login(monkeypatch).get(URL).json()["prefills"] == {}
    assert len(vragen) == 1


def test_fout_in_prefills_breekt_het_formulier_niet(monkeypatch):
    async def stuk(*a):
        raise RuntimeError("db")

    fake(monkeypatch, details={})
    monkeypatch.setattr(prefills, "voor_formulier", stuk)
    r = login(monkeypatch).get(URL)
    assert r.status_code == 200 and r.json()["prefills"] == {}


def test_ingreep_details_neemt_kale_perop_sleutels_en_postop_mee(monkeypatch):
    """_3IngreepDetails: peroperatief en postoperatief staan kaal in de oude (Retool-)data; het kenmerk is een kale sleutel."""
    f = detailformulier.FORMULIEREN["_3IngreepDetails"]
    assert detailformulier.sleutel_toegelaten(f, "CA_ANESTESIE") and detailformulier.sleutel_toegelaten(f, "CA_DIAGNOSE")
    assert detailformulier.sleutel_toegelaten(f, "CA_POSTOP_BANDAGE") and detailformulier.sleutel_toegelaten(f, "_3Algemeen_CA_PROCEDURE_DETAILS")
    assert not detailformulier.sleutel_toegelaten(f, "_3DuimCMC_CD_IMPLANT")

    opgeroepen = {}

    async def voor(procedure_key, arts, emails, voorvoegsel, kenmerk):
        opgeroepen["kenmerk"] = kenmerk
        return {}

    monkeypatch.setattr(prefills, "voor_formulier", voor)
    asyncio.run(detailformulier.prefills_formulier("_3IngreepDetails", {"details": None, "procedure_key": "239478005", "arts_email": "a@x"}, ["a@x"]))
    assert opgeroepen["kenmerk"] == "CA_DECUBITUS"

    rijen = [{"arts_email": "a@x", "details": {"CA_ANESTESIE": ["27372005"], "CA_DECUBITUS": "40199007", "_3DuimCMC_CD_IMPLANT": "x"}}] * 3
    uit = prefills.bereken(rijen, "a@x", (f.voorvoegsel, "CA_", "DT_"))
    assert uit["CA_ANESTESIE"] == {"waarde": ["27372005"], "bron": "arts"} and "_3DuimCMC_CD_IMPLANT" not in uit
