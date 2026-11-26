"""Chat met je data: filters, aggregaties, scrubben, endpoints, Excel en isolatie per groep. Gemini en de database worden gemockt."""

import asyncio
import io
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app import chat, chat_api, chat_data, chat_embeddings, chat_excel, chat_logboek, groep, ingrepen, planning
from app.chat_data import ChatFilters
from app.config import settings
from app.main import app
from tests.test_planning import login

ARTSEN = [
    {"naam": "dr. Test", "email": "Dr.Test@azdelta.be", "actief": True},
    {"naam": "dr. Andere", "email": "andere@azdelta.be", "actief": True},
]
NAMEN = {"dr.test@azdelta.be": "dr. Test", "andere@azdelta.be": "dr. Andere"}
EMAILS = list(NAMEN)


def ctx(**kw):
    return chat.Context(groep="AZDelta", emails=EMAILS, namen=NAMEN, gebruiker="dr.test@azdelta.be", gebruiker_naam="Test",
                        domeinen=["Knie", "Heup", "Hand/Pols"], vandaag="2026-11-23", **kw)


# --- filters en SQL -------------------------------------------------------------------------------------------------------

def test_where_bevat_altijd_de_groepsfilter():
    where, params = chat_data.bouw_where(ChatFilters(), EMAILS)
    assert where == "g.arts_email = ANY(%(emails)s)" and params == {"emails": EMAILS}


def test_waarden_staan_nooit_in_de_sql_tekst():
    f = ChatFilters(van=date(2026, 1, 1), domeinen=["Knie'; DROP TABLE x;--"], comorbiditeit="50% _", procedure_keys=["K1"], arts_emails=["X@Y.be"])
    where, params = chat_data.bouw_where(f, EMAILS)
    assert "DROP" not in where and "2026" not in where and "K1" not in where
    assert params["arts"] == ["x@y.be"] and params["comorbiditeit"] == "%50\\% \\_%"


def test_revisie_nee_telt_ook_lege_waarden():
    where, _ = chat_data.bouw_where(ChatFilters(revisie=False, infectie=True), EMAILS)
    assert "g.revisie IS DISTINCT FROM 'true'" in where and "g.infectie = 'true'" in where


def test_aggregatie_enkel_uit_de_whitelist():
    sql, params = chat_data.bouw_aggregatie(ChatFilters(), EMAILS, "gemiddelde", "leeftijd", "domein")
    assert "GROUP BY 1" in sql and "avg(" in sql and params["emails"] == EMAILS
    assert "pr.procedure_name" in chat_data.bouw_aggregatie(ChatFilters(), EMAILS, "aantal", None, "procedure")[0]
    for slecht in (("rm -rf", None, None), ("aantal", None, "g.arts; DROP"), ("gemiddelde", "wachtwoord", None), ("gemiddelde", None, "domein")):
        with pytest.raises(ValueError):
            chat_data.bouw_aggregatie(ChatFilters(), EMAILS, *slecht)


def test_alle_queries_filteren_op_de_groep():
    for sql in (chat_data.LIJST_SQL.format(leeftijd="", heeft_brief="", from_sql=chat_data.FROM_SQL, procedures="", where="g.arts_email = ANY(%(emails)s)", limiet=1),
                chat_data.BRIEVEN_SQL, chat_embeddings.VECTOR_SQL.format(where="g.arts_email = ANY(%(emails)s)"),
                chat_embeddings.TREFWOORD_SQL.format(where="g.arts_email = ANY(%(emails)s)")):
        assert "ANY(%(emails)s)" in sql


def test_kies_artsen():
    assert chat_data.kies_artsen(NAMEN, ["Test"]) == (["dr.test@azdelta.be"], [])
    assert chat_data.kies_artsen(NAMEN, ["dr. andere", "nobody"]) == (["andere@azdelta.be"], ["nobody"])
    assert chat_data.kies_artsen(NAMEN, ["dr."]) == (EMAILS, [])  # meerdere treffers: allemaal


