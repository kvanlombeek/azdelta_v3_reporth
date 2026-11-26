from datetime import date

from fastapi.testclient import TestClient

from app import planning
from app.main import app
from tests.test_auth import fake_token, user

MAANDAG = date(2026, 10, 19)
ARTSEN = [
    {"naam": "dr. Alexander Ryckaert", "email": "Dr.Test@azdelta.be"},
    {"naam": "dr. Andere Arts", "email": "andere@azdelta.be"},
]


def ingreep(datum, starttijd, zaal="M OK zaal 1", gerapporteerd=False, beschrijving="Knie: Artroscopie knie"):
    return {
        "patient_id": "P1",
        "planning_hash": "abcdef123456",
        "geslacht": "man",
        "geboortedatum": date(1970, 5, 5),
        "datum": datum,
        "starttijd": starttijd,
        "zaal": zaal,
        "beschrijving": beschrijving,
        "gerapporteerd": gerapporteerd,
    }


ONTBREKEND_CALLS: list = []


def login(monkeypatch):
    client = TestClient(app, follow_redirects=False)
    fake_token(monkeypatch, user())
    client.get("/auth/callback?code=x&state=y")
    return client


def fake_db(monkeypatch, rows, ontbrekend=None):
    calls = []
    ONTBREKEND_CALLS.clear()  # apart van `calls`, zodat bestaande asserts blijven kloppen

    async def artsen(ortho_group):
        return ARTSEN

    async def geplande_ingrepen(ortho_group, arts_email, maandag):
        calls.append((ortho_group, arts_email, maandag))
        return rows

    async def ontbrekende(ortho_group, arts_email, vandaag):
        ONTBREKEND_CALLS.append((ortho_group, arts_email, vandaag))
        return ontbrekend or []

    monkeypatch.setattr(planning, "artsen", artsen)
    monkeypatch.setattr(planning, "geplande_ingrepen", geplande_ingrepen)
    monkeypatch.setattr(planning, "ontbrekende", ontbrekende)
    monkeypatch.setattr(planning, "vandaag", lambda: date(2026, 10, 23))
    return calls


def test_maandag_van():
    assert planning.maandag_van(date(2026, 10, 25)) == MAANDAG  # zondag
    assert planning.maandag_van(MAANDAG) == MAANDAG


def test_tijd():
    assert planning.tijd("7:45") == (7, 45)
    assert planning.tijd("07:45:00") == (7, 45)
    assert planning.tijd("") is None
    assert planning.tijd(None) is None
    assert planning.tijd("25:00") is None


def test_weekoverzicht_telt_en_sorteert():
    vrijdag = date(2026, 10, 23)
    rows = [
        ingreep(vrijdag, "10:37"),
        ingreep(vrijdag, "7:45"),
        ingreep(vrijdag, "8:21", zaal="M OK zaal 2"),
        ingreep(vrijdag, "9:00", gerapporteerd=True),
        ingreep(date(2026, 10, 20), None),
    ]
    o = planning.weekoverzicht(rows, MAANDAG)
    assert (o["totaal"], o["gerapporteerd"]) == (5, 1)
    assert [d["aantal_open"] for d in o["dagen"]] == [0, 1, 0, 0, 3, 0, 0]
    zalen = o["dagen"][4]["zalen"]
    assert [z["zaal"] for z in zalen] == ["M OK zaal 1", "M OK zaal 2"]
    assert [r["tijd"] for r in zalen[0]["ingrepen"]] == ["7:45", "10:37"]  # op tijd, niet als tekst
    assert o["dagen"][1]["zalen"][0]["ingrepen"][0]["tijd"] == "–"
    assert o["dagen"][4]["datum"] == "2026-10-23"


def test_standaard_dag():
    assert planning.standaard_dag(date(2026, 10, 23), MAANDAG, None) == 4  # vandaag in de week
    o = planning.weekoverzicht([ingreep(date(2026, 10, 28), "7:45")], date(2026, 10, 26))
    assert planning.standaard_dag(date(2026, 10, 23), date(2026, 10, 26), o) == 2  # eerste dag met open ingrepen


