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
    assert len(oproepen) == 4  # één keer ophalen (inclusief de maten per prothese)


def test_maten_json_groepeert_per_veld_en_prothese():
    rijen = [
        {"options_key": "CD_FEMO_SIZE", "parent_value": "persona_zimmer", "label": "1", "value": "1"},
        {"options_key": "CD_FEMO_SIZE", "parent_value": "persona_zimmer", "label": "Andere", "value": "74964007"},
        {"options_key": "CD_FEMO_SIZE", "parent_value": "attune_depuy", "label": "1N", "value": "1N"},
        {"options_key": "CD_TIB_SIZE", "parent_value": "attune_depuy", "label": "2", "value": "2"},
    ]
    assert detailformulier.maten_json(rijen) == {
        "CD_FEMO_SIZE": {"persona_zimmer": [{"label": "1", "waarde": "1"}, {"label": "Andere", "waarde": "74964007"}], "attune_depuy": [{"label": "1N", "waarde": "1N"}]},
        "CD_TIB_SIZE": {"attune_depuy": [{"label": "2", "waarde": "2"}]},
    }


def test_maten_per_prothese_enkel_bij_knie_tkp(monkeypatch):
    import asyncio

    async def alle(sql, params):
        if "generic_options" in sql:
            assert params["procedures"] == ["609588000", "90827004", "27748003"]
            return [{"options_key": "CD_FEMO_SIZE", "parent_value": "attune_depuy", "label": "1", "value": "1"}]
        return []

    monkeypatch.setattr(tarificatie, "_alle", alle)
    assert asyncio.run(detailformulier.opties("_3KnieTKP"))["maten"]["CD_FEMO_SIZE"]["attune_depuy"] == [{"label": "1", "waarde": "1"}]
    assert "maten" not in asyncio.run(detailformulier.opties("_3HeupTHP"))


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


def _rij(veld, waarde, domeinen, key=None):
    return {"fieldname": veld, "fieldlabel": "Incisie", "optionlabel": waarde, "optionvalue": waarde, "domeinen": domeinen, "procedure_key": key, "zindex": None}


def test_algemene_opties_volgen_domein_en_procedure_key():
    rijen = [
        _rij("CA_INCISIE", "INC_DORSAL_CMC", "Hand/Pols", "239478005"),
        _rij("CA_INCISIE", "INC_ANDERE_HAND", "Hand/Pols", "111, 222"),
        _rij("CA_INCISIE", "INC_ALGEMEEN", "Hand/Pols"),
        _rij("CA_INCISIE", "INC_KNIE", "Knie"),
    ]
    waarden = lambda uit: [o["waarde"] for o in uit["CA_INCISIE"]]
    assert waarden(detailformulier.algemene_opties(rijen, {"Hand/Pols"}, {"239478005"})) == ["INC_ALGEMEEN", "INC_DORSAL_CMC"]
    assert waarden(detailformulier.algemene_opties(rijen, {"Hand/Pols"}, {"222"})) == ["INC_ALGEMEEN", "INC_ANDERE_HAND"]
    assert waarden(detailformulier.algemene_opties(rijen, {"Hand/Pols", "Knie"}, {"999"})) == ["INC_ALGEMEEN", "INC_KNIE"]
    # zonder procedure_keys (andere formulieren) geen sleutelfilter; een vaste domeinnaam blijft werken
    assert len(waarden(detailformulier.algemene_opties(rijen, "Hand/Pols"))) == 3
    assert detailformulier.algemene_labels(rijen, {"Hand/Pols"}, {"239478005"}) == {"CA_INCISIE": "Incisie"}


def test_ingreep_details_krijgt_opties_van_het_domein_van_de_procedure(monkeypatch):
    rijen = [_rij("CA_INCISIE", "INC_DORSAL_CMC", "Hand/Pols", "239478005"), _rij("CA_INCISIE", "INC_KNIE", "Algemeen")]

    async def alle(sql, params):
        return [{"domein": "Hand/Pols"}] if "FROM curated_form_fields.procedures" in sql else rijen

    monkeypatch.setattr(tarificatie, "_alle", alle)
    f = detailformulier.FORMULIEREN["_3IngreepDetails"]
    import asyncio
    uit = asyncio.run(detailformulier.algemene_opties_voor_procedures(f, ["239478005"]))
    assert [o["waarde"] for o in uit["algemeen"]["CA_INCISIE"]] == ["INC_DORSAL_CMC"]


