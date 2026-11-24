from datetime import date

from fastapi.testclient import TestClient

from app import planning, tarificatie
from app.main import app
from tests.test_planning import ARTSEN, login

URL = "/api/tarificatie/nieuw/P1/abcdef123456"
VANDAAG = date(2026, 10, 24)

PLAN = {
    "patient_id": "P1",
    "planning_hash": "abcdef123456",
    "datum": "2026-10-23",
    "campus_code": "1100",
    "opname_id": "204798102",
    "ambulant_gehospitaliseerd": "Gehospitaliseerd",
    "arts_email": "dr.test@azdelta.be",
    "domein": "Heup",
    "lateraliteit": "7771000",
    "beschrijving": " Artroscopie knie ",
    "procedure_keys": ["39137000 _VOET", " 66339000_A0", "39137000_VOET", 5],
    "geslacht": "man",
    "geboortedatum": date(1970, 10, 24),
}
CAMPUSSEN = [{"campus_code": "1100", "campus_naam": "AZ Delta Brugsesteenweg", "ziekenhuis": "AZ Delta"}]
ASSISTENTEN = [{"internnummer": "42", "naam": "dr. Assistent"}]


def fake_db(monkeypatch, plan=PLAN):
    calls = {}

    async def artsen(ortho_group):
        return ARTSEN

    async def geplande_ingreep(ortho_group, patient_id, van):
        calls["plan"] = (ortho_group, patient_id, van)
        return plan

    async def campussen(ortho_group):
        return CAMPUSSEN

    async def assistenten(ortho_group, datum):
        calls["assistenten"] = (ortho_group, datum)
        return ASSISTENTEN

    monkeypatch.setattr(planning, "artsen", artsen)
    monkeypatch.setattr(planning, "vandaag", lambda: VANDAAG)
    monkeypatch.setattr(tarificatie, "geplande_ingreep", geplande_ingreep)
    monkeypatch.setattr(tarificatie, "campussen", campussen)
    monkeypatch.setattr(tarificatie, "assistenten", assistenten)

    async def voorgesteld(groep, beschrijving, arts_email, domein, k):
        calls["voorstel"] = (groep, beschrijving, arts_email, domein, k)
        return [{"procedure_key": "39137000_VOET"}, {"procedure_key": "66339000_A0"}]

    from app import procedures

    monkeypatch.setattr(procedures, "voorgestelde_procedures", voorgesteld)
    return calls


def test_zonder_sessie_401():
    r = TestClient(app, follow_redirects=False).get(URL)
    assert r.status_code == 401


def test_voorinvulling_en_opties(monkeypatch):
    calls = fake_db(monkeypatch)
    r = login(monkeypatch).get(URL)
    assert r.status_code == 200
    data = r.json()
    assert data["voorinvulling"] == {
        "datum": "2026-10-23",
        "campus_code": "1100",
        "opname_id": "204798102",
        "ambulant_gehospitaliseerd": "Gehospitaliseerd",
        "arts_email": "dr.test@azdelta.be",
        "regio": "Heup",
        "lateraliteit": "7771000",
        "beschrijving": "Artroscopie knie",
        "assistent": None,  # een arts krijgt nooit een assistent voorgesteld
    }
    assert data["patient"]["geslacht"] == "man" and data["patient"]["geboortedatum"] == "1970-10-24"
    assert data["patient"]["comorbiditeit"] == {"codes": [], "andere": None}
    assert {"code": "260413007", "label": "geen"} in data["opties"]["comorbiditeiten"]
    # Voorgestelde procedures uit de lookup: op groep (isolatie), beschrijving, arts en domein van de planning.
    assert calls["voorstel"] == ("AZDelta", " Artroscopie knie ", "dr.test@azdelta.be", "Heup", 10)
    assert [p["procedure_key"] for p in data["gematchte_procedures"]] == ["39137000_VOET", "66339000_A0"]
    assert data["opties"]["campussen"] == CAMPUSSEN
    assert data["opties"]["assistenten"] == ASSISTENTEN
    assert data["opties"]["regios"] == tarificatie.LICHAAMSREGIOS
    # Isolatie: query filtert op de groep, en enkel recente planningen (30 dagen).
    assert calls["plan"] == ("AZDelta", "P1", date(2026, 9, 24))
    # Assistenten worden gefilterd op de datum van de ingreep, niet op vandaag.
    assert calls["assistenten"] == ("AZDelta", date(2026, 10, 23))