def test_api_planning_zonder_sessie_401():
    assert TestClient(app).get("/api/planning").status_code == 401


def test_api_planning_week_van_aangemelde_arts(monkeypatch):
    calls = fake_db(monkeypatch, [ingreep(date(2026, 10, 23), "7:45"), ingreep(date(2026, 10, 23), "8:00", gerapporteerd=True)])
    r = login(monkeypatch).get("/api/planning")
    assert r.status_code == 200
    assert calls == [("AZDelta", "dr.test@azdelta.be", MAANDAG)]
    d = r.json()
    assert (d["maandag"], d["weeknummer"], d["dag_index"]) == ("2026-10-19", 43, 4)  # vandaag = vrijdag
    assert d["arts_email"] == "dr.test@azdelta.be"
    assert (d["overzicht"]["gerapporteerd"], d["overzicht"]["totaal"]) == (1, 2)
    i = d["overzicht"]["dagen"][4]["zalen"][0]["ingrepen"][0]
    assert (i["tijd"], i["patient_id"], i["planning_hash"]) == ("7:45", "P1", "abcdef123456")


def test_api_planning_ontbrekende_rapportages(monkeypatch):
    rij = ingreep(date(2026, 10, 20), "7:45")
    fake_db(monkeypatch, [], ontbrekend=[rij])
    d = login(monkeypatch).get("/api/planning?week=2026-11-30").json()
    assert ONTBREKEND_CALLS == [("AZDelta", "dr.test@azdelta.be", date(2026, 10, 23))]  # onafhankelijk van de gekozen week
    assert d["ontbrekend"] == [
        {"tijd": "7:45", "beschrijving": "Knie: Artroscopie knie", "geslacht": "man", "geboortedatum": "1970-05-05",
         "patient_id": "P1", "planning_hash": "abcdef123456", "datum": "2026-10-20"}
    ]


def test_api_planning_andere_arts_en_week(monkeypatch):
    calls = fake_db(monkeypatch, [])
    d = login(monkeypatch).get("/api/planning?arts=andere@azdelta.be&week=2026-10-29").json()
    assert calls == [("AZDelta", "andere@azdelta.be", date(2026, 10, 26))]
    assert d["arts_email"] == "andere@azdelta.be"


def test_api_planning_onbekende_arts_wordt_genegeerd(monkeypatch):
    calls = fake_db(monkeypatch, [])
    login(monkeypatch).get("/api/planning?arts=iemand@elders.be&week=onzin")
    assert calls == [("AZDelta", "dr.test@azdelta.be", MAANDAG)]


def test_api_planning_zonder_gekoppelde_arts(monkeypatch):
    calls = fake_db(monkeypatch, [])
    monkeypatch.setattr(planning, "artsen", lambda *_: _async([{"naam": "dr. Andere Arts", "email": "andere@azdelta.be"}]))
    d = login(monkeypatch).get("/api/planning").json()
    assert calls == [] and d["arts_email"] is None and d["overzicht"] is None


def test_api_planning_zonder_database(monkeypatch):
    # De pool is in de tests niet open (geen lifespan): de query faalt.
    r = login(monkeypatch).get("/api/planning")
    assert r.status_code == 503
    assert "test:test" not in r.text  # nooit de URL of het wachtwoord tonen


async def _async(value):
    return value


def test_api_planning_onthouden_arts_enkel_voor_wie_zelf_geen_arts_is(monkeypatch):
    # Een arts start altijd op de eigen planning, ook met een onthouden collega.
    calls = fake_db(monkeypatch, [])
    login(monkeypatch).get("/api/planning?onthouden=andere@azdelta.be")
    assert calls == [("AZDelta", "dr.test@azdelta.be", MAANDAG)]
    # Een assistent of admin (geen arts) krijgt de onthouden arts; een uitdrukkelijke keuze wint.
    calls = fake_db(monkeypatch, [])
    monkeypatch.setattr(planning, "artsen", lambda *_: _async([{"naam": "dr. Andere Arts", "email": "andere@azdelta.be"}]))
    d = login(monkeypatch).get("/api/planning?onthouden=andere@azdelta.be").json()
    assert d["arts_email"] == "andere@azdelta.be" and calls == [("AZDelta", "andere@azdelta.be", MAANDAG)]