def test_algemene_opties_op_zindex_dan_label():
    rijen = [_rij("CA_X", "b", "Knie"), {**_rij("CA_X", "a", "Knie"), "zindex": 2}, {**_rij("CA_X", "c", "Knie"), "zindex": 1}, _rij("CA_X", "A", "Knie")]
    assert [o["waarde"] for o in detailformulier.algemene_opties(rijen, "Knie")["CA_X"]] == ["c", "a", "A", "b"]


def test_duim_cmc_laat_de_sleutels_van_een_retool_ingreep_toe():
    """Een echte duim-CMC-ingreep uit Retool: `_3DuimCMC_…` voor de prothese, kale sleutels voor peroperatief en postoperatief."""
    f = detailformulier.FORMULIEREN["_3DuimCMC"]
    assert f.postop and f.kenmerk == "CD_IMPLANT" and f.voorvoegsel == "_3DuimCMC_"
    sleutels = [
        "CA_GARROT", "CA_INCISIE", "CA_DIAGNOSE", "CA_ANESTESIE", "CA_DECUBITUS", "DT_DISCHARGE", "CA_POSTOP_BANDAGE", "CA_POSTOP_CHECK_PO",
        "_3DuimCMC_CD_IMPLANT", "_3DuimCMC_RG_REVISIE", "_3DuimCMC_CD_CMCC_CEM", "_3DuimCMC_CD_CMCT_CEM", "_3DuimCMC_CD_CMC_KOPJE",
        "_3DuimCMC_CD_FRICT_TORQ", "_3DuimCMC_CD_CMC_TOUCHDMCUP", "_3DuimCMC_CD_CMC_TOUCHDMHALS", "_3DuimCMC_CD_CMC_TOUCHDMSTEEL",
        "_3DuimCMC_CA_PROCEDURE_DETAILS",
    ]
    assert all(detailformulier.sleutel_toegelaten(f, s) for s in sleutels)
    assert not detailformulier.sleutel_toegelaten(f, "_3KnieTKP_CD_TKP_TYPE")


def test_formulier_override_gaat_voor_op_de_database(monkeypatch):
    import asyncio

    from app.formulier_override import formulier_voor

    assert formulier_voor("239478005", "_3IngreepDetails") == "_3DuimCMC"
    assert formulier_voor("12345", "_3KnieTKP") == "_3KnieTKP" and formulier_voor("12345", None) is None

    async def alle(sql, params):
        return [{"procedure_key": "239478005", "detail_formulier": "_3IngreepDetails"}]

    monkeypatch.setattr(tarificatie, "_alle", alle)
    ingreep = {"ingreep_id": 17508, "detailformulier": None}
    assert asyncio.run(detailformulier.hoort_bij_formulier(ingreep, "_3DuimCMC"))
    assert not asyncio.run(detailformulier.hoort_bij_formulier(ingreep, "_3IngreepDetails"))
    assert not asyncio.run(detailformulier.hoort_bij_formulier({**ingreep, "detailformulier": "Algemeen"}, "_3DuimCMC"))


NOMENCLATUUR = {
    "111111": {"label": "A", "n_waarde": "N 100", "verblijf": "ambulant", "partner": "111222"},
    "111222": {"label": "A", "n_waarde": "N 100", "verblijf": "gehospitaliseerd", "partner": "111111"},
    "222333": {"label": "B", "n_waarde": "N 300", "verblijf": "gehospitaliseerd", "partner": "222111"},
    "222111": {"label": "B", "n_waarde": "N 300", "verblijf": "ambulant", "partner": "222333"},
    "333444": {"label": "C", "n_waarde": "N 300", "verblijf": "ambulant", "partner": None},
}