def test_onbekende_of_andere_groep_404(monkeypatch):
    fake_db(monkeypatch, plan=None)
    assert login(monkeypatch).get(URL).status_code == 404


def test_arts_buiten_groep_404(monkeypatch):
    fake_db(monkeypatch, plan={**PLAN, "arts_email": "vreemd@ander.be"})
    assert login(monkeypatch).get(URL).status_code == 404


def test_planning_zonder_arts_opent_en_voorinvulling_is_leeg(monkeypatch):
    fake_db(monkeypatch, plan={**PLAN, "arts_email": None})  # nieuwe ingreep uit Zoek patiënt: de arts kiest in het formulier
    r = login(monkeypatch).get(URL)
    assert r.status_code == 200 and r.json()["voorinvulling"]["arts_email"] is None


def test_gewijzigde_planning_409(monkeypatch):
    fake_db(monkeypatch, plan={**PLAN, "planning_hash": "000000000000"})
    assert login(monkeypatch).get(URL).status_code == 409


def test_ongeldige_hash_404(monkeypatch):
    fake_db(monkeypatch)
    assert login(monkeypatch).get("/api/tarificatie/nieuw/P1/zzz").status_code == 404


def test_db_onbereikbaar_503(monkeypatch):
    fake_db(monkeypatch)

    async def stuk(*a):
        raise ConnectionError

    monkeypatch.setattr(tarificatie, "campussen", stuk)
    assert login(monkeypatch).get(URL).status_code == 503


def test_ongeldige_waarden_blijven_leeg():
    plan = {**PLAN, "domein": "Domein nog onbekend", "ambulant_gehospitaliseerd": "F", "lateraliteit": "x", "campus_code": "9999", "opname_id": "", "beschrijving": "  "}
    v = tarificatie.voorinvulling(plan, {"1100"})
    assert v["regio"] is None
    assert v["ambulant_gehospitaliseerd"] is None
    assert v["lateraliteit"] is None
    assert v["campus_code"] is None
    assert v["opname_id"] is None
    assert v["beschrijving"] is None


def test_code_parts_en_naam():
    from app import procedures

    assert procedures.code_parts("285250-285261") == ["285250", "285261"]
    assert procedures.code_parts("28.52.50") == ["285250"]
    tekst = "Procedure: Carpale tunnel\n release\nDomein: Hand/Pols\nOmschrijving: x"
    assert procedures.procedure_naam(tekst) == "Carpale tunnel release"
    assert procedures.procedure_naam(None) is None


def test_populariteit_en_fusie():
    from app import procedures

    assert [procedures.popularity(f) for f in (None, 0, 1, 9, 10, 99, 100, 800)] == [0, 0, 1, 2, 3, 4, 5, 5]
    scores = procedures.fuseer([["a", "b"], ["b", "c"]])
    assert max(scores, key=scores.get) == "b"  # in beide lijsten


def test_api_procedures_valideert_domein_en_geeft_door(monkeypatch):
    from app import procedures

    gezien = []

    async def zoek(q, domein, k, sorteer, voorkeur=None):
        gezien.append((q, domein, k, sorteer, voorkeur))
        return {"totaal": 0, "resultaten": [], "waarschuwingen": []}

    monkeypatch.setattr(procedures, "zoek", zoek)
    c = login(monkeypatch)
    assert TestClient(app).get("/api/procedures").status_code == 401
    assert c.get("/api/procedures?domein=Onzin").status_code == 422  # whitelist
    assert c.get("/api/procedures?q=knie&domein=Knie&k=5").status_code == 200
    assert c.get("/api/procedures").status_code == 200
    assert c.get("/api/procedures?sorteer=onzin").status_code == 422  # whitelist
    assert c.get("/api/procedures?q=a&sorteer=populariteit").status_code == 200
    assert c.get("/api/procedures?q=thp&voorkeur=Onzin").status_code == 422  # whitelist
    assert c.get("/api/procedures?q=thp&voorkeur=Heup").status_code == 200  # zachte voorkeur, geen filter
    assert gezien == [("knie", "Knie", 5, "fit", None), ("", None, 10, "fit", None), ("a", None, 10, "populariteit", None), ("thp", None, 10, "fit", "Heup")]


def test_api_procedures_zonder_database_503(monkeypatch):
    assert login(monkeypatch).get("/api/procedures?q=knie").status_code == 503


