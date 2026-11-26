import asyncio
from datetime import date, datetime

import httpx
import pytest

from app import brief, brief_parsers as p, brief_voorbeelden as v, ingrepen, planning
from app.config import settings
from tests.test_ingrepen import ARTSEN
from tests.test_planning import login

# --- Vertaling van codes ---

THPTKP = {
    "CD_IMPLANT": {"label": "Implantaat bij knieprothese", "opties": [{"label": "unicondylaire knieprothese", "waarde": "466873001"}]},
    "CD_TIB_SIZE": {"label": "maat tibiale component", "opties": [{"label": "4", "waarde": "4"}]},
    "CD_TIB_CEM_AB": {"label": "Naam cement (met antibiotica) tibia", "opties": [{"label": "Palacos", "waarde": "CN0020"}]},
    "TX_VRIJ": {"label": "3.2 | Vrije opmerking", "opties": []},
}
CEMENTEN = {
    "CEMENT_NAME_81": [{"label": "Palacos R+G", "waarde": "CN0020"}, {"label": "Cerament G", "waarde": "CN0002"}],
    "CEMENT_NAME_83": [{"label": "Cemex", "waarde": "CN0100"}],
}
ALGEMEEN = p.algemene_velden([
    {"fieldname": "CA_ANESTESIE", "fieldlabel": "Type anesthesie", "optionvalue": "27372005", "optionlabel": "Locoregionaal"},
    {"fieldname": "CA_ANESTESIE", "fieldlabel": "Type anesthesie", "optionvalue": "26147006", "optionlabel": "Epiduraal"},
    {"fieldname": "CA_ANESTESIE", "fieldlabel": "Type anesthesie", "optionvalue": "74964007", "optionlabel": "Andere"},
    {"fieldname": "CA_POSTOP_WB", "fieldlabel": "Belasting", "optionvalue": "wb_full", "optionlabel": "Volledig belasten"},
    {"fieldname": "CA_PROCEDURE_DETAILS", "fieldlabel": "Details", "optionvalue": None, "optionlabel": None},
])


def test_vertaal_lijst_en_onbekende_code():
    opties = p.opties_map([{"label": "Locoregionaal", "waarde": "1"}, {"label": "Epiduraal", "waarde": "2"}])
    assert p.vertaal(["1", "2"], opties) == ("Locoregionaal, Epiduraal", True)
    assert p.vertaal(["1", "99"], opties) == ("Locoregionaal, 99", False)  # onvertaald: de code gaat nog mee


def test_vertaal_vrije_tekst_zonder_keuzelijst_is_in_orde():
    assert p.vertaal("gewoon tekst", {}) == ("gewoon tekst", True)


def test_vertaal_andere_gebruikt_de_vrije_tekst():
    assert p.vertaal(["74964007"], {"74964007": "Andere"}, "Spinale blok") == ("Spinale blok", True)


def test_detailformulier_vertaalt_codes_cement_en_labels():
    details = {
        "_3KnieTKP_CD_IMPLANT": "466873001", "_3KnieTKP_CD_TIB_SIZE": "4", "_3KnieTKP_CD_TIB_CEM_AB": "CN0002",
        "_3KnieTKP_TX_VRIJ": "tekst", "_3KnieTKP_TX_ExtraInfo": "extra", "_3KnieTKP_CA_ANESTESIE": ["27372005"],
        "_3KnieTKP_CD_LEEG": "", "_3KnieTKPRevisie_CD_IMPLANT": "466873001",
    }
    rijen = p.detail_rijen(("_3KnieTKP_",), details, THPTKP, CEMENTEN)
    assert p.regels(rijen) == (
        "Implantaat bij knieprothese: unicondylaire knieprothese\n"
        "maat tibiale component: 4\n"
        "Naam cement (met antibiotica) tibia: Cerament G\n"  # uit de cementenlijst, niet enkel uit thptkp
        "Vrije opmerking: tekst\n"
        "Extra informatie: extra"
    )
    assert {r["status"] for r in rijen} == {p.OK}  # anesthesie en andere formulieren horen er niet bij


def test_detailformulier_meldt_wat_niet_vertaald_is():
    details = {"_3KnieTKP_CD_IMPLANT": "onbekende-code", "_3KnieTKP_CD_NIEUW": "x"}
    rijen = p.detail_rijen(("_3KnieTKP_",), details, THPTKP, CEMENTEN)
    assert [(r["veld"], r["status"]) for r in rijen] == [("CD_IMPLANT", p.ONVERTAALD), ("CD_NIEUW", p.ONVERTAALD)]
    assert rijen[1]["label"] == "CD_NIEUW"  # het model krijgt de technische naam: zichtbaar als onvertaald


def test_detail_rijen_negeert_sleutels_van_andere_formulieren_en_kent_extra_voorvoegsels():
    assert p.detail_rijen(("_3HeupTHP_",), {"_3KnieTKP_CD_X": "1"}, THPTKP, CEMENTEN) == []
    rijen = p.detail_rijen(("_3KnieTKPRevisie_", "_3KnieTKP_"), {"_3KnieTKP_CD_X": "1", "_3KnieTKPRevisie_CD_Y": "2"}, THPTKP, CEMENTEN)
    assert [r["veld"] for r in rijen] == ["CD_X", "CD_Y"]


def test_tag_van_formulier():
    assert p.tag_van("_3KnieTKP") == "knie_tkp_details"
    assert p.tag_van("_3HeupTHP") == "heup_thp_details"
    assert p.tag_van("_3SchouderInstabiliteit") == "schouder_instabiliteit_details"


def test_peroperatief_en_postoperatief_apart():
    details = {
        "_3KnieTKP_CA_ANESTESIE": ["27372005", "26147006"], "_3KnieTKP_CA_PROCEDURE_DETAILS": "vrije tekst",
        "_3KnieTKP_CA_POSTOP_WB": ["wb_full"], "_3KnieTKP_CA_LEEG": [""],
    }
    assert p.regels(p.algemene_rijen(details, ALGEMEEN, postop=False)) == "Type anesthesie: Locoregionaal, Epiduraal\nExtra details: vrije tekst"
    assert p.regels(p.algemene_rijen(details, ALGEMEEN, postop=True)) == "Belasting: Volledig belasten"


