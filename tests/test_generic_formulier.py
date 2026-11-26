import asyncio
from datetime import date

from app import detailformulier, generic_formulier, ingrepen, planning, tarificatie
from tests.test_ingrepen import ARTSEN
from tests.test_planning import login

URL = "/api/generic-formulier/7"
INGREEP = {"ingreep_id": 7, "date_procedure": date(2026, 10, 1), "patient_id": "P1", "arts_email": "dr.test@azdelta.be"}


def veld(**kw):
    basis = {
        "fields": "Label", "technical_names": "CD_X", "order": 1, "field_type": "single_select", "required": "N", "options_key": "OPT",
        "section": "diagnose", "default_value": None, "visible_if": None, "required_if": None, "layout_column": 1,
        "options_parent_technical_name": None, "subsection": None, "subsection_order": None,
    }
    return {**basis, **kw}


def optie(**kw):
    basis = {"options_key": "OPT", "label": "Ja", "value": "1", "order": "1", "procedure_key": None, "enabled": "true", "parent_value": None, "extra_info": None, "image_url": None}
    return {**basis, **kw}


# --- normalisatie ---


def test_required_schrijfwijzen():
    assert [generic_formulier.is_verplicht(w) for w in ("Y", "y", "true", "TRUE", " Yes ")] == [True] * 5
    assert [generic_formulier.is_verplicht(w) for w in ("N", "false", "", None, "nee")] == [False] * 5


def test_soort_normalisatie():
    assert generic_formulier.soort("text_input") == "text"
    assert generic_formulier.soort("Switch") == "switch"
    assert generic_formulier.soort("onbekend") == "text"
    assert generic_formulier.soort(None) == "text"


def test_standaardwaarde():
    s = generic_formulier.standaardwaarde
    assert s('["a","b"]', "multi_select") == ["a", "b"]
    assert s("a, b", "multi_select") == ["a", "b"]
    assert s("a", "multi_select") == ["a"]
    assert s('["261423007"]', "single_select") == "261423007"
    assert s("supine", "single_select") == "supine"
    assert s('["a","b"]', "single_select") == "a"  # meer dan één: de eerste
    assert s('["1"]', "switch") is True and s('["0"]', "switch") is False
    assert s("true", "switch") is True and s("false", "switch") is False and s('["yes"]', "switch") is True
    assert s("80", "number") == 80 and s("2,5", "number") == 2.5 and s("abc", "number") is None
    assert s("", "single_select") is None and s(None, "multi_select") is None and s("[]", "single_select") is None


# --- opties ---


def test_opties_enabled_en_procedure_scope():
    rijen = [
        optie(value="1", order="2"),
        optie(value="2", order="1", enabled="false"),
        optie(value="3", order="3", procedure_key="A, B"),
        optie(value="4", order="4", procedure_key="C"),
    ]
    assert [o["waarde"] for o in generic_formulier.bouw_opties(rijen, "A")["OPT"]] == ["1", "3"]
    assert [o["waarde"] for o in generic_formulier.bouw_opties(rijen, "C")["OPT"]] == ["1", "4"]


def test_opties_sorteren_numeriek_en_dubbels_eerste_wint():
    rijen = [optie(value="b", order="10"), optie(value="a", order="9"), optie(value="z", order=None), optie(value="a", order="1", label="dubbel")]
    uit = generic_formulier.bouw_opties(rijen, "A")["OPT"]
    assert [o["waarde"] for o in uit] == ["a", "b", "z"] and uit[0]["label"] == "dubbel"


def test_opties_ouder_afbeelding_en_placeholder():
    rijen = [
        optie(value="1", parent_value="x", image_url=" https://i.imgur.com/a.png ", extra_info="uitleg"),
        optie(value="2", image_url="https://jouw-domein/a.png"),
        optie(value="1", parent_value="y"),  # zelfde waarde onder een andere ouder blijft
    ]
    uit = generic_formulier.bouw_opties(rijen, "A")["OPT"]
    assert len(uit) == 3
    assert uit[0] == {"waarde": "1", "label": "Ja", "ouder_waarde": "x", "afbeelding": "https://i.imgur.com/a.png", "extra": "uitleg"}
    assert uit[1]["afbeelding"] is None