def test_orden_op_fit_of_populariteit():
    from app import procedures

    rij = [("a", []), ("b", []), ("c", [])]
    details = {"a": {"frequentie": 2.0}, "b": {"frequentie": None}, "c": {"frequentie": 50.0}}
    assert [s for s, _ in procedures.orden(rij, details, "fit", 2)] == ["a", "b"]
    assert [s for s, _ in procedures.orden(rij, details, "populariteit", 2)] == ["c", "a"]


def test_codes_splitst_en_negeert_rommel():
    from app import procedures

    assert procedures.codes("288945|288960") == ["288945", "288960"]
    assert procedures.codes("469125") == ["469125"]
    assert procedures.codes("true") == []  # bestaande rommel in de data
    assert procedures.codes(None) == [] and procedures.codes("") == []


def test_api_catalogus(monkeypatch):
    from app import procedures

    async def catalogus():
        return {"procedures": [{"procedure_key": "X"}], "nomenclatuur": {}}

    monkeypatch.setattr(procedures, "catalogus", catalogus)
    assert TestClient(app).get("/api/procedures/catalogus").status_code == 401
    r = login(monkeypatch).get("/api/procedures/catalogus")
    assert r.status_code == 200 and r.json()["procedures"][0]["procedure_key"] == "X"
    assert r.headers["cache-control"] == "private, max-age=3600"


def test_api_catalogus_zonder_database_503(monkeypatch):
    assert login(monkeypatch).get("/api/procedures/catalogus").status_code == 503


from app import procedures  # noqa: E402


def paar(a, h, label="Omschrijving", n="N 1", **extra):
    return {"riziv_ambulant": a, "riziv_gehospitaliseerd": h, "label_short_nl": label, "label_short_nl_gehospitaliseerd": None,
            "waarde": n, "waarde_gehospitaliseerd": None, "categorie": "Gips", "domein": "", "zeldzaam": False, **extra}


def test_varianten_geven_beide_codes_met_partner():
    (a, ia), (h, ih) = procedures.varianten(paar("469114", "469125", "Radioscopie", "N 55"))
    assert (a, ia["verblijf"], ia["partner"], ia["n_waarde"]) == ("469114", "ambulant", "469125", "N 55")
    assert (h, ih["verblijf"], ih["partner"], ih["label"], ih["n_waarde"]) == ("469125", "gehospitaliseerd", "469114", "Radioscopie", "N 55")


def test_varianten_gebruiken_gehospitaliseerde_waarden_als_ze_bestaan():
    (_, _), (_, ih) = procedures.varianten(paar("1", "2", label_short_nl_gehospitaliseerd="Andere", waarde_gehospitaliseerd="N 9"))
    assert (ih["label"], ih["n_waarde"]) == ("Andere", "N 9")


def test_keuzelijsten_splitsen_radioscopie_en_gips():
    rijen = [
        paar("469114", "469125", "Radioscopie", "N 55", categorie="Radioscopie"),
        paar("297150", "297161", "° Van onderarm", "N 50", domein="Hand/Pols, Traumato", zeldzaam=True),
    ]
    radioscopie, gips = procedures.keuzelijsten(rijen)
    assert [(r["nc_main"], r["verblijf"]) for r in radioscopie] == [("469114", "ambulant"), ("469125", "gehospitaliseerd")]
    assert [g["nc_main"] for g in gips] == ["297150", "297161"]
    assert gips[0]["beschrijving"] == "Van onderarm"  # zonder "° "
    assert gips[0]["domeinen"] == ["Hand/Pols", "Traumato"] and gips[0]["zeldzaam"] is True


# --- Tarificatie berekenen (app/tarificatie_codes.py) ---

def code(label, n, verblijf, partner=None):
    return {"label": label, "n_waarde": n, "verblijf": verblijf, "partner": partner}


NOMENCLATUUR = {
    "A1": code("Hoofd A", "N 100", "ambulant"),
    "H1": code("Hoofd H", "N 120", "gehospitaliseerd"),
    "A2": code("Tweede A", "K 400", "ambulant"),
    "RA": code("Radioscopie A", "N 55", "ambulant", "RH"),
    "RH": code("Radioscopie H", "N 55", "gehospitaliseerd", "RA"),
    "GA": code("Gips A", "N 20", "ambulant"),  # geen partner
}