def test_algemene_velden_andere_en_onbekend_veld():
    details = {"_3KnieTKP_CA_ANESTESIE": ["74964007"], "_3KnieTKP_CA_ANESTESIE_OTH": "Spinaal", "_3KnieTKP_CA_VREEMD": "x"}
    rijen = p.algemene_rijen(details, ALGEMEEN, postop=False)
    assert [(r["veld"], r["ai"], r["status"]) for r in rijen] == [
        ("_3KnieTKP_CA_ANESTESIE", "Spinaal", p.OK),
        ("_3KnieTKP_CA_VREEMD", "x", p.ONBEKEND),  # niet in de keuzelijsten: het model krijgt de technische naam
    ]
    assert p.regels(rijen) == "Type anesthesie: Spinaal\nCA_VREEMD: x"  # alles gaat mee


def test_oude_code_is_onvertaald_maar_blijft_zichtbaar():
    rijen = p.algemene_rijen({"CA_POSTOP_WB": ["oude_code"]}, ALGEMEEN, postop=True)
    assert rijen[0]["status"] == p.ONVERTAALD and rijen[0]["ai"] == "oude_code"


# --- Patiënt, ingreep, procedures ---


def test_patient_bmi_enkel_voor_knie_rug_heup_en_leeftijd_op_de_ingreepdatum():
    patient = {"date_of_birth": datetime(1996, 10, 29), "gewicht": 80, "lengte": 180, "postcode": None, "bmi": 24.7, "geslacht": "man", "asa_klasse": ""}
    knie = {r["veld"]: r["ai"] for r in p.patient_rijen(patient, "Knie", date(2026, 10, 28))}
    assert knie == {"date_of_birth": "1996-10-29", "gewicht": "80", "lengte": "180", "bmi": "24.7", "geslacht": "man", "leeftijd": "29"}
    assert "bmi" not in {r["veld"] for r in p.patient_rijen(patient, "Hand/Pols", date(2026, 10, 28))}
    assert p.patient_rijen(None, "Knie", date(2026, 10, 28)) == []


def test_ingreep_laat_interne_velden_en_lege_waarden_weg():
    ingreep = {
        "ingreep_id": 7, "patient_id": "P1", "arts_email": "a@b.be", "details": {"x": 1}, "detailformulier": "_3KnieTKP", "procedure_key": "K1",
        "date_procedure": date(2026, 10, 1), "arts": "Dr. Test", "infectie": "Nee", "revisie": "", "ambulant_gehospitaliseerd": "Ambulant",
        "amyloidose_biopsie": False, "markering": True, "revisie_tekst": "false", "lateraliteit": "true",
    }
    assert p.regels(p.ingreep_rijen(ingreep)) == "date_procedure: 2026-10-01\narts: Dr. Test\nambulant_gehospitaliseerd: Ambulant\nmarkering: ja\nlateraliteit: ja"


def test_procedures_en_tarificatie_tekst():
    procedures = [
        {"procedure_key": "K1", "procedure_name": "TKP", "description_snomed": "totale knieprothese", "snomed_code_main": "123", "lateraliteit": "7771000", "stralen": None},
        {"procedure_key": "V1", "procedure_name": "Voorvoet", "description_snomed": None, "snomed_code_main": None, "lateraliteit": "24028007", "stralen": "straal3"},
    ]
    tarieven = [{"nomenclatuur": "290264", "n_waarde": "N 600", "label_short_nl": "TKP", "lateraliteit": "Links", "straal": None}]
    tekst = p.ingreep_tekst([], [r for r in p.procedure_rijen(procedures)], p.tarificatie_rijen(tarieven))
    assert "1. TKP - totale knieprothese | Snomed: 123 | Links" in tekst
    assert "2. Voorvoet | Rechts | Stralen: straal3" in tekst
    assert tekst.endswith("Tarificaties:\n1. 290264 N 600 TKP Links")


def test_ingreep_zonder_procedures():
    assert p.ingreep_tekst([], [], []).endswith("Procedures:\nGeen procedures gevonden.")


# --- Correcties, voorbeeldbrieven ---


def test_correcties_met_context():
    uit = v.correcties_van("De patiënt werd geopereerd onder narcose en kon naar huis.", "De patiënt werd geopereerd onder regionale anesthesie en kon naar huis.")
    assert len(uit) == 1
    assert "narcose" in uit[0]["vervangen"] and "regionale anesthesie" in uit[0]["door"]
    assert uit[0]["vervangen"].startswith("rd geopereerd onder ") or "geopereerd onder" in uit[0]["vervangen"]
    assert v.correcties_van("zelfde", "zelfde") == []


def test_correcties_alleen_invoeging_en_verwijdering():
    uit = v.correcties_van("Tekst A. Tekst B.", "Tekst A. Extra zin. Tekst B.")
    assert len(uit) == 1 and "Extra zin." in uit[0]["door"] and "Extra zin." not in uit[0]["vervangen"]


BRIEVEN = [
    {"id": f"b{i}", "titel": f"brief {i}", "domeinen": ["Knie"], "procedure_keys": [f"K{i}"], "tekst": f"tekst {i}"} for i in range(8)
]


def test_exacte_match_wint_van_willekeur():
    keuze = v.kies_referentiebrieven(BRIEVEN, "K3", 1)
    assert [b["id"] for b in keuze] == ["b3"] and keuze[0]["reden"].startswith("exacte match")


def test_zonder_match_vijf_vaste_willekeurige_per_ingreep():
    een = v.kies_referentiebrieven(BRIEVEN, "ONBEKEND", 42)
    assert len(een) == 5
    assert [b["id"] for b in een] == [b["id"] for b in v.kies_referentiebrieven(list(reversed(BRIEVEN)), "ONBEKEND", 42)]  # niet afhankelijk van de volgorde bij Contentful
    assert [b["id"] for b in een] != [b["id"] for b in v.kies_referentiebrieven(BRIEVEN, "ONBEKEND", 43)]


def test_zonder_brieven_geen_keuze():
    assert v.kies_referentiebrieven([], "K1", 1) == []


def test_selflearning_en_correcties_filteren_op_arts_en_groep(monkeypatch):
    gezien = []

    async def alle(sql, params):
        gezien.append((sql, params))
        return []

    monkeypatch.setattr(v, "_alle", alle)
    asyncio.run(v.selflearning_brieven("dr.test@azdelta.be", "AZDelta", "K1", "Knie", 7))
    asyncio.run(v.correcties("dr.test@azdelta.be", "AZDelta", "Knie", 7))
    for sql, params in gezien:
        assert params["arts_email"] == "dr.test@azdelta.be" and params["ortho_group"] == "AZDelta"
        assert "ortho_group = %(ortho_group)s" in sql and "ingreep_id > %(vanaf)s" in sql
        assert params["vanaf"] == 4917 and params["ingreep_id"] == 7  # oudere brieven en de ingreep zelf tellen niet mee