def test_mayo_afbeelding_komt_van_eigen_server():
    rijen = [optie(value="hd", image_url="https://i.imgur.com/FL9bbk8.png")]
    assert generic_formulier.bouw_opties(rijen, "A")["OPT"][0]["afbeelding"] == "/classificaties/mayo.png"


# --- velden ---


def test_velden_sorteren_op_sectie_en_volgorde():
    rijen = [
        veld(technical_names="P", section="postop", order=1),
        veld(technical_names="T2", section="techniek", order=20),
        veld(technical_names="T1", section="techniek", order=3),
        veld(technical_names="D", section="diagnose", order=9),
        veld(technical_names="X", section="onbekend", order=1),
    ]
    velden, _ = generic_formulier.bouw_velden(rijen, {"OPT": [{}]})
    assert [v["sleutel"] for v in velden] == ["D", "T1", "T2", "P"]


def test_velden_dubbele_sleutel_eerste_wint():
    rijen = [veld(order=2, fields="tweede"), veld(order=1, fields="eerste")]
    velden, _ = generic_formulier.bouw_velden(rijen, {"OPT": [{}]})
    assert [v["label"] for v in velden] == ["eerste"]


def test_veld_verplicht_en_voorwaarden():
    rij = veld(required="Y", visible_if="CD_A == 'x'", required_if="CD_B includes 'y'", layout_column=2, options_parent_technical_name="CD_A")
    (v,), fouten = generic_formulier.bouw_velden([rij], {"OPT": [{}]})
    assert fouten == [] and v["verplicht"] is True and v["kolom"] == 2 and v["ouder"] == "CD_A"
    assert v["zichtbaar_als"] == {"veld": "CD_A", "op": "is", "waarde": "x"}
    assert v["verplicht_als"] == {"veld": "CD_B", "op": "bevat", "waarde": "y"}


def test_verplicht_keuzeveld_zonder_opties_telt_niet_als_verplicht():
    (v,), _ = generic_formulier.bouw_velden([veld(required="Y")], {})
    assert v["zonder_opties"] is True and v["verplicht"] is False
    (t,), _ = generic_formulier.bouw_velden([veld(required="Y", field_type="textarea", options_key=None)], {})
    assert t["zonder_opties"] is False and t["verplicht"] is True and t["opties_sleutel"] is None


def test_onbekende_voorwaarde_laat_veld_zichtbaar_en_meldt_het():
    (v,), fouten = generic_formulier.bouw_velden([veld(visible_if="A ~ b", required="Y", required_if="(")], {"OPT": [{}]})
    assert fouten == ["CD_X", "CD_X"] and v["zichtbaar_als"] is None and v["verplicht_als"] is None


def test_veld_met_false_is_nooit_zichtbaar():
    (v,), _ = generic_formulier.bouw_velden([veld(visible_if="false")], {"OPT": [{}]})
    assert v["zichtbaar_als"] == {"altijd": False}


# --- ophalen en cache ---


def test_formulier_haalt_velden_en_enkel_gebruikte_opties(monkeypatch):
    oproepen = []

    async def alle(sql, params):
        oproepen.append(params)
        if "generic_proc" in sql:
            return [veld(options_key="OPT"), veld(technical_names="T", field_type="textarea", options_key=None)]
        return [optie(), optie(options_key="ANDERE")]

    monkeypatch.setattr(tarificatie, "_alle", alle)
    uit = asyncio.run(generic_formulier.formulier("K1"))
    assert [v["sleutel"] for v in uit["velden"]] == ["CD_X", "T"]
    assert list(uit["opties"]) == ["OPT"]
    assert oproepen == [{"procedure_key": "K1"}, {"sleutels": ["OPT"]}]
    assert uit["vrije_tekst"] == "_3GenericDetail_T_ExtraInfo"
    assert asyncio.run(generic_formulier.formulier("K1")) is uit and len(oproepen) == 2  # gecached


def test_formulier_zonder_keuzevelden_vraagt_geen_opties(monkeypatch):
    oproepen = []

    async def alle(sql, params):
        oproepen.append(sql)
        return [veld(field_type="textarea", options_key=None)]

    monkeypatch.setattr(tarificatie, "_alle", alle)
    asyncio.run(generic_formulier.formulier("K2"))
    assert len(oproepen) == 1