# --- gerapporteerd (Python, uit één query op ingrepen) ---

def test_markeer_gerapporteerd_tot_een_dag_voor_of_na_de_geplande_datum():
    from datetime import date

    from app import planning

    rij = lambda p: {"patient_id": p, "datum": date(2026, 10, 23)}
    ingrepen = [
        ("P1", date(2026, 10, 22)),  # 1 dag ervoor: gerapporteerd
        ("P2", date(2026, 10, 24)),  # 1 dag erna: gerapporteerd
        ("P3", date(2026, 10, 21)),  # 2 dagen ervoor: niet
        ("P4", date(2026, 10, 25)),  # 2 dagen erna: niet
        ("P6", date(2026, 10, 23)),  # zelfde dag: gerapporteerd
        ("ANDER", date(2026, 10, 23)),  # een andere patiënt telt niet
    ]
    uit = planning.markeer_gerapporteerd([rij(p) for p in ("P1", "P2", "P3", "P4", "P5", "P6")], ingrepen)
    assert {r["patient_id"]: r["gerapporteerd"] for r in uit} == {"P1": True, "P2": True, "P3": False, "P4": False, "P5": False, "P6": True}


def test_planningqueries_hebben_geen_exists_per_rij_en_de_lookup_is_een_query():
    from app import planning

    for sql in (planning.WEEK_SQL, planning.ONTBREKEND_SQL):
        assert "EXISTS" not in sql and "ingrepen i" not in sql
    assert "patient_id = ANY(%(patient_ids)s)" in planning.INGREPEN_VAN_PATIENTEN_SQL


class _Cursor:
    def __init__(self, planning_rijen, ingrepen, log):
        self.planning_rijen, self.ingrepen, self.log, self.laatste = planning_rijen, ingrepen, log, None

    async def execute(self, sql, params=None):
        self.laatste = sql
        self.log.append((sql, params))

    async def fetchall(self):
        return self.ingrepen if "FROM procedures_production.ingrepen" in self.laatste else self.planning_rijen


def _fake_pool(monkeypatch, planning_rijen, ingrepen):
    from contextlib import asynccontextmanager

    from app import db

    log = []

    class Conn:
        def cursor(self, **kw):
            return _Cursor(planning_rijen, ingrepen, log)

    class Pool:
        @asynccontextmanager
        async def connection(self, timeout=None):
            yield Conn()

    monkeypatch.setattr(db, "pool", Pool())
    return log


def test_geplande_ingrepen_en_ontbrekende_gebruiken_een_lookup_query(monkeypatch):
    import asyncio
    from datetime import date

    from app import planning

    rijen = [
        {"patient_id": "P1", "datum": date(2026, 10, 20), "starttijd": "8:00", "zaal": "Z1", "beschrijving": "a", "geslacht": "man", "geboortedatum": None, "planning_hash": "h1"},
        {"patient_id": "P2", "datum": date(2026, 10, 20), "starttijd": "9:00", "zaal": "Z1", "beschrijving": "b", "geslacht": "man", "geboortedatum": None, "planning_hash": "h2"},
    ]
    log = _fake_pool(monkeypatch, rijen, [{"patient_id": "P1", "date_procedure": date(2026, 10, 21)}])
    week = asyncio.run(planning.geplande_ingrepen("AZDelta", "A@b.be", date(2026, 10, 19)))
    assert {r["patient_id"]: r["gerapporteerd"] for r in week} == {"P1": True, "P2": False}
    assert [s.split()[1] for s, _ in log] == ["p.patient_id,", "patient_id,"] and log[1][1] == {"patient_ids": ["P1", "P2"]}  # één lookup, geen EXISTS per rij
    ontbrekend = asyncio.run(planning.ontbrekende("AZDelta", "a@b.be", date(2026, 10, 24)))
    assert [r["patient_id"] for r in ontbrekend] == ["P2"]  # enkel wie nog geen ingreep heeft


