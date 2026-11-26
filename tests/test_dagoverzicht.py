from datetime import date

from app import dagoverzicht, planning, tarificatie
from tests.test_planning import ARTSEN, login

CAMPUSSEN = [{"campus_code": "1", "campus_naam": "Campus Rembert"}, {"campus_code": "2", "campus_naam": "Campus Delta"}]


def rij(campus="1", zaal="OK 1", arts="dr.test@azdelta.be", starttijd="8:00", domein="Knie", lat="7771000", beschrijving="TKP", gerapporteerd=False):
    return {"campus_code": campus, "zaal": zaal, "arts_email": arts, "starttijd": starttijd, "domein": domein, "lateraliteit": lat,
            "beschrijving": beschrijving, "gerapporteerd": gerapporteerd, "patient_id": "P1"}


def fake(monkeypatch, rijen, artsen=ARTSEN):
    gezien = {}

    async def ingrepen_van_dag(ortho_group, dag):
        gezien["aanvraag"] = (ortho_group, dag)
        return rijen

    async def campussen(ortho_group):
        return CAMPUSSEN

    async def is_assistent(*a):
        return False

    async def lijst(ortho_group):
        return artsen

    from app import ingrepen
    monkeypatch.setattr(dagoverzicht, "ingrepen_van_dag", ingrepen_van_dag)
    monkeypatch.setattr(tarificatie, "campussen", campussen)
    monkeypatch.setattr(ingrepen, "artsen", lijst)
    monkeypatch.setattr(ingrepen, "is_assistent", is_assistent)
    monkeypatch.setattr(planning, "vandaag", lambda: date(2026, 11, 24))
    return gezien


def test_zonder_sessie_401():
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).get("/api/dagoverzicht").status_code == 401


def test_groepering_campus_zaal_arts_op_tijd(monkeypatch):
    gezien = fake(monkeypatch, [
        rij(campus="2", zaal="OK 3"),
        rij(starttijd="10:30", beschrijving="laat"),
        rij(starttijd="7:45", beschrijving="vroeg", lat="24028007"),
        rij(arts="andere@azdelta.be", zaal="OK 1"),
        rij(campus=None, zaal=None, arts="vreemd@x.be"),
    ])
    d = login(monkeypatch).get("/api/dagoverzicht?datum=2026-11-20").json()
    assert gezien["aanvraag"] == ("AZDelta", date(2026, 11, 20))
    assert [c["campus"] for c in d["campussen"]] == ["Campus Delta", "Campus Rembert", "Campus onbekend"]
    rembert = d["campussen"][1]
    assert rembert["zalen"][0]["zaal"] == "OK 1" and rembert["aantal"] == 3  # 3 ingrepen: twee van dr. Test en één van de andere arts
    arts_een = rembert["zalen"][0]["artsen"][0]
    assert arts_een["arts"] == "dr. Alexander Ryckaert"
    assert [(i["tijd"], i["beschrijving"], i["lateraliteit"]) for i in arts_een["ingrepen"]] == [("7:45", "vroeg", "Rechts"), ("10:30", "laat", "Links")]
    onbekend = d["campussen"][2]["zalen"][0]
    assert onbekend["zaal"] == "Zaal onbekend" and onbekend["artsen"][0]["arts"] == "Arts onbekend"
    assert d["totaal"] == 5


def test_standaard_vandaag_en_ongeldige_datum(monkeypatch):
    gezien = fake(monkeypatch, [])
    c = login(monkeypatch)
    assert c.get("/api/dagoverzicht").json()["datum"] == "2026-11-24" and gezien["aanvraag"][1] == date(2026, 11, 24)
    assert c.get("/api/dagoverzicht?datum=morgen").status_code == 422


def test_gebruiker_buiten_de_groep_403(monkeypatch):
    fake(monkeypatch, [rij()], artsen=[{"naam": "x", "email": "iemand@elders.be"}])
    assert login(monkeypatch).get("/api/dagoverzicht").status_code == 403


def test_koppel_ingrepen_neemt_user_retool_van_dichtstbijzijnde_ingreep():
    r = {"patient_id": "P1", "datum": date(2026, 11, 24)}
    ingrepen = [
        {"patient_id": "P1", "date_procedure": date(2026, 11, 23), "user_retool": "oud@x.be", "ingreep_id": 4},
        {"patient_id": "P1", "date_procedure": date(2026, 11, 24), "user_retool": "juist@x.be", "imported": True, "ingreep_id": 5},
        {"patient_id": "P1", "date_procedure": date(2026, 11, 20), "user_retool": "ver@x.be", "ingreep_id": 3},
    ]
    uit = dagoverzicht.koppel_ingrepen([r, {"patient_id": "P2", "datum": date(2026, 11, 24)}], ingrepen, {5}, {4})
    assert (uit[0]["gerapporteerd"], uit[0]["getarificeerd_door"]) == (True, "juist@x.be")
    assert uit[0]["in_v3"] is True and uit[1]["in_v3"] is False
    assert (uit[1]["gerapporteerd"], uit[1]["getarificeerd_door"]) == (False, None)
    assert (uit[0]["heeft_details"], uit[0]["heeft_brief"]) == (True, False)  # van ingreep 5, niet van de verdere ingreep 4
    assert (uit[1]["heeft_details"], uit[1]["heeft_brief"]) == (False, False)


def test_ingreep_id_gaat_mee_voor_de_link_naar_de_tarificatie():
    r = {"patient_id": "P1", "datum": date(2026, 11, 24)}
    ingrepen = [{"patient_id": "P1", "date_procedure": date(2026, 11, 24), "user_retool": "a@x.be", "ingreep_id": 5}]
    uit = dagoverzicht.koppel_ingrepen([r, {"patient_id": "P2", "datum": date(2026, 11, 24)}], ingrepen)
    assert (uit[0]["ingreep_id"], uit[1]["ingreep_id"]) == (5, None)
    basis = {"starttijd": None, "beschrijving": "x", "getarificeerd_door": None}
    assert dagoverzicht._ingreep_json({**basis, **uit[0]})["ingreep_id"] == 5
    assert dagoverzicht._ingreep_json({**basis, **uit[1]})["ingreep_id"] is None