def proc(key, a=None, h=None, extra=(), beeld=(), gips=(), stralen=False, infiltratie=False):
    return {
        "procedure_key": key, "procedure_name": key.title(), "nc_main_a": a, "nc_main_h": h,
        "nc_extra": list(extra), "nc_beeldvorming": list(beeld), "nc_gips": list(gips), "verschillende_stralen": stralen,
        "infiltratie": infiltratie,
    }


def bereken(gekozen, keuzes, verblijf="ambulant"):
    from app import tarificatie_codes

    return tarificatie_codes.voorstel(gekozen, keuzes, verblijf, NOMENCLATUUR)


def test_hoofdcode_per_zijde_en_extra_een_keer():
    r = bereken([proc("p", a="A1", h="H1", extra=["RA"])], {"p": [("Links", None), ("Rechts", None)]})
    assert [(x["code"], x["zijde"], x["straal"]) for x in r["rijen"]] == [("A1", "Links", None), ("A1", "Rechts", None), ("RA", None, None)]


def test_hoofdcode_per_straal():
    r = bereken([proc("p", a="A1", stralen=True)], {"p": [("Rechts", 4), ("Links", 3), ("Links", 5)]})
    assert [(x["zijde"], x["straal"]) for x in r["rijen"]] == [("Links", 3), ("Links", 5), ("Rechts", 4)]
    assert len({x["id"] for x in r["rijen"]}) == 3  # stabiele, unieke id's voor de afwijkingen in de frontend


def test_lateraliteit_niet_van_toepassing_geeft_geen_zijde():
    r = bereken([proc("p", a="A1")], {"p": [("Geen", None)]})
    assert r["rijen"][0]["zijde"] is None


def test_partnercode_bij_ander_verblijf_en_weglaten_zonder_partner():
    p = proc("p", a="A1", h="H1", extra=["RA"], gips=["GA"])
    r = bereken([p], {"p": [("Links", None)]}, verblijf="gehospitaliseerd")
    assert [x["code"] for x in r["rijen"]] == ["H1", "RH"]
    assert r["aangepast"] == ["RA → RH"]
    assert r["weggelaten"] == ["GA (gips): geen variant voor gehospitaliseerd"]


def test_gedeelde_extra_codes_komen_een_keer_voor():
    r = bereken([proc("p", a="A1", extra=["RA"]), proc("q", a="A2", beeld=["RA"])], {"p": [("Links", None)], "q": [("Links", None)]})
    assert [x["code"] for x in r["rijen"]].count("RA") == 1


def test_infiltratie_een_keer_per_ingreep_zonder_nomenclatuur():
    r = bereken([proc("p", a="A1", infiltratie=True), proc("q", a="A2", infiltratie=True)], {"p": [("Links", None), ("Rechts", None)], "q": [("Links", None)]})
    infiltraties = [x for x in r["rijen"] if x["code"] == "1021"]
    assert len(infiltraties) == 1
    assert (infiltraties[0]["soort"], infiltraties[0]["label"], infiltraties[0]["n_waarde"]) == ("Infiltratie", "Infiltratie", None)


def test_geen_infiltratie_zonder_vlag():
    r = bereken([proc("p", a="A1")], {"p": [("Links", None)]})
    assert all(x["code"] != "1021" for x in r["rijen"])


def test_opgeslagen_infiltratie_krijgt_soort_en_omschrijving():
    from app import tarificatie

    rijen = tarificatie.opgeslagen_codes(
        [{"nomenclatuur": "1021", "lateraliteit": None, "straal": None, "label_short_nl": None, "n_waarde": None}], [], {}
    )
    assert (rijen[0]["soort"], rijen[0]["label"]) == ("Infiltratie", "Infiltratie")


def test_geen_hoofdcode_voor_verblijf_wordt_gemeld():
    r = bereken([proc("p", a="A1")], {"p": [("Links", None)]}, verblijf="gehospitaliseerd")
    assert r["rijen"] == [] and r["weggelaten"] == ["P: geen RIZIV-code voor gehospitaliseerd"]
    assert r["ingreep_procedure_key"] == "p"


def test_ingreep_procedure_key_hoogste_getal_k_telt_mee():
    from app import tarificatie_codes as tc

    assert [tc.n_getal(x) for x in ("N 588", "N588", "K 35", "K400", None, "")] == [588, 588, 35, 400, 0, 0]
    gekozen = [proc("p", a="A1"), proc("q", a="A2")]  # N 100 tegen K 400: K400 > N100
    assert tc.ingreep_procedure_key(gekozen, "ambulant", NOMENCLATUUR) == "q"
    assert tc.ingreep_procedure_key([], "ambulant", NOMENCLATUUR) is None