def test_operatienummer_hoogste_n_waarde_ambulant_dan_gehospitaliseerd():
    from app import tarificatie_codes

    tarief = [{"nomenclatuur": "111222", "n_waarde": "N 100"}, {"nomenclatuur": "222333", "n_waarde": "N 300"}]
    assert tarificatie_codes.operatienummer(tarief, NOMENCLATUUR) == "222111 - 222333"


def test_operatienummer_gelijke_stand_eerste_rij_en_ontbrekende_partner():
    from app import tarificatie_codes

    tarief = [{"nomenclatuur": "333444", "n_waarde": "N 300"}, {"nomenclatuur": "222333", "n_waarde": "N 300"}]
    assert tarificatie_codes.operatienummer(tarief, NOMENCLATUUR) == "333444 - ?"
    assert tarificatie_codes.operatienummer([], NOMENCLATUUR) is None


def test_operatienummer_in_antwoord_enkel_voor_rug(monkeypatch):
    from app import tarificatie_codes

    fake(monkeypatch, formulier="_3Rug", details={})

    async def rijen(ingreep_id):
        return [{"procedure_key": "K1", "procedure_name": "Rug"}], [{"nomenclatuur": "222333", "n_waarde": "N 300"}]

    async def info(codes):
        return NOMENCLATUUR

    monkeypatch.setattr(tarificatie, "opgeslagen_rijen", rijen)
    monkeypatch.setattr(tarificatie_codes, "nomenclatuur_van", info)
    assert login(monkeypatch).get("/api/detailformulier/_3Rug/7").json()["operatienummer"] == "222111 - 222333"
    fake(monkeypatch)
    monkeypatch.setattr(tarificatie, "opgeslagen_rijen", rijen)
    assert login(monkeypatch).get(URL).json()["operatienummer"] is None


# --- Detailformulier voor een procedure die nog niet bewaard is (popup "Details" in de tarificatie) ---

URL_VOOR = "/api/detailformulier-voor/_3KnieTKP?procedure_key=K1"


def fake_voor(monkeypatch):
    fake(monkeypatch)
    aanroepen = []

    async def prefills(naam, ingreep, groep_emails):
        aanroepen.append((naam, ingreep, groep_emails))
        return {"_3KnieTKP_CD_X": {"waarde": "1", "bron": "arts"}}

    monkeypatch.setattr(detailformulier, "prefills_formulier", prefills)
    return aanroepen


def test_voor_zonder_sessie_401():
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).get(URL_VOOR).status_code == 401


def test_voor_geeft_leeg_formulier_met_voorstellen_van_de_arts(monkeypatch):
    aanroepen = fake_voor(monkeypatch)
    r = login(monkeypatch).get(URL_VOOR)
    assert r.status_code == 200
    j = r.json()
    assert j["details"] == {} and j["ingreep"] is None
    assert j["procedures"] == [{"procedure_key": "K1", "naam": None}]
    assert j["prefills"] == {"_3KnieTKP_CD_X": {"waarde": "1", "bron": "arts"}}
    naam, ingreep, groep = aanroepen[0]
    assert naam == "_3KnieTKP" and ingreep["procedure_key"] == "K1" and ingreep["details"] is None
    assert {e.lower() for e in groep} == {a["email"].lower() for a in ARTSEN}  # enkel de artsen van de eigen groep


def test_voor_onbekend_formulier_404(monkeypatch):
    fake_voor(monkeypatch)
    assert login(monkeypatch).get("/api/detailformulier-voor/_3Bestaatniet?procedure_key=K1").status_code == 404


def test_voor_buiten_de_groep_403(monkeypatch):
    fake_voor(monkeypatch)
    monkeypatch.setattr(ingrepen, "artsen", lambda groep: _artsen([]))
    assert login(monkeypatch).get(URL_VOOR).status_code == 403


async def _artsen(lijst):
    return lijst


def test_voor_db_fout_503(monkeypatch):
    fake_voor(monkeypatch)

    async def stuk(formulier):
        raise RuntimeError("db")

    monkeypatch.setattr(detailformulier, "opties", stuk)
    assert login(monkeypatch).get(URL_VOOR).status_code == 503
