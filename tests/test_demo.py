from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import demo, planning
from app.config import settings
from app.main import app


@pytest.fixture
def demo_client(monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "demo_arts_email", "demo.arts@reporth.be")
    monkeypatch.setattr(settings, "demo_campus_code", "DEMO")
    demo._globaal.clear()
    return TestClient(app, follow_redirects=False)


def test_zonder_demo_modus_is_er_geen_demo_api(monkeypatch):
    c = TestClient(app, follow_redirects=False)
    assert c.get("/api/demo/patienten").status_code == 401  # geen sessie, dus geen auto-login
    assert c.post("/api/demo/start/1").status_code == 401


def test_demo_modus_logt_automatisch_in(demo_client):
    me = demo_client.get("/auth/me").json()
    assert me["email"] == "demo.arts@reporth.be" and me["demo"] is True
    assert len(demo_client.get("/api/demo/patienten").json()["patienten"]) == 8


def test_afmelden_in_demo_wist_de_sessie_en_gaat_naar_de_start(demo_client):
    demo_client.get("/auth/me")
    r = demo_client.get("/auth/logout")
    assert r.status_code == 303 and "microsoftonline" not in r.headers["location"]


def test_onbekende_demopatient_is_404(demo_client):
    assert demo_client.post("/api/demo/start/99").status_code == 404


def test_start_zet_de_planning_op_vandaag(demo_client, monkeypatch):
    gezien = {}

    async def start(p, vandaag):
        gezien["planning"] = demo.planning_json(p, vandaag)
        return {"patient_id": demo.patient_id(p["nr"]), "planning_hash": "0123456789ab"}

    monkeypatch.setattr(demo, "start", start)
    r = demo_client.post("/api/demo/start/1")
    assert r.json() == {"patient_id": "DEMO-P01", "planning_hash": "0123456789ab"}
    assert gezien["planning"]["date_procedure"] == planning.vandaag().isoformat()
    assert gezien["planning"]["arts_email"] == "demo.arts@reporth.be" and gezien["planning"]["campus"] == "DEMO"


def test_ontbrekende_demopatient_geeft_503(demo_client, monkeypatch):
    async def start(p, vandaag):
        return None

    monkeypatch.setattr(demo, "start", start)
    assert demo_client.post("/api/demo/start/1").status_code == 503


def test_planning_json_heeft_de_sleutels_van_de_planning():
    p = demo.planning_json(demo.PROFIELEN[0], date(2026, 10, 29))
    assert {"date_procedure", "campus", "opname_id", "ambulant_gehospitaliseerd", "arts_email", "domein", "beschrijving", "lateraliteit", "geplande_procedure_keys"} <= p.keys()


def test_profielen_kloppen_met_de_flow():
    from app import tarificatie

    assert [p["nr"] for p in demo.PROFIELEN] == list(range(1, 9))
    for p in demo.PROFIELEN:
        assert p["domein"] in tarificatie.LICHAAMSREGIOS
        assert p["lateraliteit"] in tarificatie.LATERALITEIT
        assert p["verblijf"] in tarificatie.AMBULANT_GEHOSPITALISEERD


def test_enkel_eigen_ingrepen_zijn_bereikbaar(demo_client):
    # Een ingreep die de bezoeker niet zelf maakte: 404, zonder de database te raken.
    for pad in ("/api/tarificatie/ingreep/5", "/api/detailformulier/_3KnieTKP/5", "/api/brief/5", "/api/generic-formulier/5"):
        assert demo_client.get(pad).status_code == 404, pad
    assert demo_client.delete("/api/ingrepen/5").status_code == 404
    assert demo_client.post("/api/brief/5/genereren").status_code == 404


def test_brievenoverzicht_bestaat_niet_in_demo(demo_client):
    assert demo_client.get("/api/brieven-overzicht").status_code == 404


def test_historiek_toont_enkel_eigen_ingrepen(demo_client, monkeypatch):
    from app import api, ingrepen

    gezien = {}

    async def zoek(emails, regio, van, tot, q, pagina, ids=None):
        gezien["ids"] = ids
        return {"totaal": 0, "rijen": [], "procedures": {}}

    async def groep(request):
        return {"demo.arts@reporth.be": "Demo-arts"}

    monkeypatch.setattr(ingrepen, "zoek", zoek)
    monkeypatch.setattr(api, "_groep", groep)
    assert demo_client.get("/api/ingrepen").status_code == 200
    assert gezien["ids"] == []  # nieuwe bezoeker: niets te zien