def test_planning_zonder_rijen_doet_geen_lookup(monkeypatch):
    import asyncio
    from datetime import date

    from app import planning

    log = _fake_pool(monkeypatch, [], [])
    assert asyncio.run(planning.geplande_ingrepen("AZDelta", "a@b.be", date(2026, 10, 19))) == []
    assert len(log) == 1


def test_jaaroverzicht_telt_en_sorteert():
    rijen = [
        {"datum": date(2026, 3, 4), "domein": "Knie", "aantal": 2},
        {"datum": date(2026, 1, 5), "domein": "Knie", "aantal": 3},
        {"datum": date(2026, 1, 5), "domein": "Heup", "aantal": 2},
        {"datum": date(2026, 10, 1), "domein": None, "aantal": 1},
        {"datum": date(2026, 10, 2), "domein": "Schouder", "aantal": 0},  # niets te tellen
    ]
    o = planning.jaaroverzicht(rijen, date(2026, 10, 23))
    assert (o["van"], o["tot"], o["totaal"]) == ("2026-01-01", "2026-10-23", 8)
    assert o["dagen"] == [{"datum": "2026-01-05", "aantal": 5}, {"datum": "2026-03-04", "aantal": 2}, {"datum": "2026-10-01", "aantal": 1}]
    assert o["regios"] == [{"regio": "Knie", "aantal": 5}, {"regio": "Heup", "aantal": 2}, {"regio": "Overig", "aantal": 1}]  # Overig laatst
    leeg = planning.jaaroverzicht([], date(2026, 10, 23))
    assert (leeg["totaal"], leeg["dagen"], leeg["regios"]) == (0, [], [])


def test_kies_arts():
    assert planning.kies_arts(ARTSEN, "Dr.Test@azdelta.be", "", "") == "dr.test@azdelta.be"
    assert planning.kies_arts(ARTSEN, "x@y.be", "", "Andere@azdelta.be") == "andere@azdelta.be"
    assert planning.kies_arts(ARTSEN, "x@y.be", "iemand@elders.be", "") is None


def fake_jaar(monkeypatch, rijen):
    calls = []

    async def per_dag(arts_email, vandaag):
        calls.append((arts_email, vandaag))
        return rijen

    async def artsen(ortho_group):
        return ARTSEN

    monkeypatch.setattr(planning, "artsen", artsen)
    monkeypatch.setattr(planning, "ingrepen_per_dag", per_dag)
    monkeypatch.setattr(planning, "vandaag", lambda: date(2026, 10, 23))
    return calls


def test_api_jaaroverzicht_zonder_sessie_401():
    assert TestClient(app).get("/api/jaaroverzicht").status_code == 401


def test_api_jaaroverzicht_van_aangemelde_arts(monkeypatch):
    calls = fake_jaar(monkeypatch, [{"datum": date(2026, 1, 5), "domein": "Knie", "aantal": 3}])
    d = login(monkeypatch).get("/api/jaaroverzicht").json()
    assert calls == [("dr.test@azdelta.be", date(2026, 10, 23))]
    assert d["arts_email"] == "dr.test@azdelta.be"
    assert (d["overzicht"]["totaal"], d["overzicht"]["dagen"]) == (3, [{"datum": "2026-01-05", "aantal": 3}])


def test_api_jaaroverzicht_onbekende_arts_valt_terug_op_eigen_grafiek(monkeypatch):
    calls = fake_jaar(monkeypatch, [])
    login(monkeypatch).get("/api/jaaroverzicht?arts=iemand@elders.be")
    assert calls == [("dr.test@azdelta.be", date(2026, 10, 23))]  # nooit data van een arts buiten de groep