BEREKEN = "/api/tarificatie/berekenen"


def verzoek(**kw):
    body = {
        "ambulant_gehospitaliseerd": "Ambulant",
        "procedures": [{"procedure_key": "p", "selecties": [{"zijde": "Links", "straal": None}]}],
    }
    return {**body, **kw}


def fake_laad(monkeypatch, stralen=False):
    from app import tarificatie_codes

    async def laad(keys):
        if "onbekend" in keys:
            raise tarificatie_codes.OnbekendeProcedure
        return [proc(k, a="A1", stralen=stralen) for k in keys], NOMENCLATUUR

    monkeypatch.setattr(tarificatie_codes, "laad", laad)


def test_berekenen_zonder_sessie_401():
    assert TestClient(app).post(BEREKEN, json=verzoek()).status_code == 401


def test_berekenen_geeft_voorstel(monkeypatch):
    fake_laad(monkeypatch)
    r = login(monkeypatch).post(BEREKEN, json=verzoek())
    assert r.status_code == 200
    assert [x["code"] for x in r.json()["rijen"]] == ["A1"] and r.json()["ingreep_procedure_key"] == "p"


def test_berekenen_valideert_invoer(monkeypatch):
    fake_laad(monkeypatch)
    c = login(monkeypatch)
    sel = lambda **s: [{"procedure_key": "p", "selecties": [s]}]  # noqa: E731
    assert c.post(BEREKEN, json=verzoek(ambulant_gehospitaliseerd="F")).status_code == 422
    assert c.post(BEREKEN, json=verzoek(procedures=[])).status_code == 422
    assert c.post(BEREKEN, json=verzoek(procedures=sel(zijde="Boven", straal=None))).status_code == 422
    assert c.post(BEREKEN, json=verzoek(procedures=sel(zijde="Links", straal=6))).status_code == 422
    assert c.post(BEREKEN, json=verzoek(procedures=sel(zijde="Links", straal=2))).status_code == 422  # procedure kent geen stralen
    assert c.post(BEREKEN, json=verzoek(procedures=sel(zijde="Links", straal=None) + sel(zijde="Rechts", straal=None))).status_code == 422  # dubbel
    assert c.post(BEREKEN, json=verzoek(procedures=[{"procedure_key": "onbekend", "selecties": [{"zijde": "Links"}]}])).status_code == 422


def test_berekenen_stralenprocedure_straal_is_optioneel(monkeypatch):
    fake_laad(monkeypatch, stralen=True)
    c = login(monkeypatch)
    assert c.post(BEREKEN, json=verzoek()).status_code == 200  # zonder straal: één keer per zijde (de straal staat in het detailformulier)
    ok = verzoek(procedures=[{"procedure_key": "p", "selecties": [{"zijde": "Links", "straal": 3}]}])
    assert c.post(BEREKEN, json=ok).status_code == 200


def test_berekenen_straal_bij_procedure_zonder_stralen_422(monkeypatch):
    fake_laad(monkeypatch)
    bad = verzoek(procedures=[{"procedure_key": "p", "selecties": [{"zijde": "Links", "straal": 3}]}])
    assert login(monkeypatch).post(BEREKEN, json=bad).status_code == 422


def test_berekenen_zonder_database_503(monkeypatch):
    assert login(monkeypatch).post(BEREKEN, json=verzoek()).status_code == 503


def test_leeftijd_op_dag_van_ingreep():
    assert tarificatie.leeftijd(date(1970, 10, 24), date(2026, 10, 23)) == 55
    assert tarificatie.leeftijd(date(1970, 10, 23), date(2026, 10, 23)) == 56
    assert tarificatie.leeftijd(None, date(2026, 10, 23)) is None
    assert tarificatie.leeftijd(date(2030, 1, 1), date(2026, 10, 23)) is None



def test_campussen_zijn_die_van_de_eigen_groep(monkeypatch):
    import asyncio

    gezien = {}

    async def _alle(sql, params):
        gezien["sql"], gezien["params"] = sql, params
        return []

    monkeypatch.setattr(tarificatie, "_alle", _alle)
    asyncio.run(tarificatie.campussen("AZDemo"))
    assert "ortho_group = %(ortho_group)s" in gezien["sql"] and gezien["params"] == {"ortho_group": "AZDemo"}