def test_sql_filtert_persoonlijke_rijen_en_splitst_procedure_key():
    assert "coalesce(email_adres, '') = ''" in generic_formulier.VELDEN_SQL
    assert "string_to_array(replace(procedure_key, ' ', ''), ',')" in generic_formulier.VELDEN_SQL
    assert "coalesce(email_adres, '') = ''" in generic_formulier.OPTIES_SQL


# --- API ---


def fake(monkeypatch, ingreep=INGREEP, formulier="_3GenericDetailForm", procedure_key="K1", details=None):
    async def artsen(groep):
        return ARTSEN

    async def is_assistent(groep, email, vandaag):
        return False

    async def ingreep_details(ingreep_id):
        return {**ingreep, "procedure_key": procedure_key, "detailformulier": formulier, "details": details if details is not None else {"CD_X": "1"}}

    async def rijen(ingreep_id):
        return [{"procedure_key": "K1", "procedure_name": "Schouder"}], []

    gevraagd = []

    async def formulier_van(procedure_key):
        gevraagd.append(procedure_key)
        return {"procedure_key": procedure_key, "velden": [{"sleutel": "CD_X"}], "opties": {}, "vrije_tekst": "_3GenericDetail_T_ExtraInfo"}

    monkeypatch.setattr(ingrepen, "artsen", artsen)
    monkeypatch.setattr(ingrepen, "is_assistent", is_assistent)
    monkeypatch.setattr(planning, "vandaag", lambda: date(2026, 10, 24))
    monkeypatch.setattr(detailformulier, "ingreep_met_details", ingreep_details)
    monkeypatch.setattr(tarificatie, "opgeslagen_rijen", rijen)
    monkeypatch.setattr(generic_formulier, "formulier", formulier_van)
    return gevraagd


def test_zonder_sessie_401():
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).get(URL).status_code == 401


def test_geeft_velden_van_de_hoofdprocedure_en_details(monkeypatch):
    gevraagd = fake(monkeypatch)
    r = login(monkeypatch).get(URL)
    assert r.status_code == 200
    assert gevraagd == ["K1"]
    assert r.json()["formulier"]["velden"] == [{"sleutel": "CD_X"}]
    assert r.json()["details"] == {"CD_X": "1"}
    assert r.json()["procedures"] == [{"procedure_key": "K1", "naam": "Schouder"}]
    assert r.json()["ingreep"]["datum"] == "2026-10-01"


def test_nog_geen_detailformulier_gekozen_vraagt_procedurecontrole(monkeypatch):
    fake(monkeypatch, formulier=None)

    async def geen(ingreep, formulier):
        return False

    monkeypatch.setattr(detailformulier, "hoort_bij_formulier", geen)
    assert login(monkeypatch).get(URL).status_code == 404


def test_ingreep_zonder_procedure_key_geeft_leeg_formulier(monkeypatch):
    gevraagd = fake(monkeypatch, procedure_key=None)
    r = login(monkeypatch).get(URL)
    assert r.status_code == 200 and gevraagd == []
    assert r.json()["formulier"]["velden"] == [] and r.json()["formulier"]["vrije_tekst"] == "_3GenericDetail_T_ExtraInfo"


def test_ingreep_van_andere_arts_van_de_groep_mag(monkeypatch):
    fake(monkeypatch, ingreep={**INGREEP, "arts_email": "andere@azdelta.be"})
    assert login(monkeypatch).get(URL).status_code == 200


def test_ingreep_van_andere_groep_404(monkeypatch):
    fake(monkeypatch, ingreep={**INGREEP, "arts_email": "vreemd@ander.be"})
    assert login(monkeypatch).get(URL).status_code == 404


def test_gebruiker_buiten_de_groep_403(monkeypatch):
    fake(monkeypatch)

    async def andere_groep(ortho_group):
        return [{"naam": "x", "email": "x@azdelta.be", "actief": True}]

    monkeypatch.setattr(ingrepen, "artsen", andere_groep)
    assert login(monkeypatch).get(URL).status_code == 403


def test_ander_detailformulier_404(monkeypatch):
    fake(monkeypatch, formulier="_3KnieTKP")
    assert login(monkeypatch).get(URL).status_code == 404


def test_onbekende_of_ongeldige_ingreep_404(monkeypatch):
    fake(monkeypatch)
    assert login(monkeypatch).get("/api/generic-formulier/0").status_code == 404
    assert login(monkeypatch).get("/api/generic-formulier/99999999999").status_code == 404