def mock_contentful(monkeypatch, handler):
    monkeypatch.setattr(settings, "contentful_token", "geheim-token")
    echt = httpx.AsyncClient
    monkeypatch.setattr(v.httpx, "AsyncClient", lambda **kw: echt(transport=httpx.MockTransport(handler), **kw))


def test_contentful_haalt_brieven_op_met_bearer_en_filter(monkeypatch):
    aanvragen = []

    def handler(request):
        aanvragen.append(request)
        return httpx.Response(200, json={"items": [
            {"sys": {"id": "a"}, "fields": {"titel": "TKP", "domein": ["Knie"], "procedureKeys": ["K1", "K2"], "template": "Brief A"}},
            {"sys": {"id": "b"}, "fields": {"domein": ["knie", "Heup"], "procedureKeys": "K3", "template": "Brief B"}},
            {"sys": {"id": "c"}, "fields": {"domein": ["Heup"], "procedureKeys": [], "template": "Andere regio"}},
            {"sys": {"id": "d"}, "fields": {"domein": ["Knie"], "template": "  "}},
        ]})

    mock_contentful(monkeypatch, handler)
    brieven = asyncio.run(v.contentful_brieven("Knie"))
    assert [b["id"] for b in brieven] == ["a", "b"]
    assert brieven[1]["procedure_keys"] == ["K3"]
    r = aanvragen[0]
    assert r.headers["authorization"] == "Bearer geheim-token" and "geheim-token" not in str(r.url)  # token nooit in de URL
    assert r.url.params["content_type"] == "voorbeeldBrief" and r.url.params["fields.domein"] == "Knie"
    assert "xzjr827esr4k/environments/master/entries" in r.url.path
    asyncio.run(v.contentful_brieven("Knie"))
    assert len(aanvragen) == 1  # uit het geheugen


def test_contentful_fout_of_zonder_token(monkeypatch):
    mock_contentful(monkeypatch, lambda request: httpx.Response(500))
    with pytest.raises(v.ContentfulFout):
        asyncio.run(v.contentful_brieven("Knie"))
    monkeypatch.setattr(settings, "contentful_token", "")
    with pytest.raises(v.ContentfulFout):
        asyncio.run(v.contentful_brieven("Heup"))


# --- Prompt ---


def sample_ingreep(**extra):
    return {
        "ingreep_id": 7, "patient_id": "P1", "arts_email": "dr.test@azdelta.be", "date_procedure": date(2026, 10, 1), "domein": "Knie",
        "procedure_key": "K1", "detailformulier": "_3KnieTKP", "arts": "Dr. Test", "details": {"_3KnieTKP_CD_IMPLANT": "466873001", "_3KnieTKP_CA_ANESTESIE": ["27372005"]},
        **extra,
    }


def sample_blokken(correcties=(), leer=(), referenties=()):
    procedures = [{"procedure_key": "K1", "procedure_name": "TKP", "description_snomed": None, "snomed_code_main": None, "lateraliteit": "7771000", "stralen": None}]
    return brief.bouw_blokken(
        sample_ingreep(), {"date_of_birth": datetime(1970, 1, 1), "geslacht": "man"}, procedures, [], ALGEMEEN, {"velden": THPTKP, "cementen": CEMENTEN},
        {"tekst": "STIJL", "bron": "persoonlijk"}, list(leer), list(correcties), list(referenties),
    )


def test_prompt_volgorde_en_lege_blokken_weggelaten():
    blokken = sample_blokken()
    assert [b["sleutel"] for b in blokken] == ["instructies", "patient", "ingreep", "perop", "detail", "postop", "stijl", "voorbeelden"]
    prompt = brief.bouw_prompt(blokken)
    assert prompt.startswith("<brief_prompt>\n<instructies>\n") and prompt.endswith("</brief_prompt>")
    tags = [t for t in ("patient_informatie", "ingreep_informatie", "peroperatieve_details", "knie_tkp_details", "stijlbrief") if f"<{t}>" in prompt]
    assert tags == ["patient_informatie", "ingreep_informatie", "peroperatieve_details", "knie_tkp_details", "stijlbrief"]
    assert prompt.index("<patient_informatie>") < prompt.index("<ingreep_informatie>") < prompt.index("<stijlbrief>")
    assert "<postoperatieve_instructies>" not in prompt and "<voorbeeldbrieven>" not in prompt  # leeg (de instructies noemen de tags wel)
    assert "Implantaat bij knieprothese: unicondylaire knieprothese" in prompt and "466873001" not in prompt  # geen codes naar het model
    assert "Type anesthesie: Locoregionaal" in prompt and "27372005" not in prompt
    assert "1. TKP | Links" in prompt and "dr.test@azdelta.be" not in prompt  # e-mailadres van de arts gaat niet mee
    assert "leeftijd: 56" in prompt


def test_prompt_met_voorbeelden_en_correcties():
    blokken = sample_blokken(
        correcties=[{"vervangen": "oud", "door": "nieuw"}],
        leer=[{"tekst": "vorige brief", "ingreep_id": 3, "datum": None, "reden": "zelfde procedure"}],
        referenties=[{"tekst": "referentie", "reden": "exacte match op de procedure"}],
    )
    prompt = brief.bouw_prompt(blokken)
    assert "<correctie_1>\nvervangen:\noud\n\ndoor:\nnieuw\n</correctie_1>" in prompt
    assert "<selflearningbrief_1>\nvorige brief\n</selflearningbrief_1>" in prompt
    assert "<voorbeeldbrief_1>\nreferentie\n</voorbeeldbrief_1>" in prompt
    assert prompt.index("<ai_correcties>") < prompt.index("<patient_informatie>") < prompt.index("<selflearningbrieven>") < prompt.index("<stijlbrief>") < prompt.index("<voorbeeldbrieven>")