def login_assistent(monkeypatch, aanmeldadres="pieter.vandenabeele@azdelta.be"):
    """Een actieve assistent (geen arts) die zich aanmeldt; `calls` bevat het adres waarmee de assistent gezocht wordt."""
    from app import ingrepen
    from tests.test_auth import fake_token, user

    calls = fake_db(monkeypatch)

    async def is_assistent(ortho_group, email, vandaag):
        return True

    async def eigen(ortho_group, email, datum):
        calls["eigen"] = (ortho_group, email, datum)
        return "42"

    monkeypatch.setattr(ingrepen, "is_assistent", is_assistent)
    monkeypatch.setattr(tarificatie, "eigen_assistent", eigen)
    client = TestClient(app, follow_redirects=False)
    fake_token(monkeypatch, user(email=aanmeldadres))
    client.get("/auth/callback?code=x&state=y")
    return client, calls


def test_assistent_wordt_voorgeselecteerd_via_alias(monkeypatch):
    client, calls = login_assistent(monkeypatch)
    r = client.get(URL)
    assert r.status_code == 200
    assert r.json()["voorinvulling"]["assistent"] == "42"
    assert calls["eigen"][1] == "vandenabeele.pieter@hotmail.com"  # het adres uit `assistenten`, niet het Entra-adres


def test_arts_krijgt_geen_assistent_voorgesteld(monkeypatch):
    calls = fake_db(monkeypatch)

    async def eigen(*a):
        raise AssertionError("een arts hoeft niet als assistent opgezocht te worden")

    monkeypatch.setattr(tarificatie, "eigen_assistent", eigen)
    assert login(monkeypatch).get(URL).json()["voorinvulling"]["assistent"] is None


def test_eigen_assistent_query(monkeypatch):
    from datetime import date as d

    async def _alle(sql, params):
        assert params["email"] == "a@b.be"  # kleine letters
        return [{"internnummer": "7"}]

    monkeypatch.setattr(tarificatie, "_alle", _alle)
    import asyncio

    assert asyncio.run(tarificatie.eigen_assistent("AZDelta", "A@B.be", d(2026, 10, 23))) == "7"


def test_keuzes_van_straal_is_optioneel_bij_procedures_met_stralen():
    from app import tarificatie_codes as tc

    met = {"procedure_key": "V1", "verschillende_stralen": True}
    zonder = {"procedure_key": "K1", "verschillende_stralen": False}
    # zonder straal: één keer per zijde; met straal blijft het zoals voorheen
    assert tc.keuzes_van([met], [[("Links", None)]]) == {"V1": [("Links", None)]}
    assert tc.keuzes_van([met], [[("Links", 2)]]) == {"V1": [("Links", 2)]}
    # een straal bij een procedure zonder stralen blijft ongeldig
    import pytest

    with pytest.raises(tc.OngeldigeKeuze):
        tc.keuzes_van([zonder], [[("Links", 1)]])


def test_straalkeuze_enkel_voor_knipmesvinger_en_hamerteen():
    from app.procedures import straalkeuze

    assert straalkeuze(True, "287696", "287700")  # knipmesvinger
    assert straalkeuze(True, "277314", "277325")  # hamerteen, klauwteen
    assert not straalkeuze(True, "275192", "275203")  # andere procedure met stralen
    assert not straalkeuze(False, "287696", "287700")  # geen procedure met stralen
    assert not straalkeuze(True, None, None)


def test_hoofdcode_wordt_per_gekozen_straal_aangerekend():
    r = bereken([proc("p", a="A1", h="H1", stralen=True)], {"p": [("Links", 2), ("Links", 3), ("Rechts", 2)]})
    hoofd = [x for x in r["rijen"] if x["soort"] == "Procedure"]
    assert [(x["code"], x["zijde"], x["straal"]) for x in hoofd] == [("A1", "Links", 2), ("A1", "Links", 3), ("A1", "Rechts", 2)]


def test_regiovoorkeur_in_het_zoeken_is_geen_filter():
    from app import procedures

    scores = {"hand": 0.020, "heup": 0.016}
    domein = {"hand": "Hand/Pols", "heup": "Heup"}
    gewogen = {s: sc * (procedures.REGIO_VOORKEUR if domein[s] == "Heup" else 1.0) for s, sc in scores.items()}
    assert max(gewogen, key=gewogen.get) == "heup" and set(gewogen) == {"hand", "heup"}  # heup boven, hand blijft in de lijst
