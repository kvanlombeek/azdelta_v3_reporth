import pytest

from app import markers
from tests.test_opslag import NIEUW, VERZOEK, fake_api, fake_bestaande, login

AAN = {"revisie": True, "infectie": True, "infectie_types": ["Trauma", "Post-operatieve infectie"], "infectie_tekst": " MRSA ",
       "amyloidose": True, "markering": True, "markering_tekst": " Let op "}


def test_kolommen_zoals_retool_ze_bewaart():
    k = markers.valideer(AAN)
    assert k == {
        "revisie": "true", "infectie": "true",  # tekstkolommen
        "infectie_informatie": "Post-operatieve infectie|Trauma",  # labels in de volgorde van de lijst
        "infectie_extra_tekst": "MRSA", "amyloidose_biopsie": True, "markering": True, "markering_tekst": "Let op",
    }


def test_niet_actieve_velden_hebben_geen_waarde():
    k = markers.valideer({**AAN, "infectie": False, "markering": False})
    assert (k["infectie"], k["infectie_informatie"], k["infectie_extra_tekst"], k["markering_tekst"]) == ("false", "", "", "")


@pytest.mark.parametrize("wijziging", [
    {"infectie_types": []}, {"infectie_types": ["Onbekend"]}, {"infectie_types": ["Trauma", "Trauma"]},
])
def test_ongeldige_infectie_wordt_geweigerd(wijziging):
    with pytest.raises(markers.MarkersFout):
        markers.valideer({**AAN, **wijziging})


def test_uit_rij_leest_retool_waarden_en_null():
    assert markers.uit_rij({"revisie": "true", "infectie": "true", "infectie_informatie": "Rug|Andere", "infectie_extra_tekst": "x",
                            "amyloidose_biopsie": None, "markering": None, "markering_tekst": "weg"}) == {
        "revisie": True, "infectie": True, "infectie_types": ["Rug", "Andere"], "infectie_tekst": "x",
        "amyloidose": False, "markering": False, "markering_tekst": "",
    }


def test_api_geeft_markers_door_aan_de_opslag(monkeypatch):
    gezien = fake_api(monkeypatch)
    r = login(monkeypatch).post("/api/tarificatie/opslaan", json={**NIEUW, "markers": AAN})
    assert r.status_code == 200
    ingreep = gezien["bewaar"][1]["ingreep"]
    assert ingreep["revisie"] == "true" and ingreep["infectie_informatie"] == "Post-operatieve infectie|Trauma"


def test_api_zonder_markers_laat_de_kolommen_weg(monkeypatch):
    gezien = fake_api(monkeypatch)
    fake_bestaande(monkeypatch)
    assert login(monkeypatch).put("/api/tarificatie/ingreep/7", json=VERZOEK).status_code == 200
    assert "revisie" not in gezien["bewaar"][1]["ingreep"]


def test_api_ongeldige_markers_422(monkeypatch):
    gezien = fake_api(monkeypatch)
    r = login(monkeypatch).post("/api/tarificatie/opslaan", json={**NIEUW, "markers": {**AAN, "infectie_types": []}})
    assert r.status_code == 422 and "bewaar" not in gezien