def test_maak_filters_valideert_voor_het_model():
    f = chat.maak_filters({"domeinen": ["knie"], "zijde": "Links", "leeftijd_min": 60.0, "artsen": ["Test"], "van": "2026-01-01"}, ctx())
    assert f.domeinen == ["Knie"] and f.lateraliteit == "Links" and f.leeftijd_min == 60 and f.arts_emails == ["dr.test@azdelta.be"]
    assert chat.maak_filters({"enkel_mijn_ingrepen": True}, ctx()).arts_emails == ["dr.test@azdelta.be"]
    for slecht in ({"domeinen": ["Oog"]}, {"artsen": ["Niemand"]}, {"van": "morgen"}, {"zijde": "Boven"}):
        with pytest.raises(chat.GereedschapsFout):
            chat.maak_filters(slecht, ctx())
    with pytest.raises(chat.GereedschapsFout):  # een admin of assistent is zelf geen arts
        chat.maak_filters({"enkel_mijn_ingrepen": True}, chat.Context(**{**ctx().__dict__, "gebruiker": "admin@x.be"}))


# --- scrubben ---------------------------------------------------------------------------------------------------------------

def test_scrub_haalt_patient_en_geboortedatum_weg():
    tekst = ("Patiënt 1234567890 (geb. 05/03/1950, ook 5-3-1950, 1950-03-05 en 5 maart 1950) werd op 12/11/2026 geopereerd. "
             "Rijksregister 50.03.05-123.45, mail jan@ziekenhuis.be, gewicht 80 kg.")
    schoon = chat_data.scrub(tekst, "1234567890", date(1950, 3, 5))
    for verboden in ("1234567890", "05/03/1950", "5-3-1950", "1950-03-05", "maart 1950", "jan@", "123.45"):
        assert verboden not in schoon
    assert "12/11/2026" in schoon and "80 kg" in schoon  # de datum van de ingreep blijft


def test_scrub_vraag_verwijdert_nummers():
    assert "0123456789" not in chat.scrub_vraag("wat gebeurde er bij patient 0123456789?")


# --- gereedschappen ---------------------------------------------------------------------------------------------------------

def test_gereedschap_aggregeer_geeft_bron_met_aantal(monkeypatch):
    asyncio.run(_test_gereedschap_aggregeer_geeft_bron_met_aantal(monkeypatch))


async def _test_gereedschap_aggregeer_geeft_bron_met_aantal(monkeypatch):
    gezien = {}

    async def aggregeer(f, emails, namen, metriek, variabele, groepeer_per):
        gezien["args"] = (f, emails, metriek, variabele, groepeer_per)
        return {"totaal_ingrepen_in_cohort": 12, "rijen": [{"groep": None, "aantal_ingrepen": 12}]}

    monkeypatch.setattr(chat_data, "aggregeer", aggregeer)
    resultaat, bron = await chat.voer_uit("tel_en_aggregeer", {"metriek": "aantal", "filters": {"domeinen": ["Knie"], "van": "2026-01-01"}}, ctx())
    assert resultaat["totaal_ingrepen_in_cohort"] == 12 and bron["aantal"] == 12
    assert bron["regels"] == ["Periode: 2026-01-01 t.e.m. …", "Domein: Knie"]
    assert gezien["args"][1] == EMAILS  # de groep gaat altijd mee


def test_onbekende_metriek_is_een_fout_voor_het_model():
    asyncio.run(_test_onbekende_metriek_is_een_fout_voor_het_model())


async def _test_onbekende_metriek_is_een_fout_voor_het_model():
    with pytest.raises(chat.GereedschapsFout):
        await chat.voer_uit("tel_en_aggregeer", {"metriek": "gemiddelde"}, ctx())  # variabele ontbreekt


# --- API ------------------------------------------------------------------------------------------------------------------

def fake_api(monkeypatch, admin=False, demo=False):
    async def artsen(ortho_group):
        return ARTSEN

    async def is_assistent(ortho_group, email, vandaag):
        return False

    async def domeinen(emails):
        return ["Knie"]

    async def aantal(email):
        return 0

    monkeypatch.setattr(ingrepen, "artsen", artsen)
    monkeypatch.setattr(ingrepen, "is_assistent", is_assistent)
    monkeypatch.setattr(chat_data, "domeinen", domeinen)
    monkeypatch.setattr(chat_logboek, "vragen_laatste_dag", aantal)
    monkeypatch.setattr(planning, "vandaag", lambda: date(2026, 11, 23))
    monkeypatch.setattr(settings, "admin_emails", frozenset({"dr.test@azdelta.be"}) if admin else frozenset())
    monkeypatch.setattr(settings, "demo_mode", demo)