def test_waarschuwingen_tellen_onbekende_velden_maar_niet_de_onvertaalde():
    ingreep = sample_ingreep(details={"_3KnieTKP_CD_IMPLANT": "fout", "_3KnieTKP_CA_VREEMD": "x"})
    blokken = brief.bouw_blokken(ingreep, None, [], [], ALGEMEEN, {"velden": THPTKP, "cementen": CEMENTEN}, {"tekst": "s", "bron": "standaard"}, [], [], [])
    w = brief.waarschuwingen_van(ingreep, blokken, contentful_fout=False, referenties=[])
    assert not any("niet vertaald" in t for t in w)
    assert any(t.startswith("1 veld(en) horen niet bij de keuzelijsten") for t in w)
    assert any("geen medische referentiebrieven" in t for t in w)
    assert "Genereren is uitgeschakeld" in " ".join(brief.waarschuwingen_van(ingreep, blokken, True, []))


def test_waarschuwing_voor_detailformulier_dat_nog_niet_bestaat():
    ingreep = sample_ingreep(detailformulier="_3Ontslag")
    assert any("_3Ontslag" in t for t in brief.waarschuwingen_van(ingreep, [], False, [BRIEVEN[0]]))


def test_ander_detailformulier_komt_in_de_prompt_met_eigen_tag():
    ingreep = sample_ingreep(detailformulier="_3HeupTHP", details={"_3HeupTHP_CD_THP_FEMO_NAME": "x1", "_3KnieTKP_CD_IMPLANT": "negeer"})
    velden = {"CD_THP_FEMO_NAME": {"label": "Femurcomponent", "opties": [{"label": "Femur X", "waarde": "x1"}]}}
    blokken = brief.bouw_blokken(ingreep, None, [], [], ALGEMEEN, {"velden": velden, "cementen": CEMENTEN}, {"tekst": "s", "bron": "standaard"}, [], [], [])
    prompt = brief.bouw_prompt(blokken)
    assert "<heup_thp_details>\nFemurcomponent: Femur X\n</heup_thp_details>" in prompt
    assert "knie_tkp_details" not in prompt and "negeer" not in prompt
    assert not any("kan v3 nog niet vertalen" in t for t in brief.waarschuwingen_van(ingreep, blokken, False, [BRIEVEN[0]]))


# --- API ---

URL = "/api/brief/7"


def fake_api(monkeypatch, ingreep=None, kan_genereren=True):
    async def artsen(groep):
        return ARTSEN

    async def is_assistent(groep, email, vandaag):
        return False

    async def haal(ingreep_id):
        return ingreep if ingreep is not None else sample_ingreep()

    async def voorbereiden(i, groep):
        return {"blokken": [], "prompt": "PROMPT", "tekens": 6, "waarschuwingen": [] if kan_genereren else ["Contentful weg."], "kan_genereren": kan_genereren, "bestaande_brief": None}

    monkeypatch.setattr(ingrepen, "artsen", artsen)
    monkeypatch.setattr(ingrepen, "is_assistent", is_assistent)
    monkeypatch.setattr(planning, "vandaag", lambda: date(2026, 10, 24))
    monkeypatch.setattr(brief, "ingreep", haal)
    monkeypatch.setattr(brief, "voorbereiden", voorbereiden)


def test_zonder_sessie_401_op_alle_briefendpoints():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    assert client.get(URL).status_code == 401
    assert client.post(URL + "/genereren").status_code == 401
    assert client.put(URL, json={"tekst": "x"}).status_code == 401


def test_voorbereiden_geeft_kop_en_prompt(monkeypatch):
    fake_api(monkeypatch)
    r = login(monkeypatch).get(URL)
    assert r.status_code == 200
    assert r.json()["prompt"] == "PROMPT" and r.json()["ingreep"]["datum"] == "2026-10-01" and r.json()["ingreep"]["arts"] == "dr. Test"


def test_ingreep_van_andere_groep_404_op_alle_briefendpoints(monkeypatch):
    fake_api(monkeypatch, ingreep=sample_ingreep(arts_email="vreemd@ander.be"))
    client = login(monkeypatch)
    assert client.get(URL).status_code == 404
    assert client.post(URL + "/genereren").status_code == 404
    assert client.put(URL, json={"tekst": "x"}).status_code == 404


def test_onbekende_ingreep_404(monkeypatch):
    fake_api(monkeypatch)

    async def geen(ingreep_id):
        return None

    monkeypatch.setattr(brief, "ingreep", geen)
    assert login(monkeypatch).get(URL).status_code == 404


def test_genereren_stuurt_de_prompt_van_de_server(monkeypatch):
    fake_api(monkeypatch)
    verstuurd = []

    async def genereer(prompt):
        verstuurd.append(prompt)
        return "De brief."

    monkeypatch.setattr(brief, "genereer", genereer)
    r = login(monkeypatch).post(URL + "/genereren", json={"prompt": "NEP"})
    assert r.status_code == 200 and r.json() == {"brief": "De brief.", "prompt": "PROMPT"}
    assert verstuurd == ["PROMPT"]  # nooit de prompt van de client


def test_genereren_geweigerd_zonder_voorbeeldbrieven(monkeypatch):
    fake_api(monkeypatch, kan_genereren=False)

    async def genereer(prompt):
        raise AssertionError("Gemini mag niet aangeroepen worden")

    monkeypatch.setattr(brief, "genereer", genereer)
    r = login(monkeypatch).post(URL + "/genereren")
    assert r.status_code == 503 and "Contentful" in r.json()["detail"]


def test_genereren_fout_geeft_leesbare_melding(monkeypatch):
    fake_api(monkeypatch)

    async def genereer(prompt):
        raise brief.BriefFout("Het AI-model gaf geen brief terug.")

    monkeypatch.setattr(brief, "genereer", genereer)
    r = login(monkeypatch).post(URL + "/genereren")
    assert r.status_code == 503 and r.json()["detail"] == "Het AI-model gaf geen brief terug."


def test_opslaan(monkeypatch):
    fake_api(monkeypatch)
    bewaard = []

    async def bewaar(ingreep, tekst, origineel):
        bewaard.append((ingreep["ingreep_id"], tekst, origineel))

    monkeypatch.setattr(brief, "bewaar", bewaar)
    client = login(monkeypatch)
    assert client.put(URL, json={"tekst": "Brief", "origineel": "AI"}).status_code == 200
    assert client.put(URL, json={"tekst": "Brief 2"}).status_code == 200
    assert bewaard == [(7, "Brief", "AI"), (7, "Brief 2", None)]
    assert client.put(URL, json={"tekst": ""}).status_code == 422
    assert client.put(URL, json={"tekst": "x" * (brief.MAX_BRIEF + 1)}).status_code == 422