def test_db_fout_503(monkeypatch):
    fake(monkeypatch)

    async def stuk(procedure_key):
        raise RuntimeError("db")

    monkeypatch.setattr(generic_formulier, "formulier", stuk)
    assert login(monkeypatch).get(URL).status_code == 503


def test_voorwaarden_worden_aan_het_veld_van_de_procedure_gekoppeld():
    rijen = [
        veld(technical_names="_3HeupTHPR_CD_USE_ROBOT", order=1, options_key="OPT"),
        veld(technical_names="_3HeupTHPR_CD_TPE_ROBOT", order=2, visible_if="_3HeupTHPR_CD_USE_ROBOT == '1'", required_if="CD_USE_ROBOT includes '1'"),
    ]
    velden, _ = generic_formulier.bouw_velden(rijen, {"OPT": [{}]})
    assert velden[1]["zichtbaar_als"]["veld"] == "_3HeupTHPR_CD_USE_ROBOT"
    assert velden[1]["verplicht_als"]["veld"] == "_3HeupTHPR_CD_USE_ROBOT"


# --- opslaan: opruimen, verplicht en types ---


def maak(rijen, opties=None):
    opties = opties if opties is not None else {"OPT": [{"waarde": w, "label": w, "ouder_waarde": None, "afbeelding": None, "extra": None} for w in ("1", "2", "x", "y")]}
    velden, _ = generic_formulier.bouw_velden(rijen, opties)
    return {"procedure_key": "K1", "velden": velden, "opties": opties, "vrije_tekst": generic_formulier.VRIJE_TEKST}


def test_opschonen_laat_waarden_van_verborgen_velden_weg():
    f = maak([veld(technical_names="A", order=1), veld(technical_names="B", order=2, visible_if="A == '1'")])
    assert generic_formulier.opschonen(f, {"A": "1", "B": "x"}) == {"A": "1", "B": "x"}
    assert generic_formulier.opschonen(f, {"A": "2", "B": "x"}) == {"A": "2"}


def test_opschonen_herhaalt_bij_ketens():
    f = maak([veld(technical_names="A", order=1), veld(technical_names="B", order=2, visible_if="A == '1'"), veld(technical_names="C", order=3, visible_if="B == 'x'")])
    assert generic_formulier.opschonen(f, {"A": "2", "B": "x", "C": "y"}) == {"A": "2"}


def test_opschonen_laat_een_waarde_weg_die_geen_keuze_is_van_haar_veld():
    # Kernregel: een verouderde code (bv. een standaardwaarde uit generic_proc die geen optie meer is) wordt niet bewaard.
    f = maak([veld(technical_names="A", order=1), veld(technical_names="M", order=2, field_type="multi_select")])
    assert generic_formulier.opschonen(f, {"A": "week1", "M": ["1", "oud", "x"]}) == {"M": ["1", "x"]}
    assert generic_formulier.opschonen(f, {"A": "1", "M": ["oud"]}) == {"A": "1"}


def test_opschonen_geeft_een_keuzeveld_zonder_opties_nooit_een_waarde():
    f = maak([veld(technical_names="A", order=1, options_key="LEEG")], opties={})
    assert f["velden"][0]["zonder_opties"] is True
    assert generic_formulier.opschonen(f, {"A": "438409006"}) == {}


def test_opschonen_laat_onbekende_sleutels_weg_maar_houdt_de_vrije_tekst():
    f = maak([veld(technical_names="A")])
    assert generic_formulier.opschonen(f, {"A": "1", "WEG": "x", "_3GenericDetail_T_ExtraInfo": "tekst"}) == {"A": "1", "_3GenericDetail_T_ExtraInfo": "tekst"}


def test_opschonen_houdt_enkel_opties_die_bij_het_ouderveld_horen():
    opties = {
        "OUDER": [{"waarde": "a", "label": "a", "ouder_waarde": None, "afbeelding": None, "extra": None}, {"waarde": "b", "label": "b", "ouder_waarde": None, "afbeelding": None, "extra": None}],
        "KIND": [
            {"waarde": "x", "label": "x", "ouder_waarde": "a", "afbeelding": None, "extra": None},
            {"waarde": "y", "label": "y", "ouder_waarde": "b", "afbeelding": None, "extra": None},
            {"waarde": "z", "label": "z", "ouder_waarde": None, "afbeelding": None, "extra": None},
        ],
    }
    f = maak(
        [veld(technical_names="O", order=1, options_key="OUDER"), veld(technical_names="K", order=2, options_key="KIND", options_parent_technical_name="O", field_type="multi_select")],
        opties,
    )
    assert generic_formulier.opschonen(f, {"O": "a", "K": ["x", "y", "z"]}) == {"O": "a", "K": ["x", "z"]}
    assert generic_formulier.opschonen(f, {"O": "b", "K": ["x"]}) == {"O": "b"}  # niets meer over: het veld verdwijnt
    assert generic_formulier.opschonen(f, {"K": ["x", "z"]}) == {"K": ["z"]}  # zonder ouderwaarde enkel de algemene opties