def test_zonder_sessie_401():
    client = TestClient(app)
    assert client.post("/api/chat/vraag", json={"vraag": "hoi"}).status_code == 401
    assert client.get("/api/chat/logboek").status_code == 401
    assert client.post("/api/chat/excel", json={"filters": {}}).status_code == 401


def test_buiten_de_groep_403(monkeypatch):
    fake_api(monkeypatch)

    async def artsen(ortho_group):
        return [{"naam": "dr. Andere", "email": "andere@azdelta.be", "actief": True}]

    monkeypatch.setattr(ingrepen, "artsen", artsen)
    client = login(monkeypatch)
    assert client.post("/api/chat/vraag", json={"vraag": "hoi"}).status_code == 403
    assert client.post("/api/chat/excel", json={"filters": {}}).status_code == 403


def test_in_de_demo_404(monkeypatch):
    fake_api(monkeypatch)
    client = login(monkeypatch)
    monkeypatch.setattr(settings, "demo_mode", True)
    assert client.post("/api/chat/vraag", json={"vraag": "hoi"}).status_code == 404
    assert client.post("/api/chat/excel", json={"filters": {}}).status_code == 404
    assert client.get("/api/chat/logboek").status_code == 404


def test_vraag_stroomt_en_logt_de_gescrubde_vraag(monkeypatch):
    fake_api(monkeypatch)
    gelogd = {}
    gezien = {}

    async def beantwoord(c, geschiedenis, vraag, cohort, verloop):
        gezien["vraag"], gezien["geschiedenis"], gezien["emails"] = vraag, geschiedenis, c.emails
        verloop.antwoord = "Er waren 12 ingrepen."
        verloop.bronnen.append({"naam": "tel_en_aggregeer", "regels": ["Domein: Knie"], "aantal": 12, "filters": {}})
        yield {"type": "status", "tekst": "Cijfers berekenen…"}
        yield {"type": "tekst", "delta": "Er waren 12 ingrepen."}

    async def schrijf(groep_, email, vraag, antwoord, gereedschappen, model, duur, tin, tuit, fout):
        gelogd.update(groep=groep_, email=email, vraag=vraag, antwoord=antwoord, gereedschappen=gereedschappen, fout=fout)
        return 41

    monkeypatch.setattr(chat, "beantwoord", beantwoord)
    monkeypatch.setattr(chat_logboek, "schrijf", schrijf)
    r = login(monkeypatch).post("/api/chat/vraag", json={"vraag": "Hoeveel knieën bij patiënt 0123456789?", "geschiedenis": [{"rol": "gebruiker", "tekst": "hoi"}]})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/x-ndjson")
    events = [json.loads(regel) for regel in r.text.splitlines()]
    assert [e["type"] for e in events] == ["status", "tekst", "klaar"] and events[-1]["id"] == 41
    assert "0123456789" not in gezien["vraag"] and "0123456789" not in gelogd["vraag"]
    assert gezien["emails"] == EMAILS
    assert gelogd["groep"] == "AZDelta" and gelogd["email"] == "dr.test@azdelta.be" and gelogd["gereedschappen"][0]["aantal"] == 12 and gelogd["fout"] is None


def test_dagelijkse_limiet(monkeypatch):
    fake_api(monkeypatch)

    async def aantal(email):
        return chat_api.MAX_VRAGEN_PER_DAG

    monkeypatch.setattr(chat_logboek, "vragen_laatste_dag", aantal)
    assert login(monkeypatch).post("/api/chat/vraag", json={"vraag": "hoi"}).status_code == 429


def test_vraag_zonder_gemini_geeft_een_foutgebeurtenis(monkeypatch):
    fake_api(monkeypatch)

    async def schrijf(*args):
        return None

    monkeypatch.setattr(chat_logboek, "schrijf", schrijf)
    r = login(monkeypatch).post("/api/chat/vraag", json={"vraag": "hoi"})  # GEMINI_API_KEY is leeg in de tests
    events = [json.loads(regel) for regel in r.text.splitlines()]
    assert events[0]["type"] == "fout"


