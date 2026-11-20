import asyncio
from datetime import date

from app import annulatie, db, ingrepen
from app.config import settings
from tests.test_patient_zoek import ARTSEN, login  # noqa: F401 (login: aangemelde Dr.Test, groep AZDelta)


class FakeCursor:
    def __init__(self, rij):
        self.rij = rij

    async def fetchone(self):
        return self.rij


class FakeConn:
    def __init__(self, rij):
        self.rij, self.sql = rij, []

    async def execute(self, sql, params=None):
        self.sql.append((sql, params))
        return FakeCursor(self.rij)

    def transaction(self):
        conn = self

        class Tx:
            async def __aenter__(self):
                return conn

            async def __aexit__(self, *a):
                return False

        return Tx()


def fake_pool(monkeypatch, rij):
    conn = FakeConn(rij)

    class Pool:
        def connection(self, timeout=None):
            class Ctx:
                async def __aenter__(self):
                    return conn

                async def __aexit__(self, *a):
                    return False

            return Ctx()

    monkeypatch.setattr(db, "pool", Pool())
    return conn


def test_annuleer_archiveert_en_leegt_in_dezelfde_transactie(monkeypatch):
    conn = fake_pool(monkeypatch, ("abcdef123456", "2026-11-17"))
    assert asyncio.run(annulatie.annuleer("AZDelta", "P1", "abcdef123456", "niet_opgedaagd", "Dr.Test@azdelta.be")) == "ok"
    sqls = [s for s, _ in conn.sql]
    assert [("FOR UPDATE" in s, "INSERT INTO procedures_production.verwijderde_planningen" in s, "'{}'::jsonb" in s) for s in sqls] == [
        (True, False, False), (False, True, False), (False, False, True),
    ]
    assert conn.sql[1][1] == {"patient_id": "P1", "datum": date(2026, 11, 17), "reden": "niet_opgedaagd", "door": "dr.test@azdelta.be"}
    assert conn.sql[2][1] == {"patient_id": "P1", "ortho_group": "AZDelta"}  # enkel de eigen groep


def test_annuleer_gewijzigde_planning_schrijft_niets(monkeypatch):
    conn = fake_pool(monkeypatch, ("anderehash123", "2026-11-17"))
    assert asyncio.run(annulatie.annuleer("AZDelta", "P1", "abcdef123456", "geannuleerd", "a@b.be")) == "gewijzigd"
    assert len(conn.sql) == 1  # enkel het lezen


def test_annuleer_onbekende_patient_of_andere_groep(monkeypatch):
    conn = fake_pool(monkeypatch, None)
    assert asyncio.run(annulatie.annuleer("AZDelta", "P1", "abcdef123456", "geannuleerd", "a@b.be")) == "onbekend"
    assert len(conn.sql) == 1


def test_planning_datum():
    assert annulatie.planning_datum("2026-11-17") == date(2026, 11, 17)
    assert annulatie.planning_datum("") is None
    assert annulatie.planning_datum(None) is None


def fake_annuleer(monkeypatch, uitkomst="ok"):
    calls = []

    async def annuleer(ortho_group, patient_id, planning_hash, reden, door):
        calls.append((ortho_group, patient_id, planning_hash, reden, door))
        return uitkomst

    async def artsen(ortho_group):
        return ARTSEN

    monkeypatch.setattr(annulatie, "annuleer", annuleer)
    monkeypatch.setattr(ingrepen, "artsen", artsen)
    return calls


VERZOEK = {"patient_id": "P1", "planning_hash": "abcdef123456", "reden": "niet_opgedaagd"}


def test_api_annuleren_ok(monkeypatch):
    calls = fake_annuleer(monkeypatch)
    r = login(monkeypatch).post("/api/planning/annuleren", json=VERZOEK)
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert calls == [("AZDelta", "P1", "abcdef123456", "niet_opgedaagd", "dr.test@azdelta.be")]


def test_api_annuleren_zonder_sessie_401():
    from fastapi.testclient import TestClient
    from app.main import app
    assert TestClient(app).post("/api/planning/annuleren", json=VERZOEK).status_code == 401


def test_api_annuleren_ongeldige_invoer_422(monkeypatch):
    calls = fake_annuleer(monkeypatch)
    client = login(monkeypatch)
    assert client.post("/api/planning/annuleren", json={**VERZOEK, "reden": "gewoon zo"}).status_code == 422
    assert client.post("/api/planning/annuleren", json={**VERZOEK, "planning_hash": "x"}).status_code == 422
    assert client.post("/api/planning/annuleren", json={"patient_id": "P1", "planning_hash": "abcdef123456"}).status_code == 422
    assert calls == []


def test_api_annuleren_buiten_de_groep_403(monkeypatch):
    calls = fake_annuleer(monkeypatch)

    async def andere_groep(ortho_group):
        return [{"naam": "Iemand", "email": "iemand@elders.be", "actief": True}]

    async def geen_assistent(ortho_group, email, vandaag):
        return False

    monkeypatch.setattr(ingrepen, "artsen", andere_groep)
    monkeypatch.setattr(ingrepen, "is_assistent", geen_assistent)
    assert login(monkeypatch).post("/api/planning/annuleren", json=VERZOEK).status_code == 403
    assert calls == []


def test_api_annuleren_404_en_409(monkeypatch):
    fake_annuleer(monkeypatch, "onbekend")
    assert login(monkeypatch).post("/api/planning/annuleren", json=VERZOEK).status_code == 404
    fake_annuleer(monkeypatch, "gewijzigd")
    assert login(monkeypatch).post("/api/planning/annuleren", json=VERZOEK).status_code == 409


def test_api_annuleren_databasefout_503(monkeypatch):
    fake_annuleer(monkeypatch)

    async def stuk(*a):
        raise RuntimeError("db weg")

    monkeypatch.setattr(annulatie, "annuleer", stuk)
    r = login(monkeypatch).post("/api/planning/annuleren", json=VERZOEK)
    assert r.status_code == 503 and "niets gewijzigd" in r.json()["detail"]


def test_api_annuleren_404_in_de_demo(monkeypatch):
    calls = fake_annuleer(monkeypatch)
    client = login(monkeypatch)
    monkeypatch.setattr(settings, "demo_mode", True)
    assert client.post("/api/planning/annuleren", json=VERZOEK).status_code == 404
    assert calls == []


def test_redenen_komen_overeen_met_de_api():
    from app.api import AnnulatieVerzoek
    assert set(AnnulatieVerzoek.model_fields["reden"].annotation.__args__) == set(annulatie.REDENEN)