def test_bewaar_weigert_ingreep_zonder_hoofdprocedure():
    with pytest.raises(brief.BriefFout):
        asyncio.run(brief.bewaar(sample_ingreep(procedure_key=None), "Brief", None))


def test_correcties_beperkt_tot_de_nieuwste_50(monkeypatch):
    async def alle(sql, params):
        # 30 brieven (nieuwste eerst) met elk twee aanpassingen = 60 correcties
        return [
            {"ingreep_id": 1000 - n, "datum": date(2026, 10, 1), "aibrief_origineel": f"Aaa {n} bbb ccc ddd eee fff ggg", "aibrief": f"Xxx {n} bbb ccc ddd eee fff Yyy"}
            for n in range(30)
        ]

    monkeypatch.setattr(v, "_alle", alle)
    uit = asyncio.run(v.correcties("dr.test@azdelta.be", "AZDelta", "Knie", 7))
    assert len(uit) == v.MAX_CORRECTIES == 50
    assert uit[0]["ingreep_id"] == 1000  # de nieuwste eerst


# --- Generiek detailformulier ---

GEN_VELDEN = [
    {"sleutel": "CD_DIAGNOSIS", "label": "AO-classificatie", "sectie": "diagnose", "opties_sleutel": "AO"},
    {"sleutel": "CD_CAUSE", "label": " Oorzaak ", "sectie": "diagnose", "opties_sleutel": "CAUSE"},
    {"sleutel": "CD_FIXATION", "label": "Fixatie", "sectie": "techniek", "opties_sleutel": "FIX"},
    {"sleutel": "TX_TECHNIEK", "label": "Aanvullende technische gegevens", "sectie": "techniek", "opties_sleutel": None},
    {"sleutel": "CD_SWITCH", "label": "Cerclage", "sectie": "techniek", "opties_sleutel": None},
    {"sleutel": "CD_WB", "label": "Steunname", "sectie": "postop", "opties_sleutel": "WB"},
]
GEN_LABELS = {"AO": {"31A2": "Instabiel pertrochanter"}, "CAUSE": {"fall": "Val van hoogte"}, "FIX": {"plate": "Plaat", "screw": "Schroef"}, "WB": {"full": "Volledige steunname"}}
VRIJ = "_3GenericDetail_T_ExtraInfo"


def gen(details):
    return p.generic_rijen(details, GEN_VELDEN, GEN_LABELS, VRIJ)


def test_generiek_vertaalt_codes_met_sectie_en_label():
    rijen = gen({"CD_DIAGNOSIS": "31A2", "CD_CAUSE": "fall", "CD_FIXATION": ["plate", "screw"], "TX_TECHNIEK": "vrije tekst", "CD_WB": "full", "CD_SWITCH": True})
    assert p.regels(rijen) == (
        "diagnose AO-classificatie: Instabiel pertrochanter\n"
        "diagnose Oorzaak: Val van hoogte\n"
        "techniek Fixatie: Plaat, Schroef\n"
        "techniek Aanvullende technische gegevens: vrije tekst\n"
        "techniek Cerclage: ja\n"
        "postop Steunname: Volledige steunname"
    )
    assert all(r["status"] == p.OK for r in rijen)


def test_generiek_volgorde_is_die_van_het_formulier_en_niet_van_de_details():
    assert [r["veld"] for r in gen({"CD_WB": "full", "CD_DIAGNOSIS": "31A2"})] == ["CD_DIAGNOSIS", "CD_WB"]


def test_generiek_vrije_tekst_gaat_ongewijzigd_mee_op_het_einde():
    rijen = gen({VRIJ: "  Patiënt kreeg 3 weken geleden: ‘x’ <b>  ", "CD_WB": "full"})
    assert p.regels(rijen).endswith("Extra info: Patiënt kreeg 3 weken geleden: ‘x’ <b>")
    assert rijen[-1]["status"] == p.OK


def test_generiek_onbekende_code_is_onvertaald_maar_blijft_zichtbaar():
    r = gen({"CD_DIAGNOSIS": "ONBEKEND", "CD_FIXATION": ["plate", "x"]})
    assert [(x["ai"], x["status"]) for x in r] == [("ONBEKEND", p.ONVERTAALD), ("Plaat, x", p.ONVERTAALD)]


def test_generiek_sleutel_zonder_veld_gaat_mee_met_zijn_technische_naam():
    rijen = gen({"CD_VERDWENEN": "1", "CD_WB": "full"})
    assert p.regels(rijen) == "postop Steunname: Volledige steunname\nCD_VERDWENEN: 1"  # alles gaat mee, onbekende velden met hun technische naam
    assert [(r["veld"], r["status"]) for r in rijen] == [("CD_WB", p.OK), ("CD_VERDWENEN", p.ONBEKEND)]
    assert gen({"CA_ANESTESIE": "x", "_3Fractuur_CD_X": "1"}) == [{"veld": "_3Fractuur_CD_X", "label": "_3Fractuur_CD_X", "ruw": "1", "ai": "1", "status": p.ONBEKEND}]  # CA_ is voor de algemene vertaling


def test_generiek_lege_waarden_en_uitgezette_schakelaar_vallen_weg():
    assert gen({"CD_DIAGNOSIS": "", "CD_FIXATION": [], "CD_SWITCH": False, "TX_TECHNIEK": "  ", VRIJ: " "}) == []


def test_generiek_getal_en_waarde_zonder_keuzelijst():
    velden = [{"sleutel": "N", "label": "Aantal", "sectie": "techniek", "opties_sleutel": None}, {"sleutel": "K", "label": "Keuze", "sectie": "techniek", "opties_sleutel": "ONTBREEKT"}]
    assert p.regels(p.generic_rijen({"N": 3, "K": "code"}, velden, {}, VRIJ)) == "techniek Aantal: 3\ntechniek Keuze: code"


def generiek_blokken(details, **extra):
    ingreep = sample_ingreep(detailformulier="_3GenericDetailForm", details=details, **extra)
    detail = {"velden": GEN_VELDEN, "labels": GEN_LABELS, "vrije_tekst": VRIJ}
    return ingreep, brief.bouw_blokken(ingreep, None, [], [], ALGEMEEN, detail, {"tekst": "s", "bron": "standaard"}, [], [], [])