def test_excel_bevat_de_rijen_zonder_patientnummer(monkeypatch):
    fake_api(monkeypatch)
    gezien = {}
    rij = {"ingreep_id": 7, "date_procedure": date(2026, 10, 1), "arts": "dr. Test", "domein": "Knie", "procedures": "=HYPERLINK(\"http://x\")", "lateraliteit": "Links",
           "verblijf": "Ambulant", "campus_naam": "A", "geslacht": "man", "leeftijd": 60, "gewicht": 80, "lengte": 180, "bmi": 24.7, "asa_klasse": "ASA klasse II",
           "revisie": "nee", "infectie": "nee", "comorbiditeiten": "diabetes", "heeft_brief": "ja"}

    async def excel_rijen(f, emails, namen, met_brief, met_patientnummer):
        gezien["args"] = (f, emails, met_brief, met_patientnummer)
        return [rij]

    monkeypatch.setattr(chat_data, "excel_rijen", excel_rijen)
    r = login(monkeypatch).post("/api/chat/excel", json={"naam": "Mijn knieën", "filters": {"domeinen": ["Knie"]}})
    assert r.status_code == 200
    assert r.headers["content-disposition"].startswith('attachment; filename="reporth_Mijn_knie_n_')
    assert gezien["args"][1] == EMAILS and gezien["args"][2:] == (False, False)
    wb = load_workbook(io.BytesIO(r.content))
    blad = wb["Cohort"]
    assert [c.value for c in blad[1]][:3] == ["Ingreepnummer", "Datum", "Arts"] and "Patiëntnummer" not in [c.value for c in blad[1]]
    assert blad["E2"].data_type == "s" and blad["E2"].value.startswith("=")  # nooit een formule
    assert wb["Filters"]["B1"].value == "Mijn knieën" and wb["Filters"]["B4"].value == 1


def test_excel_met_patientnummer_en_brief_kolommen():
    inhoud = chat_excel.maak_xlsx([{"ingreep_id": 1, "patient_id": "P1", "aibrief": "tekst\x07"}], [], "x", True, True, "AZDelta")
    kop = [c.value for c in load_workbook(io.BytesIO(inhoud))["Cohort"][1]]
    assert kop[1] == "Patiëntnummer" and kop[-1] == "AI-brief"


def test_logboek_enkel_voor_admins(monkeypatch):
    fake_api(monkeypatch, admin=False)
    client = login(monkeypatch)
    assert client.get("/api/chat/logboek").status_code == 403
    assert client.get("/api/chat/index").status_code == 403
    assert client.post("/api/chat/indexeer").status_code == 403


def test_logboek_admin(monkeypatch):
    fake_api(monkeypatch, admin=True)
    gezien = {}

    async def lijst(groep_, gebruiker, van, tot, fouten, beoordeling, q, pagina):
        gezien["args"] = (groep_, gebruiker, van, tot, fouten, beoordeling, q, pagina)
        return {"samenvatting": {"vragen": 1}, "rijen": [{"id": 1, "vraag": "hoi"}], "per_pagina": 50}

    async def gebruikers(groep_):
        return ["dr.test@azdelta.be"]

    monkeypatch.setattr(chat_logboek, "lijst", lijst)
    monkeypatch.setattr(chat_logboek, "gebruikers", gebruikers)
    r = login(monkeypatch).get("/api/chat/logboek?gebruiker=a@b.be&fouten=true&beoordeling=-1&van=2026-01-01&pagina=2&q=knie")
    assert r.status_code == 200 and r.json()["rijen"][0]["vraag"] == "hoi"
    assert gezien["args"] == ("AZDelta", "a@b.be", date(2026, 1, 1), None, True, -1, "knie", 2)


def test_logboekfilter_altijd_op_de_groep():
    where, params = chat_logboek.bouw_filter("MM", None, None, None, False, None, None)
    assert where == "ortho_group = %(groep)s" and params == {"groep": "MM"}


def test_beoordeling_enkel_eigen_vraag(monkeypatch):
    fake_api(monkeypatch)

    async def beoordeel(id_, email, waarde):
        return id_ == 5 and email == "dr.test@azdelta.be" and waarde == -1

    monkeypatch.setattr(chat_logboek, "beoordeel", beoordeel)
    client = login(monkeypatch)
    assert client.post("/api/chat/beoordeling", json={"id": 5, "waarde": -1}).status_code == 200
    assert client.post("/api/chat/beoordeling", json={"id": 6, "waarde": -1}).status_code == 404
    assert client.post("/api/chat/beoordeling", json={"id": 5, "waarde": 3}).status_code == 422


# --- embeddings -----------------------------------------------------------------------------------------------------------