def test_limiet_op_brieven_per_sessie(demo_client, monkeypatch):
    from app import api

    async def stop(ingreep_id, request):
        raise api.HTTPException(404)  # na de limietcontrole; de rest van de route is hier niet van belang

    monkeypatch.setattr(api, "_brief_ingreep", stop)
    monkeypatch.setattr(demo, "eigen_ingrepen", lambda request: [5])  # ingreep 5 is van deze bezoeker
    codes = [demo_client.post("/api/brief/5/genereren").status_code for _ in range(7)]
    assert codes[:5] == [404] * 5 and codes[5:] == [429, 429]
    assert "limiet" in demo_client.post("/api/brief/5/genereren").json()["detail"]


def test_globale_dagelijkse_limiet(demo_client, monkeypatch):
    monkeypatch.setitem(demo.LIMIETEN, "zoek", (100, 2))
    codes = [TestClient(app).get("/api/procedures?q=heup").status_code for _ in range(3)]
    assert codes[2] == 429  # derde bezoeker (nieuwe sessie) loopt tegen de dagelijkse limiet


def test_limiet_geldt_niet_buiten_demo(monkeypatch):
    class R:
        session = {}

    demo.verbruik(R(), "brief")  # geen uitzondering
    assert R.session == {}


def test_demo_service_weigert_productie_instellingen():
    import os
    import subprocess
    import sys

    env = {**os.environ, "DEMO_MODE": "true", "DEMO_ARTS_EMAIL": "a@b.be", "ENTRA_CLIENT_SECRET": "x", "DOTENV_PATH": "/nonexistent"}
    r = subprocess.run([sys.executable, "-c", "import app.config"], env=env, capture_output=True, text=True)
    assert r.returncode != 0 and "ENTRA_CLIENT_SECRET" in r.stderr + r.stdout
    schoon = {k: v for k, v in env.items() if k not in ("ENTRA_CLIENT_SECRET", "ADMIN_EMAILS", "DEV_LOGIN_EMAIL")}
    r = subprocess.run([sys.executable, "-c", "from app.config import ORTHO_GROUP; print(ORTHO_GROUP)"], env=schoon, capture_output=True, text=True)
    assert r.stdout.strip() == "AZDemo", r.stderr


class _Cursor:
    rowcount = 3


class _Conn:
    def __init__(self, gezien):
        self.gezien = gezien

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def execute(self, sql, params):
        self.gezien.append((sql, params))
        return _Cursor()


def test_opruimen_is_beperkt_tot_demopatienten_en_draait_hoogstens_om_de_tien_minuten(monkeypatch):
    import asyncio

    gezien = []
    monkeypatch.setattr(demo.db.pool, "connection", lambda timeout: _Conn(gezien))
    monkeypatch.setattr(demo, "_laatste_opruiming", 0.0)
    assert asyncio.run(demo.opruimen()) == 3
    assert asyncio.run(demo.opruimen()) is None  # te kort geleden
    assert len(gezien) == 1
    sql, params = gezien[0]
    assert "i.imported" in sql and "DEMO-P" in sql and "24 hours" in sql and params == {"ortho_group": "AZDelta"}


def test_opruimen_fout_houdt_de_demo_niet_tegen(monkeypatch):
    import asyncio

    def stuk(timeout):
        raise OSError

    monkeypatch.setattr(demo.db.pool, "connection", stuk)
    monkeypatch.setattr(demo, "_laatste_opruiming", 0.0)
    assert asyncio.run(demo.opruimen()) is None


def test_demo_opnamenummer_heeft_acht_cijfers():
    for p in demo.PROFIELEN:
        assert demo.planning_json(p, date(2026, 10, 29))["opname_id"] == "11111111"


