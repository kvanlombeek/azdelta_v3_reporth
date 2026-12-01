from datetime import date

from app import dagoverzicht, planning, tarificatie
from tests.test_planning import ARTSEN, login

CAMPUSSEN = [{"campus_code": "1", "campus_naam": "Campus Rembert"}, {"campus_code": "2", "campus_naam": "Campus Delta"}]


def rij(campus="1", zaal="OK 1", arts="dr.test@azdelta.be", starttijd="8:00", domein="Knie", lat="7771000", beschrijving="TKP"):
    return {"campus_code": campus, "zaal": zaal, "arts_email": arts, "starttijd": starttijd, "domein": domein, "lateraliteit": lat,
            "beschrijving": beschrijving, "patient_id": "P1", "datum": date(2026, 11, 20)}


def ingreep(id, campus="1", arts="dr.test@azdelta.be", ongepland=False, **extra):
    return {"ingreep_id": id, "patient_id": "P1", "date_procedure": date(2026, 11, 20), "arts_email": arts, "arts": None,
            "campus_code": campus, "campus_naam": None, "domein": "Schouder", "lateraliteit": "Links", "user_retool": "a@x.be",
            "imported": True, "ongepland": ongepland, "procedures": ["Rotator cuff"], "heeft_details": True, "heeft_notitie": True, "heeft_brief": False, **extra}


def fake(monkeypatch, open_=(), geregistreerd=(), geannuleerd=(), artsen=ARTSEN):
    gezien = {}

    async def gegevens_van_dag(ortho_group, emails, dag):
        gezien["aanvraag"] = (ortho_group, emails, dag)
        return {"open": list(open_), "geregistreerd": list(geregistreerd), "geannuleerd": list(geannuleerd)}

    async def campussen(ortho_group):
        return CAMPUSSEN

    async def is_assistent(*a):
        return False

    async def lijst(ortho_group):
        return artsen

    from app import ingrepen
    monkeypatch.setattr(dagoverzicht, "gegevens_van_dag", gegevens_van_dag)
    monkeypatch.setattr(tarificatie, "campussen", campussen)
    monkeypatch.setattr(ingrepen, "artsen", lijst)
    monkeypatch.setattr(ingrepen, "is_assistent", is_assistent)
    monkeypatch.setattr(planning, "vandaag", lambda: date(2026, 11, 24))
    return gezien


def test_zonder_sessie_401():
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).get("/api/dagoverzicht").status_code == 401


def test_open_planning_campus_zaal_arts_op_tijd(monkeypatch):
    gezien = fake(monkeypatch, open_=[
        rij(campus="2", zaal="OK 3"),
        rij(starttijd="10:30", beschrijving="laat"),
        rij(starttijd="7:45", beschrijving="vroeg", lat="24028007"),
        rij(arts="andere@azdelta.be", zaal="OK 1"),
        rij(campus=None, zaal=None, arts="vreemd@x.be"),
    ])
    d = login(monkeypatch).get("/api/dagoverzicht?datum=2026-11-20").json()
    assert gezien["aanvraag"][0] == "AZDelta" and gezien["aanvraag"][2] == date(2026, 11, 20)
    assert sorted(gezien["aanvraag"][1]) == sorted(a["email"].lower() for a in ARTSEN)  # enkel de artsen van de groep
    o = d["open"]
    assert [c["campus"] for c in o["campussen"]] == ["Campus Delta", "Campus Rembert", "Campus onbekend"]
    rembert = o["campussen"][1]
    assert rembert["zalen"][0]["zaal"] == "OK 1" and rembert["aantal"] == 3
    arts_een = rembert["zalen"][0]["artsen"][0]
    assert arts_een["arts"] == "dr. Alexander Ryckaert"
    assert [(i["tijd"], i["beschrijving"], i["lateraliteit"]) for i in arts_een["ingrepen"]] == [("7:45", "vroeg", "Rechts"), ("10:30", "laat", "Links")]
    onbekend = o["campussen"][2]["zalen"][0]
    assert onbekend["zaal"] == "Zaal onbekend" and onbekend["artsen"][0]["arts"] == "Arts onbekend"
    assert o["aantal"] == 5 and d["gepland"]["aantal"] == d["ongepland"]["aantal"] == d["geannuleerd"]["aantal"] == 0


def test_geregistreerd_volgt_de_tarificatie_en_splitst_gepland_ongepland(monkeypatch):
    fake(monkeypatch, geregistreerd=[
        ingreep(7, campus="2"), ingreep(5), ingreep(9, ongepland=True, arts="onbekend@x.be"),
    ])
    d = login(monkeypatch).get("/api/dagoverzicht?datum=2026-11-20").json()
    assert d["gepland"]["aantal"] == 2 and d["ongepland"]["aantal"] == 1
    assert [c["campus"] for c in d["gepland"]["campussen"]] == ["Campus Delta", "Campus Rembert"]
    rij_ = d["gepland"]["campussen"][1]["artsen"][0]
    assert rij_["arts"] == "dr. Alexander Ryckaert"
    assert rij_["ingrepen"][0] == {"ingreep_id": 5, "domein": "Schouder", "lateraliteit": "Links", "procedures": ["Rotator cuff"],
                                   "getarificeerd_door": "a@x.be", "heeft_details": True, "heeft_notitie": True, "heeft_brief": False, "in_v3": True}
    assert "zalen" not in d["gepland"]["campussen"][0]  # geen zaal: die wordt niet geregistreerd
    assert d["ongepland"]["campussen"][0]["artsen"][0]["arts"] == "Arts onbekend"