def test_generiek_prompt_heeft_eigen_tag_en_vertaalt_ca_velden_apart():
    ingreep, blokken = generiek_blokken({"CD_DIAGNOSIS": "31A2", "CD_WB": "full", "CA_ANESTESIE": ["27372005"], "CA_POSTOP_WB": "wb_full", VRIJ: "vrij"})
    prompt = brief.bouw_prompt(blokken)
    assert "<generic_form_details>\ndiagnose AO-classificatie: Instabiel pertrochanter\npostop Steunname: Volledige steunname\nExtra info: vrij\n</generic_form_details>" in prompt
    assert "<peroperatieve_details>\nType anesthesie: Locoregionaal\n</peroperatieve_details>" in prompt  # zoals in Retool, voor elk formulier
    assert "<postoperatieve_instructies>\nBelasting: Volledig belasten\n</postoperatieve_instructies>" in prompt
    assert "knie_tkp_details" not in prompt
    assert "31A2" not in prompt and "27372005" not in prompt and "wb_full" not in prompt  # geen codes naar het model
    assert [b["sleutel"] for b in blokken if b["sleutel"] in ("detail", "perop", "postop")] == ["perop", "detail", "postop"]


def test_generiek_ca_veld_dat_het_formulier_zelf_kent_staat_niet_dubbel():
    velden = [*GEN_VELDEN, {"sleutel": "CA_ANESTESIE", "label": "Anesthesie", "sectie": "techniek", "opties_sleutel": "AN"}]
    ingreep = sample_ingreep(detailformulier="_3GenericDetailForm", details={"CA_ANESTESIE": "x"})
    detail = {"velden": velden, "labels": {"AN": {"x": "Spinaal"}}, "vrije_tekst": VRIJ}
    prompt = brief.bouw_prompt(brief.bouw_blokken(ingreep, None, [], [], ALGEMEEN, detail, {"tekst": "s", "bron": "standaard"}, [], [], []))
    assert prompt.count("Spinaal") == 1 and "techniek Anesthesie: Spinaal" in prompt and "Type anesthesie" not in prompt


def test_generiek_waarschuwingen_geen_nog_niet_vertaalbaar_maar_wel_onvertaald_en_onbekend():
    ingreep, blokken = generiek_blokken({"CD_DIAGNOSIS": "FOUT", "CD_VERDWENEN": "1"})
    w = brief.waarschuwingen_van(ingreep, blokken, False, [BRIEVEN[0]])
    assert not any("nog niet vertalen" in t for t in w)
    assert not any("niet vertaald" in t for t in w) and any(t.startswith("1 veld(en) horen niet bij de keuzelijsten") for t in w)


def test_bouw_labels_actieve_opties_van_de_procedure_gaan_voor_maar_oude_blijven_vertaalbaar():
    rijen = [
        {"options_key": "K", "label": "uit andere procedure", "value": "1", "procedure_key": "ANDER", "enabled": "true"},
        {"options_key": "K", "label": "uitgeschakeld", "value": "2", "procedure_key": None, "enabled": "false"},
        {"options_key": "K", "label": "actief", "value": "1", "procedure_key": "A, B", "enabled": "true"},
        {"options_key": "K", "label": None, "value": "3", "procedure_key": None, "enabled": "true"},
    ]
    from app import generic_formulier

    assert generic_formulier.bouw_labels(rijen, "A") == {"K": {"1": "actief", "2": "uitgeschakeld"}}


def test_vertaalgegevens_zonder_procedure_key_en_gecachet(monkeypatch):
    from app import generic_formulier, tarificatie

    assert asyncio.run(generic_formulier.vertaalgegevens(None)) == {"velden": [], "labels": {}, "vrije_tekst": VRIJ}
    oproepen = []

    async def alle(sql, params):
        oproepen.append(sql)
        if "generic_proc" in sql:
            return [{"fields": "L", "technical_names": "A", "order": 1, "field_type": "single_select", "required": "N", "options_key": "K", "section": "diagnose", "default_value": None,
                     "visible_if": None, "required_if": None, "layout_column": 1, "options_parent_technical_name": None, "subsection": None, "subsection_order": None}]
        return [{"options_key": "K", "label": "Ja", "value": "1", "procedure_key": None, "enabled": "true", "order": "1", "parent_value": None, "extra_info": None, "image_url": None}]

    monkeypatch.setattr(tarificatie, "_alle", alle)
    uit = asyncio.run(generic_formulier.vertaalgegevens("K9"))
    assert uit["labels"] == {"K": {"1": "Ja"}} and [v["sleutel"] for v in uit["velden"]] == ["A"]
    assert asyncio.run(generic_formulier.vertaalgegevens("K9")) is uit


def test_brieftekst_alleen_de_bewaarde_tekst(monkeypatch):
    fake_api(monkeypatch)

    async def bewaard(ingreep_id):
        return {"tekst": "Beste collega", "datum": "2026-10-20"}

    monkeypatch.setattr(brief, "bewaarde_brief", bewaard)
    r = login(monkeypatch).get(URL + "/tekst")
    assert r.status_code == 200 and r.json() == {"tekst": "Beste collega", "datum": "2026-10-20"}


