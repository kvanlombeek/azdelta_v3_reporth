from fastapi.testclient import TestClient

from app import nomenclatuur_zoek
from app.main import app
from tests.test_planning import login


def test_bouw_te_korte_zoekvraag_of_onbekend_verblijf():
    assert nomenclatuur_zoek.bouw("a", "ambulant") is None
    assert nomenclatuur_zoek.bouw("  ", "ambulant") is None
    assert nomenclatuur_zoek.bouw("heup", "onzin") is None  # whitelist: kolomnamen volgen enkel uit het verblijf


def test_bouw_cijfers_zoeken_op_nummer_van_beide_varianten():
    sql, params = nomenclatuur_zoek.bouw("4691", "gehospitaliseerd")
    assert "riziv_gehospitaliseerd LIKE %(prefix)s OR riziv_ambulant LIKE %(prefix)s" in sql
    assert params["prefix"] == "4691%" and "w0" not in params
    assert "actief_gehospitaliseerd" in sql  # enkel actieve codes


def test_bouw_tekst_zoekt_elk_woord_en_escapet_jokertekens():
    sql, params = nomenclatuur_zoek.bouw("heup 100%_x", "ambulant")
    assert "ILIKE %(w0)s AND" in sql and "ILIKE %(w1)s" in sql
    assert params["w1"] == "%100\\%\\_x%"  # letterlijk, geen jokers
    assert "heup" not in sql  # de invoer staat nooit in de SQL-tekst


def test_bouw_beperkt_aantal_woorden():
    _, params = nomenclatuur_zoek.bouw(" ".join(["woord"] * 20), "ambulant")
    assert len([k for k in params if k.startswith("w")]) == nomenclatuur_zoek.MAX_WOORDEN


def test_api_nomenclatuur_zoeken(monkeypatch):
    gezien = []

    async def zoek(q, verblijf):
        gezien.append((q, verblijf))
        return [{"code": "469114", "label": "Radioscopie", "n_waarde": "N 55", "groep": "Orthopedie", "andere_code": "469125", "exact": False}]

    monkeypatch.setattr(nomenclatuur_zoek, "zoek", zoek)
    assert TestClient(app).get("/api/nomenclatuur/zoeken?q=4691").status_code == 401
    c = login(monkeypatch)
    r = c.get("/api/nomenclatuur/zoeken?q=4691&verblijf=gehospitaliseerd")
    assert r.status_code == 200 and r.json()["resultaten"][0]["code"] == "469114"
    assert c.get("/api/nomenclatuur/zoeken?q=4691").status_code == 200
    assert c.get("/api/nomenclatuur/zoeken?q=4691&verblijf=onzin").status_code == 422
    assert gezien == [("4691", "gehospitaliseerd"), ("4691", "ambulant")]


def test_api_nomenclatuur_zoeken_zonder_database_503(monkeypatch):
    assert login(monkeypatch).get("/api/nomenclatuur/zoeken?q=heup").status_code == 503