def test_geregistreerde_campus_valt_terug_op_campusnaam():
    uit = dagoverzicht.groepeer_geregistreerd([ingreep(1, campus="99", campus_naam="AZ Delta Torhout")], {"1": "Rembert"}, {})
    assert uit[0]["campus"] == "AZ Delta Torhout"
    assert dagoverzicht.groepeer_geregistreerd([ingreep(1, campus="99")], {}, {})[0]["campus"] == "Campus onbekend"


def test_geannuleerd_reden_door_en_brusselse_tijd(monkeypatch):
    fake(monkeypatch, geannuleerd=[
        {"date_entry": "2026-11-20 07:57:56.08+00", "reden": None, "geannuleerd_door": None},
        {"date_entry": "2026-11-20 14:04:15.86+00", "reden": "niet_opgedaagd", "geannuleerd_door": ARTSEN[0]["email"].upper()},
    ])
    d = login(monkeypatch).get("/api/dagoverzicht?datum=2026-11-20").json()["geannuleerd"]
    assert d["aantal"] == 2
    assert d["rijen"][0] == {"reden": "Patiënt niet opgedaagd", "door": ARTSEN[0]["naam"], "tijdstip": "20/11 15:04"}
    assert d["rijen"][1] == {"reden": None, "door": None, "tijdstip": "20/11 08:57"}  # Retool: geen reden, geen gebruiker


def test_standaard_vandaag_en_ongeldige_datum(monkeypatch):
    gezien = fake(monkeypatch)
    c = login(monkeypatch)
    assert c.get("/api/dagoverzicht").json()["datum"] == "2026-11-24" and gezien["aanvraag"][2] == date(2026, 11, 24)
    assert c.get("/api/dagoverzicht?datum=morgen").status_code == 422


def test_gebruiker_buiten_de_groep_403(monkeypatch):
    fake(monkeypatch, open_=[rij()], artsen=[{"naam": "x", "email": "iemand@elders.be"}])
    assert login(monkeypatch).get("/api/dagoverzicht").status_code == 403


def test_open_planningen_zonder_ingreep_tot_1_dag():
    r = {"patient_id": "P1", "datum": date(2026, 11, 24)}
    ingrepen = [{"patient_id": "P1", "date_procedure": date(2026, 11, 25)}, {"patient_id": "P2", "date_procedure": date(2026, 11, 20)}]
    uit = dagoverzicht.open_planningen([r, {"patient_id": "P2", "datum": date(2026, 11, 24)}], ingrepen)
    assert [x["patient_id"] for x in uit] == ["P2"]


def test_ongepland_enkel_bij_minimale_planning_rond_de_ingreep():
    dag = date(2026, 11, 30)
    assert dagoverzicht.is_ongepland({"datum": "2026-11-30", "zaal": None, "beschrijving": None}, dag)
    assert dagoverzicht.is_ongepland({"datum": "2026-11-29", "zaal": "", "beschrijving": " "}, dag)
    assert not dagoverzicht.is_ongepland({"datum": "2026-11-30", "zaal": "OK 1", "beschrijving": None}, dag)
    assert not dagoverzicht.is_ongepland({"datum": "2026-11-30", "zaal": None, "beschrijving": "TKP"}, dag)
    assert not dagoverzicht.is_ongepland({"datum": "2026-11-20", "zaal": None, "beschrijving": None}, dag)  # latere/andere planning
    assert not dagoverzicht.is_ongepland(None, dag)  # geen planning (meer): gepland
    assert not dagoverzicht.is_ongepland({}, dag)  # leeggemaakte planning


def test_verrijk_procedures_details_brief():
    i = {"ingreep_id": 5, "patient_id": "P1", "date_procedure": date(2026, 11, 30)}
    planningen = [{"patient_id": "P1", "datum": "2026-11-30", "zaal": None, "beschrijving": None}]
    procedures = [{"ingreep_id": 5, "procedure_name": "A", "notitie_begin": "let op"}, {"ingreep_id": 5, "procedure_name": "A"},
                  {"ingreep_id": 5, "procedure_name": "B"}, {"ingreep_id": 6, "procedure_name": None, "notitie_begin": "  "}]
    uit = dagoverzicht.verrijk([i, {**i, "ingreep_id": 6, "patient_id": "P2"}], planningen, procedures, {6}, {5})
    assert (uit[0]["ongepland"], uit[0]["procedures"], uit[0]["heeft_details"], uit[0]["heeft_brief"]) == (True, ["A", "B"], False, True)
    assert (uit[1]["ongepland"], uit[1]["procedures"], uit[1]["heeft_details"], uit[1]["heeft_brief"]) == (False, [], True, False)
    assert (uit[0]["heeft_notitie"], uit[1]["heeft_notitie"]) == (True, False)  # enkel witruimte telt niet