def test_ouder_met_verouderd_voorvoegsel_wordt_gekoppeld():
    rijen = [veld(technical_names="_3HeupTHPR_O", order=1), veld(technical_names="K", order=2, options_parent_technical_name="O")]
    velden, _ = generic_formulier.bouw_velden(rijen, {"OPT": [{}]})
    assert velden[1]["ouder"] == "_3HeupTHPR_O"


def test_ontbrekend_verplicht_en_verplicht_als():
    f = maak([
        veld(technical_names="A", order=1, required="Y", fields="Veld A"),
        veld(technical_names="B", order=2, required="N", required_if="A == '1'", fields="Veld B"),
        veld(technical_names="C", order=3, required="Y", visible_if="A == '9'", fields="Veld C"),  # verborgen
        veld(technical_names="D", order=4, required="Y", field_type="switch", options_key=None),  # schakelaar: nooit ontbrekend
    ])
    assert generic_formulier.ontbrekend(f, {}) == ["Veld A"]
    assert generic_formulier.ontbrekend(f, {"A": "1"}) == ["Veld B"]
    assert generic_formulier.ontbrekend(f, {"A": "1", "B": "x"}) == []


def test_valideer_geeft_schone_details():
    f = maak([veld(technical_names="A", required="Y"), veld(technical_names="M", order=2, field_type="multi_select"), veld(technical_names="S", order=3, field_type="switch", options_key=None),
              veld(technical_names="N", order=4, field_type="number", options_key=None), veld(technical_names="T", order=5, field_type="textarea", options_key=None)])
    uit = generic_formulier.valideer(f, {"A": "1", "M": [], "S": False, "N": 3.5, "T": "  ", "_3GenericDetail_T_ExtraInfo": "vrij"})
    assert uit == {"A": "1", "N": 3.5, "_3GenericDetail_T_ExtraInfo": "vrij"}
    assert generic_formulier.valideer(f, {"A": "1", "S": True})["S"] is True


def test_valideer_weigert_onbekende_sleutel_fout_type_en_ontbrekend_verplicht():
    import pytest

    from app.opslag import OpslagFout

    f = maak([veld(technical_names="A", required="Y", fields="Veld A"), veld(technical_names="M", order=2, field_type="multi_select"), veld(technical_names="N", order=3, field_type="number", options_key=None)])
    for slecht in ({"A": "1", "ONBEKEND": "x"}, {"A": ["1"]}, {"A": "1", "M": "niet-lijst"}, {"A": "1", "N": "3"}, {"A": "1", "N": True}, {"A": "x" * 2001}, {"A": "1", "_3GenericDetail_T_ExtraInfo": 5}):
        with pytest.raises(OpslagFout):
            generic_formulier.valideer(f, slecht)
    with pytest.raises(OpslagFout, match="Verplicht: Veld A"):
        generic_formulier.valideer(f, {})


def test_vrije_tekst_mag_langer():
    f = maak([])
    assert generic_formulier.valideer(f, {"_3GenericDetail_T_ExtraInfo": "x" * 4000})["_3GenericDetail_T_ExtraInfo"] == "x" * 4000


# --- POST ---


def fake_opslaan(monkeypatch, **kw):
    from app import opslag

    gevraagd = fake(monkeypatch, **kw)
    bewaard = []

    async def formulier_van(procedure_key):
        return maak([veld(technical_names="CD_X", required="Y", fields="Keuze"), veld(technical_names="CD_Y", order=2, visible_if="CD_X == '1'", field_type="textarea", options_key=None)])

    async def bewaar(ingreep_id, formulier, details):
        bewaard.append((ingreep_id, formulier, details))

    monkeypatch.setattr(generic_formulier, "formulier", formulier_van)
    monkeypatch.setattr(opslag, "bewaar_details", bewaar)
    return bewaard


