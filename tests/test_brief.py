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
    rijen = p.detail_rijen("_3KnieTKP", details, THPTKP, CEMENTEN)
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
    rijen = p.detail_rijen("_3KnieTKP", details, THPTKP, CEMENTEN)
    assert [(r["veld"], r["status"]) for r in rijen] == [("CD_IMPLANT", p.ONVERTAALD), ("CD_NIEUW", p.ONVERTAALD)]
    assert rijen[1]["label"] == "CD_NIEUW"  # het model krijgt de technische naam: zichtbaar als onvertaald


def test_ander_detailformulier_geeft_niets():
    assert p.detail_rijen("_3HeupTHP", {"_3HeupTHP_CD_X": "1"}, THPTKP, CEMENTEN) == []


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
        ("_3KnieTKP_CA_VREEMD", "", p.GENEGEERD),  # niet in de keuzelijsten: gaat niet naar het model
    ]
    assert "VREEMD" not in p.regels(rijen)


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
    assert "postoperatieve_instructies" not in prompt and "voorbeeldbrieven" not in prompt  # leeg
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


def test_waarschuwingen_tellen_onvertaalde_velden():
    ingreep = sample_ingreep(details={"_3KnieTKP_CD_IMPLANT": "fout", "_3KnieTKP_CA_VREEMD": "x"})
    blokken = brief.bouw_blokken(ingreep, None, [], [], ALGEMEEN, {"velden": THPTKP, "cementen": CEMENTEN}, {"tekst": "s", "bron": "standaard"}, [], [], [])
    w = brief.waarschuwingen_van(ingreep, blokken, contentful_fout=False, referenties=[])
    assert any(t.startswith("1 veld(en) zijn niet vertaald") for t in w)
    assert any(t.startswith("1 veld(en) hebben een waarde maar gaan niet") for t in w)
    assert any("geen medische referentiebrieven" in t for t in w)
    assert "Genereren is uitgeschakeld" in " ".join(brief.waarschuwingen_van(ingreep, blokken, True, []))


def test_waarschuwing_voor_detailformulier_dat_nog_niet_bestaat():
    ingreep = sample_ingreep(detailformulier="_3HeupTHP")
    assert any("_3HeupTHP" in t for t in brief.waarschuwingen_van(ingreep, [], False, [BRIEVEN[0]]))


# --- API ---

URL = "/api/brief/7"


def fake_api(monkeypatch, ingreep=None, kan_genereren=True):
    async def artsen(groep):
        return ARTSEN

    async def is_assistent(groep, email, vandaag):
        return False

    async def haal(ingreep_id):
        return ingreep if ingreep is not None else sample_ingreep()

    async def voorbereiden(i):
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


def test_ingreep_van_andere_arts_404_op_alle_briefendpoints(monkeypatch):
    fake_api(monkeypatch, ingreep=sample_ingreep(arts_email="andere@azdelta.be"))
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
