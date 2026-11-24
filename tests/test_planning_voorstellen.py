import asyncio

from app import planning_voorstellen as pv


def voorbeelden(besch, keys, n, groep="AZDelta", arts="a@x.be"):
    return [(groep, besch, arts, keys)] * n


def test_normaliseer_zonder_zijde_accenten_en_leestekens():
    assert pv.normaliseer("THP revisie – Cup, links") == "thp revisie cup"
    assert pv.normaliseer("Artroscopie knie (rechts)") == "artroscopie knie"
    assert pv.normaliseer(None) == "" and pv.normaliseer("  ") == ""


def test_bouw_rijen_score_is_aandeel_en_zeldzaam_valt_weg():
    ex = voorbeelden("springvinger", ["A"], 9) + voorbeelden("springvinger", ["B"], 1, arts="b@x.be")
    rijen = pv.bouw_rijen(ex)
    groep = {r["procedure_key"]: r for r in rijen if r["arts_email"] == ""}
    assert groep["A"]["score"] == 0.9 and groep["A"]["aantal"] == 9
    assert "B" not in groep  # 1 keer: onder MIN_AANTAL op groepsniveau


def test_kies_geen_harde_filter_op_domein_en_arts_weegt_mee():
    rijen = pv.bouw_rijen(voorbeelden("x", ["A"], 6) + voorbeelden("x", ["B"], 4, arts="b@x.be"))
    # Zonder arts: groepsscore (A 0,6 > B 0,4). Voor arts b: B stijgt, A blijft in de lijst.
    assert [k for k, _ in pv.kies(rijen, "", None, {})][:2] == ["A", "B"]
    assert [k for k, _ in pv.kies(rijen, "b@x.be", None, {})] == ["B", "A"]
    # Domein is enkel een bonus: A (ander domein) blijft staan.
    assert {k for k, _ in pv.kies(rijen, "", "Heup", {"B": "Heup", "A": "Hand/Pols"})} == {"A", "B"}


def test_domeinvoorkeur_herordent_zonder_te_filteren():
    rang = pv.met_domeinvoorkeur([("hand", 0.50), ("heup", 0.45)], "Heup", {"hand": "Hand/Pols", "heup": "Heup"})
    assert [k for k, _ in rang] == ["heup", "hand"]
    assert len(pv.met_domeinvoorkeur([("hand", 0.5)], "Heup", {"hand": "Hand/Pols"})) == 1


def test_voorspel_onbekende_beschrijving_via_gelijkende_en_gedempt():
    rijen = pv.bouw_rijen(voorbeelden("thp revisie cup steel", ["A"], 5))
    lookup = pv.lookup_per_beschrijving(rijen)
    bekend = {"AZDelta": ["thp revisie cup steel"]}
    exact = pv.voorspel(lookup, bekend, "AZDelta", "thp revisie cup steel", "", None, {})
    gelijkend = pv.voorspel(lookup, bekend, "AZDelta", "thp revisie cup steel vervangen", "", None, {})
    assert exact[0][0] == gelijkend[0][0] == "A" and gelijkend[0][1] < exact[0][1]
    assert pv.voorspel(lookup, bekend, "AZDelta", "totaal iets anders", "", None, {}) == []
    # Een andere groep krijgt nooit voorstellen uit deze groep.
    assert pv.voorspel(lookup, bekend, "MM", "thp revisie cup steel", "", None, {}) == []


def test_voorstellen_zonder_lookup_geeft_lege_lijst(monkeypatch):
    class Kapot:
        def connection(self, timeout=None):
            raise RuntimeError("tabel ontbreekt")

    monkeypatch.setattr(pv.db, "pool", Kapot())
    assert asyncio.run(pv.voorstellen("AZDelta", "springvinger", "a@x.be")) == []
    assert asyncio.run(pv.voorstellen("AZDelta", "", "a@x.be")) == []


def test_draft_procedures_worden_nooit_voorgesteld(monkeypatch):
    from app import procedures

    async def voorstellen(groep, beschrijving, arts):
        return [("785850002_EV", 0.5), ("785850002", 0.4)]

    async def details(cur, sleutels):
        basis = {"procedure_name": "Reversed", "search_text": "", "domein": "Schouder", "nc_main_a": None, "nc_main_h": "286624", "frequentie": 1.0,
                 "label_a": None, "label_h": "x", "n_a": None, "n_h_gehosp": None, "n_h_algemeen": 588, "verschillende_stralen": False}
        return {"785850002_EV": {**basis, "draft": True}, "785850002": {**basis, "draft": False}}

    class Conn:
        def cursor(self, row_factory=None):
            return None

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    class Pool:
        def connection(self, timeout=None):
            return Conn()

    monkeypatch.setattr(procedures.planning_voorstellen, "voorstellen", voorstellen)
    monkeypatch.setattr(procedures, "_details", details)
    monkeypatch.setattr(procedures.db, "pool", Pool())
    r = asyncio.run(procedures.voorgestelde_procedures("AZDelta", "reversed", "", "Schouder", 10))
    assert [p["procedure_key"] for p in r] == ["785850002"]
    assert procedures.is_draft({"draft": True}) and not procedures.is_draft({"draft": False}) and not procedures.is_draft({"draft": None})