def test_post_zonder_sessie_401():
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).post(URL, json={"details": {}}).status_code == 401


def test_post_bewaart_opgeschoonde_details(monkeypatch):
    bewaard = fake_opslaan(monkeypatch)
    r = login(monkeypatch).post(URL, json={"details": {"CD_X": "2", "CD_Y": "verborgen"}})
    assert r.status_code == 200 and r.json() == {"ingreep_id": 7}
    assert bewaard == [(7, "_3GenericDetailForm", {"CD_X": "2"})]  # CD_Y is verborgen bij CD_X = 2


def test_post_ontbrekend_verplicht_422_en_niets_bewaard(monkeypatch):
    bewaard = fake_opslaan(monkeypatch)
    r = login(monkeypatch).post(URL, json={"details": {"CD_Y": "x"}})
    assert r.status_code == 422 and "Keuze" in r.json()["detail"] and bewaard == []


def test_post_onbekende_sleutel_422(monkeypatch):
    fake_opslaan(monkeypatch)
    assert login(monkeypatch).post(URL, json={"details": {"CD_X": "1", "ONBEKEND": "x"}}).status_code == 422


def test_post_ingreep_van_andere_groep_404(monkeypatch):
    bewaard = fake_opslaan(monkeypatch, ingreep={**INGREEP, "arts_email": "vreemd@ander.be"})
    assert login(monkeypatch).post(URL, json={"details": {"CD_X": "1"}}).status_code == 404 and bewaard == []


def test_post_buiten_de_groep_403(monkeypatch):
    bewaard = fake_opslaan(monkeypatch)

    async def andere_groep(ortho_group):
        return [{"naam": "x", "email": "x@azdelta.be", "actief": True}]

    monkeypatch.setattr(ingrepen, "artsen", andere_groep)
    assert login(monkeypatch).post(URL, json={"details": {"CD_X": "1"}}).status_code == 403 and bewaard == []


def test_post_ander_detailformulier_404(monkeypatch):
    bewaard = fake_opslaan(monkeypatch, formulier="_3KnieTKP")
    assert login(monkeypatch).post(URL, json={"details": {"CD_X": "1"}}).status_code == 404 and bewaard == []


def test_post_ingreep_zonder_procedure_key_bewaart_enkel_vrije_tekst(monkeypatch):
    bewaard = fake_opslaan(monkeypatch, procedure_key=None)
    r = login(monkeypatch).post(URL, json={"details": {"_3GenericDetail_T_ExtraInfo": "vrij"}})
    assert r.status_code == 200 and bewaard == [(7, "_3GenericDetailForm", {"_3GenericDetail_T_ExtraInfo": "vrij"})]
    assert login(monkeypatch).post(URL, json={"details": {"CD_X": "1"}}).status_code == 422


def test_post_db_fout_503(monkeypatch):
    from app import opslag

    fake_opslaan(monkeypatch)

    async def stuk(ingreep_id, formulier, details):
        raise RuntimeError("db")

    monkeypatch.setattr(opslag, "bewaar_details", stuk)
    r = login(monkeypatch).post(URL, json={"details": {"CD_X": "1"}})
    assert r.status_code == 503 and "niets bewaard" in r.json()["detail"]


# --- Generiek formulier voor een procedure die nog niet bewaard is (popup "Details" in de tarificatie) ---

def test_voor_zonder_sessie_401():
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).get("/api/generic-formulier-voor?procedure_key=K1").status_code == 401


def test_voor_geeft_velden_van_de_procedure_zonder_details(monkeypatch):
    gevraagd = fake(monkeypatch)
    r = login(monkeypatch).get("/api/generic-formulier-voor?procedure_key=K1")
    assert r.status_code == 200
    j = r.json()
    assert j["details"] == {} and j["ingreep"] is None
    assert j["formulier"]["procedure_key"] == "K1" and gevraagd == ["K1"]


def test_voor_buiten_de_groep_403(monkeypatch):
    fake(monkeypatch)

    async def andere_groep(groep):
        return [{"naam": "x", "email": "x@azdelta.be", "actief": True}]

    monkeypatch.setattr(ingrepen, "artsen", andere_groep)
    assert login(monkeypatch).get("/api/generic-formulier-voor?procedure_key=K1").status_code == 403