def test_demo_gebruikt_de_prefills_van_azdelta_en_vraagt_de_bezoeker(demo_client, monkeypatch):
    from app import api, detailformulier, ingrepen

    gezien = {}

    async def groep(request):
        return {"demo.arts@reporth.be": "Demo-arts"}

    async def artsen(ortho_group):
        gezien["groep"] = ortho_group
        return [{"email": "A@azdelta.be"}]

    async def ingreep_met_details(i):
        return {"arts_email": "demo.arts@reporth.be", "patient_id": "DEMO-P01", "date_procedure": date(2026, 10, 29), "details": None, "procedure_key": "k"}

    async def hoort(ingreep, formulier):
        return True

    async def rijen(i):
        return [], []

    async def opties(f):
        return {}

    async def prefills(naam, ingreep, emails):
        gezien["emails"] = emails
        return {"_3KnieTKP_X": {"waarde": "a", "bron": "groep"}} if gezien["groep"] == "AZDelta" else {}

    monkeypatch.setattr(api, "_groep", groep)
    monkeypatch.setattr(ingrepen, "artsen", artsen)
    monkeypatch.setattr(detailformulier, "ingreep_met_details", ingreep_met_details)
    monkeypatch.setattr(detailformulier, "hoort_bij_formulier", hoort)
    monkeypatch.setattr(api.tarificatie, "opgeslagen_rijen", rijen)
    monkeypatch.setattr(detailformulier, "opties", opties)
    monkeypatch.setattr(detailformulier, "prefills_formulier", prefills)
    monkeypatch.setattr(demo, "eigen_ingrepen", lambda request: [7])

    r = demo_client.get("/api/detailformulier/_3KnieTKP/7").json()
    assert gezien["groep"] == "AZDelta" and gezien["emails"] == ["A@azdelta.be"]
    assert r["prefills_vraag"] is True and r["prefills"]


def test_geen_prefillvraag_zonder_voorstellen(demo_client, monkeypatch):
    from app import api, detailformulier, ingrepen

    async def groep(request):
        return {"demo.arts@reporth.be": "Demo-arts"}

    async def artsen(ortho_group):
        return []

    async def ingreep_met_details(i):
        return {"arts_email": "demo.arts@reporth.be", "patient_id": "P", "date_procedure": date(2026, 10, 29), "details": None, "procedure_key": "k"}

    async def waar(*a):
        return True

    async def rijen(i):
        return [], []

    async def leeg(*a):
        return {}

    monkeypatch.setattr(api, "_groep", groep)
    monkeypatch.setattr(ingrepen, "artsen", artsen)
    monkeypatch.setattr(detailformulier, "ingreep_met_details", ingreep_met_details)
    monkeypatch.setattr(detailformulier, "hoort_bij_formulier", waar)
    monkeypatch.setattr(api.tarificatie, "opgeslagen_rijen", rijen)
    monkeypatch.setattr(detailformulier, "opties", leeg)
    monkeypatch.setattr(detailformulier, "prefills_formulier", leeg)
    monkeypatch.setattr(demo, "eigen_ingrepen", lambda request: [7])
    assert demo_client.get("/api/detailformulier/_3KnieTKP/7").json()["prefills_vraag"] is False


def test_demo_index_heeft_deeltags_en_noindex(demo_client, tmp_path, monkeypatch):
    from fastapi import FastAPI

    from app.main import FrontendFiles

    (tmp_path / "index.html").write_text("<html><head><title>Reporth</title></head><body></body></html>")
    mini = FastAPI()
    mini.mount("/", FrontendFiles(directory=tmp_path, html=True))
    c = TestClient(mini)
    for pad in ("/", "/tarificatie/ingreep/5"):  # tweede pad = SPA-fallback
        r = c.get(pad)
        assert "<title>Demo Reporth</title>" in r.text
        assert '<meta property="og:title" content="Demo Reporth" />' in r.text
        assert "Fast and efficient procedure based reporting" in r.text
        assert 'content="https://demo.reporth.be/og-demo.png"' in r.text
        assert 'name="twitter:card" content="summary_large_image"' in r.text
        assert "noindex" in r.text and r.headers["x-robots-tag"] == "noindex, nofollow"
        assert r.headers["cache-control"] == "no-cache"
    monkeypatch.setattr(settings, "demo_mode", False)
    r = c.get("/")
    assert "<title>Reporth</title>" in r.text and "og:title" not in r.text and "x-robots-tag" not in r.headers