def test_api_jaaroverzicht_arts_ziet_niet_de_grafiek_van_een_collega(monkeypatch):
    calls = fake_jaar(monkeypatch, [])
    client = login(monkeypatch)
    assert client.get("/api/jaaroverzicht?arts=andere@azdelta.be").status_code == 403
    assert client.get("/api/jaaroverzicht?arts=ANDERE@azdelta.be").status_code == 403  # hoofdletters maken niets uit
    assert calls == []
    assert client.get("/api/jaaroverzicht?onthouden=andere@azdelta.be").json()["arts_email"] == "dr.test@azdelta.be"  # arts blijft bij de eigen grafiek


def test_api_jaaroverzicht_assistent_nooit(monkeypatch):
    calls = fake_jaar(monkeypatch, [])
    client = login(monkeypatch)  # Dr.Test is hier geen arts van de lijst: een assistent of buitenstaander

    async def zonder_hem(ortho_group):
        return [ARTSEN[1]]

    monkeypatch.setattr(planning, "artsen", zonder_hem)
    for q in ("", "?arts=andere@azdelta.be", "?onthouden=andere@azdelta.be"):
        assert client.get(f"/api/jaaroverzicht{q}").status_code == 403
    assert calls == []


def test_api_jaaroverzicht_admin_ziet_elke_arts_van_de_groep(monkeypatch):
    from app.config import settings
    calls = fake_jaar(monkeypatch, [])
    monkeypatch.setattr(settings, "admin_emails", frozenset({"dr.test@azdelta.be"}))
    client = login(monkeypatch)
    assert client.get("/api/jaaroverzicht?arts=andere@azdelta.be").json()["arts_email"] == "andere@azdelta.be"
    assert calls == [("andere@azdelta.be", date(2026, 10, 23))]
    assert client.get("/api/jaaroverzicht?arts=iemand@elders.be").json()["arts_email"] == "dr.test@azdelta.be"  # nooit een arts buiten de groep
    assert [c[0] for c in calls] == ["andere@azdelta.be", "dr.test@azdelta.be"]


def test_mag_jaaroverzicht():
    assert planning.mag_jaaroverzicht(False, "Dr.Test@azdelta.be", "dr.test@azdelta.be")
    assert not planning.mag_jaaroverzicht(False, "dr.test@azdelta.be", "andere@azdelta.be")
    assert planning.mag_jaaroverzicht(True, "dr.test@azdelta.be", "andere@azdelta.be")
    assert not planning.mag_jaaroverzicht(True, "dr.test@azdelta.be", None)
    assert not planning.mag_jaaroverzicht(False, "dr.test@azdelta.be", None)


def test_api_planning_vlag_jaaroverzicht_toegestaan(monkeypatch):
    from app.config import settings
    fake_db(monkeypatch, [])
    client = login(monkeypatch)
    assert client.get("/api/planning").json()["jaaroverzicht_toegestaan"] is True  # eigen planning
    r = client.get("/api/planning?arts=andere@azdelta.be")
    assert r.status_code == 200 and r.json()["jaaroverzicht_toegestaan"] is False  # planning van een collega blijft zichtbaar, de grafiek niet
    monkeypatch.setattr(settings, "admin_emails", frozenset({"dr.test@azdelta.be"}))
    assert client.get("/api/planning?arts=andere@azdelta.be").json()["jaaroverzicht_toegestaan"] is True


def test_api_jaaroverzicht_404_in_de_demo(monkeypatch):
    from app.config import settings
    fake_jaar(monkeypatch, [])
    client = login(monkeypatch)
    monkeypatch.setattr(settings, "demo_mode", True)
    assert client.get("/api/jaaroverzicht").status_code == 404


def test_gerapporteerd_telt_ook_een_ingreep_van_een_andere_arts():
    """Een geplande ingreep die door een andere arts is uitgevoerd en getarificeerd, is niet ontbrekend: de query op `ingrepen`
    filtert enkel op patiënt, nooit op arts."""
    sql = planning.INGREPEN_VAN_PATIENTEN_SQL.lower()
    assert "patient_id = any" in sql and "arts" not in sql