def test_brieftekst_zonder_brief_404_en_zonder_sessie_401(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    fake_api(monkeypatch)

    async def geen(ingreep_id):
        return None

    monkeypatch.setattr(brief, "bewaarde_brief", geen)
    assert login(monkeypatch).get(URL + "/tekst").status_code == 404
    assert TestClient(app).get(URL + "/tekst").status_code == 401


def test_brieftekst_van_ingreep_buiten_de_groep_404(monkeypatch):
    fake_api(monkeypatch, ingreep={**sample_ingreep(), "arts_email": "vreemd@elders.be"})
    assert login(monkeypatch).get(URL + "/tekst").status_code == 404


def test_operatienummer_van_de_rug_gaat_niet_naar_de_brief():
    details = {"_3Spine_CD_BILL": "222111 - 222333", "_3Spine_CD_SMOK": "x"}
    rijen = p.detail_rijen(("_3Spine_",), details, {}, {})
    assert rijen and all("CD_BILL" not in str(r) and "222111" not in str(r) for r in rijen)


def test_bewaar_brief_kiest_de_sql_in_python_en_gebruikt_geen_coalesce(monkeypatch):
    # PostgreSQL kan het type van een parameter in COALESCE(%(x)s, ...) niet afleiden (AmbiguousParameter, 503); mocks vangen dat niet op.
    for sql in (brief.BEWAAR_MET_ORIGINEEL_SQL, brief.BEWAAR_ZONDER_ORIGINEEL_SQL, brief.UPDATE_MET_ORIGINEEL_SQL, brief.UPDATE_ZONDER_ORIGINEEL_SQL, brief._OPRUIM_SQL):
        assert "COALESCE" not in sql and "{" not in sql
    assert "aibrief_origineel = EXCLUDED" in brief.BEWAAR_MET_ORIGINEEL_SQL and "aibrief_origineel =" not in brief.BEWAAR_ZONDER_ORIGINEEL_SQL
    assert "aibrief_origineel = %(origineel)s" in brief.UPDATE_MET_ORIGINEEL_SQL and "aibrief_origineel" not in brief.UPDATE_ZONDER_ORIGINEEL_SQL

    uitgevoerd = []

    def maak_pool(bestaande_rijen):
        class Resultaat:
            rowcount = bestaande_rijen

        class Conn:
            async def execute(self, sql, params):
                uitgevoerd.append((sql, params))
                return Resultaat()

            def transaction(self):
                class T:
                    async def __aenter__(self_):
                        return None

                    async def __aexit__(self_, *a):
                        return False

                return T()

        class Pool:
            def connection(self, timeout=None):
                class Ctx:
                    async def __aenter__(self_):
                        return Conn()

                    async def __aexit__(self_, *a):
                        return False

                return Ctx()

        return Pool()

    ingreep = {"patient_id": "P1", "ingreep_id": 7, "procedure_key": "K1", "domein": "Knie", "arts_email": "a@b.be"}

    # Er bestaat al een brief: oudere rijen weg, de recentste bijwerken (de sleutel mag mee veranderen), geen nieuwe rij.
    monkeypatch.setattr(brief.db, "pool", maak_pool(1))
    asyncio.run(brief.bewaar(ingreep, " tekst ", "ai"))
    asyncio.run(brief.bewaar(ingreep, "tekst", None))
    assert [s for s, _ in uitgevoerd] == [brief._OPRUIM_SQL, brief.UPDATE_MET_ORIGINEEL_SQL, brief._OPRUIM_SQL, brief.UPDATE_ZONDER_ORIGINEEL_SQL]
    assert uitgevoerd[1][1]["origineel"] == "ai" and uitgevoerd[1][1]["brief"] == "tekst"

    # Nog geen brief: een nieuwe rij, met de brief als origineel als er geen AI-tekst meekomt.
    uitgevoerd.clear()
    monkeypatch.setattr(brief.db, "pool", maak_pool(0))
    asyncio.run(brief.bewaar(ingreep, "tekst", None))
    assert [s for s, _ in uitgevoerd] == [brief._OPRUIM_SQL, brief.UPDATE_ZONDER_ORIGINEEL_SQL, brief.BEWAAR_ZONDER_ORIGINEEL_SQL]
    assert uitgevoerd[2][1]["origineel"] == "tekst"  # nieuwe rij: de brief is het origineel


def test_markers_gaan_enkel_naar_de_brief_als_ze_aan_staan():
    from app import brief_parsers as p

    uit = {"revisie": "false", "infectie": "false", "infectie_informatie": "Trauma", "infectie_extra_tekst": "MRSA",
           "amyloidose_biopsie": False, "markering": False, "markering_tekst": "Let op"}
    assert p.ingreep_rijen(uit) == []  # ook niet de tekst die in een oude rij is blijven staan
    aan = {"revisie": "true", "infectie": "true", "infectie_informatie": "Trauma", "infectie_extra_tekst": "MRSA",
           "amyloidose_biopsie": True, "markering": True, "markering_tekst": "Let op"}
    assert {r["veld"]: r["ai"] for r in p.ingreep_rijen(aan)} == {
        "revisie": "ja", "infectie": "ja", "infectie_informatie": "Trauma", "infectie_extra_tekst": "MRSA",
        "amyloidose_biopsie": "ja", "markering": "ja", "markering_tekst": "Let op",
    }


# --- Meerdere formulieren en notities per rij (procedure + zijde) ---

THP_VELDEN = {"CD_THP_FEMO_NAME": {"label": "Femurcomponent", "opties": [{"label": "Femur X", "waarde": "x1"}]}}
LINKS, RECHTS = "7771000", "24028007"


def rij_van(key, naam, lateraliteit, formulier=None, details=None, notitie=None):
    return {"procedure_key": key, "procedure_name": naam, "description_snomed": None, "snomed_code_main": None, "lateraliteit": lateraliteit,
            "stralen": None, "detailformulier": formulier, "details": details, "notitie": notitie}


def thp_ingreep(**extra):
    return sample_ingreep(
        detailformulier="_3HeupTHP", domein="Heup", procedure_key="H1",
        details={"_3HeupTHP_CD_THP_FEMO_NAME": "x1", "_3HeupTHP_CA_POSTOP_WB": ["wb_full"]}, **extra,
    )


def test_extra_rijen_zonder_extra_formulieren_of_notities_is_leeg():
    ingreep = thp_ingreep()
    procedures = [rij_van("H1", "THP", LINKS, "_3HeupTHP", ingreep["details"])]
    extra = brief.extra_rijen(procedures, ingreep)
    assert extra["extras"] == [] and extra["notities"] == [] and extra["mirror"] == {"naam": "THP", "zijde": "links"}  # het enige formulier is de spiegel


def test_bilaterale_heup_geeft_een_extra_blok_met_procedure_en_zijde():
    ingreep = thp_ingreep()
    rechts = {"_3HeupTHP_CD_THP_FEMO_NAME": "x1", "_3HeupTHP_CA_ANESTESIE": ["27372005"]}
    procedures = [rij_van("H1", "THP", LINKS, "_3HeupTHP", ingreep["details"]), rij_van("H1", "THP", RECHTS, "_3HeupTHP", rechts)]
    extra = brief.extra_rijen(procedures, ingreep)
    assert [(e["naam"], e["zijde"]) for e in extra["extras"]] == [("THP", "rechts")]
    extra = {**extra, "extras": [{**e, "opties": {"velden": THP_VELDEN, "cementen": CEMENTEN}} for e in extra["extras"]]}
    blokken = brief.bouw_blokken(ingreep, None, procedures, [], ALGEMEEN, {"velden": THP_VELDEN, "cementen": CEMENTEN}, {"tekst": "s", "bron": "standaard"}, [], [], [], extra)
    prompt = brief.bouw_prompt(blokken)
    assert "Procedure: THP (links)\nFemurcomponent: Femur X" in prompt and "Procedure: THP (rechts)\nFemurcomponent: Femur X" in prompt
    assert prompt.count("<heup_thp_details>") == 2
    # de anesthesie van de rechterkant en het postoperatieve van de linkerkant staan één keer bij de gedeelde blokken
    assert "Type anesthesie: Locoregionaal" in prompt and prompt.count("Type anesthesie") == 1
    assert prompt.count("Belasting: Volledig belasten") == 1


def test_gedeelde_velden_gaan_een_keer_mee_en_de_eerste_wint():
    eerste = {"_3HeupTHP_CA_ANESTESIE": ["27372005"]}
    tweede = {"_3KnieTKP_CA_ANESTESIE": ["26147006"], "_3KnieTKP_CA_POSTOP_WB": ["wb_full"], "_3KnieTKP_CA_INCISIE": ["x"]}
    uit = p.gedeelde_details(eerste, [tweede])
    assert uit["_3HeupTHP_CA_ANESTESIE"] == ["27372005"] and "_3KnieTKP_CA_ANESTESIE" not in uit
    assert uit["_3KnieTKP_CA_POSTOP_WB"] == ["wb_full"]
    assert "_3KnieTKP_CA_INCISIE" not in uit  # per procedure: blijft bij het eigen formulier
    assert p.eigen_algemene_details(tweede) == {"_3KnieTKP_CA_INCISIE": ["x"]}


def test_een_extra_procedure_houdt_haar_eigen_incisie():
    ingreep = thp_ingreep()
    extra_details = {"_3HeupTHP_CD_THP_FEMO_NAME": "x1", "_3HeupTHP_CA_INCISIE": ["inc1"]}
    algemeen = {**ALGEMEEN, **p.algemene_velden([{"fieldname": "CA_INCISIE", "fieldlabel": "Incisie", "optionvalue": "inc1", "optionlabel": "Posterieur"}])}
    procedures = [rij_van("H1", "THP", LINKS, "_3HeupTHP", ingreep["details"]), rij_van("H1", "THP", RECHTS, "_3HeupTHP", extra_details)]
    extra = brief.extra_rijen(procedures, ingreep)
    extra = {**extra, "extras": [{**e, "opties": {"velden": THP_VELDEN, "cementen": CEMENTEN}} for e in extra["extras"]]}
    prompt = brief.bouw_prompt(brief.bouw_blokken(ingreep, None, procedures, [], algemeen, {"velden": THP_VELDEN, "cementen": CEMENTEN}, {"tekst": "s", "bron": "standaard"}, [], [], [], extra))
    assert "Procedure: THP (rechts)\nFemurcomponent: Femur X\nIncisie: Posterieur" in prompt
    assert "<peroperatieve_details>" not in prompt or "Incisie" not in prompt.split("<peroperatieve_details>")[1].split("</peroperatieve_details>")[0]


def test_snelle_notities_komen_in_een_eigen_blok():
    ingreep = thp_ingreep()
    procedures = [rij_van("H1", "THP", LINKS, "_3HeupTHP", ingreep["details"], notitie="moeilijke exposure"), rij_van("C1", "CTS", RECHTS, None, None, "standaard")]
    extra = brief.extra_rijen(procedures, ingreep)
    assert extra["notities"] == [{"naam": "THP", "zijde": "links", "tekst": "moeilijke exposure"}, {"naam": "CTS", "zijde": "rechts", "tekst": "standaard"}]
    blokken = brief.bouw_blokken(ingreep, None, procedures, [], ALGEMEEN, {"velden": THP_VELDEN, "cementen": CEMENTEN}, {"tekst": "s", "bron": "standaard"}, [], [], [], extra)
    tekst = next(b["tekst"] for b in blokken if b["sleutel"] == "notities")
    assert "THP (links): moeilijke exposure" in tekst and "CTS (rechts): standaard" in tekst
    assert "<snelle_notities>" in brief.bouw_prompt(blokken)


def test_zonder_extra_blijft_de_prompt_zoals_voorheen():
    ingreep = thp_ingreep()
    oud = brief.bouw_blokken(ingreep, None, [], [], ALGEMEEN, {"velden": THP_VELDEN, "cementen": CEMENTEN}, {"tekst": "s", "bron": "standaard"}, [], [], [])
    procedures = [rij_van("H1", "THP", LINKS, "_3HeupTHP", ingreep["details"])]
    nieuw = brief.bouw_blokken(ingreep, None, [], [], ALGEMEEN, {"velden": THP_VELDEN, "cementen": CEMENTEN}, {"tekst": "s", "bron": "standaard"}, [], [], [], brief.extra_rijen(procedures, ingreep))
    assert brief.bouw_prompt(oud) == brief.bouw_prompt(nieuw)
    assert "Procedure:" not in brief.bouw_prompt(nieuw).split("<heup_thp_details>")[1].split("</heup_thp_details>")[0]


def test_spiegel_procedure_key_is_de_procedure_waar_de_spiegel_van_komt():
    # 18173: hoofdprocedure A heeft geen formulier, het formulier (en dus de spiegel) komt van rij B: de vertaling gebruikt de velden van B.
    det = {"CD_NEUROLYSIS": True}
    ingreep = {"procedure_key": "A", "details": det, "detailformulier": "_3GenericDetailForm"}
    rijen = [
        {"procedure_key": "A", "procedure_name": "a", "lateraliteit": "7771000", "stralen": None, "detailformulier": None, "details": None, "notitie": None},
        {"procedure_key": "B", "procedure_name": "b", "lateraliteit": "7771000", "stralen": None, "detailformulier": "_3GenericDetailForm", "details": det, "notitie": None},
    ]
    assert brief.spiegel_procedure_key(rijen, ingreep) == "B"
    rijen[0].update(detailformulier="_3GenericDetailForm", details=det)  # de hoofdprocedure heeft hetzelfde formulier: die wint
    assert brief.spiegel_procedure_key(rijen, ingreep) == "A"
    assert brief.spiegel_procedure_key([], {**ingreep, "details": None}) == "A"  # geen spiegel: de hoofdprocedure
    assert brief.spiegel_procedure_key([], ingreep) == "A"  # oude ingreep zonder rijdetails: ook de hoofdprocedure