def test_zoek_valt_terug_op_trefwoord_zonder_embedding(monkeypatch):
    asyncio.run(_test_zoek_valt_terug_op_trefwoord_zonder_embedding(monkeypatch))


async def _test_zoek_valt_terug_op_trefwoord_zonder_embedding(monkeypatch):
    gezien = []

    async def alle(sql, params):
        gezien.append((sql, params))
        return [{"ingreep_id": 9, "score": 0.5}] if "ts_rank" in sql else []

    async def lees(ids, emails, namen, max_tekens=0):
        return [{"ingreep_id": i, "datum": "2026-01-01", "procedures": "TKP", "brief": "tekst"} for i in ids]

    monkeypatch.setattr(chat_embeddings, "_alle", alle)
    monkeypatch.setattr(chat_embeddings, "lees_brieven", lees)
    r = await chat_embeddings.zoek("infectie na prothese", ChatFilters(), EMAILS, NAMEN)  # geen Gemini-sleutel: embedden mislukt
    assert r["modus"] == "trefwoord" and r["brieven"][0]["ingreep_id"] == 9 and "opmerking" in r
    assert gezien[-1][1]["q"] == "infectie or prothese" and gezien[-1][1]["emails"] == EMAILS  # korte woorden vallen weg


def test_document_tekst_scrubt_en_start_met_domein():
    tekst = chat_embeddings.document_tekst("Geboren op 05/03/1950, nr 1234567890.", "Knie", "TKP", "1234567890", __import__("datetime").datetime(1950, 3, 5))
    assert tekst.startswith("Domein: Knie. Procedures: TKP.") and "1950" not in tekst and "1234567890" not in tekst


# --- bereik van een admin ----------------------------------------------------------------------------------------------------

def test_vaste_arts_gaat_voor_op_wat_het_model_vraagt():
    c = chat.Context(**{**ctx().__dict__, "vast_arts": "andere@azdelta.be"})
    for args in ({}, {"artsen": ["Test"]}, {"enkel_mijn_ingrepen": True}):
        assert chat.maak_filters(args, c).arts_emails == ["andere@azdelta.be"]
    assert "dr. Andere" in chat.systeemprompt(c, None) and "hele groep" in chat.systeemprompt(c, None)
    assert "één arts" not in chat.systeemprompt(ctx(), None)


def test_opties_enkel_artsenlijst_voor_admins(monkeypatch):
    fake_api(monkeypatch, admin=False)
    assert login(monkeypatch).get("/api/chat/opties").json() == {"admin": False, "artsen": []}
    fake_api(monkeypatch, admin=True)
    r = login(monkeypatch).get("/api/chat/opties").json()
    assert r["admin"] is True and [a["naam"] for a in r["artsen"]] == ["dr. Andere", "dr. Test"]


def test_arts_kiezen_enkel_voor_admins_en_binnen_de_groep(monkeypatch):
    gezien = {}

    async def beantwoord(c, geschiedenis, vraag, cohort, verloop):
        gezien["vast"] = c.vast_arts
        yield {"type": "tekst", "delta": "ok"}

    async def schrijf(*args):
        return None

    monkeypatch.setattr(chat, "beantwoord", beantwoord)
    monkeypatch.setattr(chat_logboek, "schrijf", schrijf)
    fake_api(monkeypatch, admin=False)
    assert login(monkeypatch).post("/api/chat/vraag", json={"vraag": "hoi", "arts": "andere@azdelta.be"}).status_code == 403
    fake_api(monkeypatch, admin=True)
    client = login(monkeypatch)
    assert client.post("/api/chat/vraag", json={"vraag": "hoi", "arts": "vreemd@elders.be"}).status_code == 422  # niet van de groep
    assert client.post("/api/chat/vraag", json={"vraag": "hoi", "arts": "Andere@azdelta.be"}).status_code == 200
    assert gezien["vast"] == "andere@azdelta.be"
    assert client.post("/api/chat/vraag", json={"vraag": "hoi"}).status_code == 200 and gezien["vast"] is None


def test_ruim_op_verwijdert_enkel_embeddings_zonder_ingreep():
    assert "DELETE FROM procedures_production.brief_embeddings" in chat_embeddings.WEZEN_SQL
    assert "NOT EXISTS" in chat_embeddings.WEZEN_SQL and "procedures_production.ingrepen" in chat_embeddings.WEZEN_SQL