def fake_dag(monkeypatch, rijen):
    calls = fake_jaar(monkeypatch, [])

    async def van_dag(arts_email, datum):
        calls.append((arts_email, datum))
        return rijen

    monkeypatch.setattr(planning, "ingrepen_van_dag", van_dag)
    return calls


def test_leeftijd_op_de_dag_van_de_ingreep():
    assert planning.leeftijd(date(1970, 5, 16), date(2026, 5, 15)) == 55
    assert planning.leeftijd(date(1970, 5, 16), date(2026, 5, 16)) == 56
    assert planning.leeftijd(None, date(2026, 5, 16)) is None
    assert planning.leeftijd(date(2030, 1, 1), date(2026, 5, 16)) is None


def test_api_jaaroverzicht_dag_zonder_sessie_401():
    assert TestClient(app).get("/api/jaaroverzicht/dag?datum=2026-10-01").status_code == 401


def test_api_jaaroverzicht_dag_summier_zonder_patientgegevens(monkeypatch):
    calls = fake_dag(monkeypatch, [{"ingreep_id": 7, "naam": "THP", "geslacht": "vrouw", "geboortedatum": date(1970, 5, 16), "patient_id": "123"}])
    d = login(monkeypatch).get("/api/jaaroverzicht/dag?datum=2026-10-01").json()
    assert calls[-1] == ("dr.test@azdelta.be", date(2026, 10, 1))
    assert d["ingrepen"] == [{"ingreep_id": 7, "naam": "THP", "geslacht": "vrouw", "leeftijd": 56}]
    assert d["verborgen"] == 0


def test_dag_ingrepen_verbergt_infiltraties_maar_telt_ze():
    rijen = [
        {"ingreep_id": 1, "naam": "Infiltratie: Heupgewricht onder röntgen", "geslacht": "man", "geboortedatum": None},
        {"ingreep_id": 2, "naam": "THP - Totale heupprothese", "geslacht": "vrouw", "geboortedatum": None},
        {"ingreep_id": 3, "naam": "  infiltratie: schouder", "geslacht": "man", "geboortedatum": None},
        {"ingreep_id": 4, "naam": None, "geslacht": None, "geboortedatum": None},
    ]
    d = planning.dag_ingrepen(rijen, date(2026, 3, 25))
    assert [i["ingreep_id"] for i in d["ingrepen"]] == [2, 4]
    assert d["verborgen"] == 2


def test_api_jaaroverzicht_dag_datum_buiten_overzicht_422(monkeypatch):
    calls = fake_dag(monkeypatch, [])
    client = login(monkeypatch)
    for datum in ("2026-10-24", "2025-12-31", "geen-datum"):  # toekomst, vorig jaar, onzin
        assert client.get(f"/api/jaaroverzicht/dag?datum={datum}").status_code == 422
    assert calls == []


def test_api_jaaroverzicht_dag_toegang_zoals_de_grafiek(monkeypatch):
    calls = fake_dag(monkeypatch, [])
    client = login(monkeypatch)
    assert client.get("/api/jaaroverzicht/dag?datum=2026-10-01&arts=andere@azdelta.be").status_code == 403  # collega
    assert calls == []

    async def zonder_hem(ortho_group):
        return [ARTSEN[1]]

    monkeypatch.setattr(planning, "artsen", zonder_hem)
    assert client.get("/api/jaaroverzicht/dag?datum=2026-10-01").status_code == 403  # assistent
    assert calls == []


def test_api_jaaroverzicht_dag_demo_404(monkeypatch):
    from app.config import settings
    fake_dag(monkeypatch, [])
    client = login(monkeypatch)
    monkeypatch.setattr(settings, "demo_mode", True)
    assert client.get("/api/jaaroverzicht/dag?datum=2026-10-01").status_code == 404
