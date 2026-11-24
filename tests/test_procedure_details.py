import asyncio

import pytest

from app import opslag, procedure_details, tarificatie_codes
from tests.test_opslag import NIEUW, NOMENCLATUUR, PROCEDURE, VERZOEK, fake_api, fake_bestaande, login

URL = "/api/tarificatie/opslaan"
KNIE_DETAILS = {"_3KnieTKP_CD_IMPLANT": "x"}
RIJ = {"procedure_key": "K1", "zijde": "Links", "formulier": "_3KnieTKP", "details": KNIE_DETAILS, "notitie": "  snel  "}


def met_formulier(monkeypatch, formulier="_3KnieTKP"):
    """De procedure K1 heeft een detailformulier (knie-TKP gaat naar Sciensano)."""
    async def laad(keys, streng=True):
        return [{**PROCEDURE, "detail_formulier": formulier}], NOMENCLATUUR

    monkeypatch.setattr(tarificatie_codes, "laad", laad)


def bewaard(gezien):
    return gezien["bewaar"][1]


def test_details_en_notitie_komen_op_de_procedurerij_en_in_de_spiegel(monkeypatch):
    gezien = fake_api(monkeypatch)
    met_formulier(monkeypatch)
    r = login(monkeypatch).post(URL, json={**NIEUW, "procedure_details": [RIJ]})
    assert r.status_code == 200
    rij = bewaard(gezien)["procedures"][0]
    assert (rij["detailformulier"], rij["details"], rij["notitie"]) == ("_3KnieTKP", KNIE_DETAILS, "snel")
    assert bewaard(gezien)["spiegel"] == {"formulier": "_3KnieTKP", "details": KNIE_DETAILS}


def test_zonder_procedure_details_in_het_verzoek_blijft_alles_zoals_het_was(monkeypatch):
    gezien = fake_api(monkeypatch)
    met_formulier(monkeypatch)
    assert login(monkeypatch).post(URL, json=NIEUW).status_code == 200  # een oudere client: Sciensano wordt dan niet afgedwongen
    assert bewaard(gezien)["procedure_details"] is None and bewaard(gezien)["spiegel"] is None


def test_sciensano_formulier_is_verplicht_bij_een_nieuwe_ingreep(monkeypatch):
    gezien = fake_api(monkeypatch)
    met_formulier(monkeypatch)
    r = login(monkeypatch).post(URL, json={**NIEUW, "procedure_details": []})
    assert r.status_code == 422 and "Vul het detailformulier in" in r.json()["detail"] and "bewaar" not in gezien
    r = login(monkeypatch).post(URL, json={**NIEUW, "procedure_details": [{**RIJ, "details": None}]})  # enkel een notitie is niet genoeg
    assert r.status_code == 422


def test_sciensano_geldt_niet_voor_een_bestaande_ingreep(monkeypatch):
    fake_api(monkeypatch)
    fake_bestaande(monkeypatch)
    met_formulier(monkeypatch)
    assert login(monkeypatch).put("/api/tarificatie/ingreep/7", json={**VERZOEK, "procedure_details": []}).status_code == 200


def test_een_procedure_zonder_sciensano_formulier_mag_leeg_blijven(monkeypatch):
    fake_api(monkeypatch)  # K1 heeft geen detailformulier
    assert login(monkeypatch).post(URL, json={**NIEUW, "procedure_details": []}).status_code == 200


@pytest.mark.parametrize("wijziging", [
    {"zijde": "Rechts"},  # die zijde is niet gekozen
    {"procedure_key": "K9"},  # die procedure is niet gekozen
    {"formulier": "_3HeupTHP"},  # past niet bij de procedure
    {"details": {"_3HeupTHP_X": "1"}},  # sleutel van een ander formulier
    {"notitie": "x" * 2001},
])
def test_ongeldige_details_422(monkeypatch, wijziging):
    gezien = fake_api(monkeypatch)
    met_formulier(monkeypatch)
    r = login(monkeypatch).post(URL, json={**NIEUW, "procedure_details": [{**RIJ, **wijziging}]})
    assert r.status_code == 422 and "bewaar" not in gezien


def test_dubbele_rij_422(monkeypatch):
    fake_api(monkeypatch)
    met_formulier(monkeypatch)
    assert login(monkeypatch).post(URL, json={**NIEUW, "procedure_details": [RIJ, RIJ]}).status_code == 422


def test_alle_details_weggehaald_geeft_een_lege_spiegel(monkeypatch):
    gezien = fake_api(monkeypatch)
    fake_bestaande(monkeypatch)
    assert login(monkeypatch).put("/api/tarificatie/ingreep/7", json={**VERZOEK, "procedure_details": []}).status_code == 200
    assert bewaard(gezien)["spiegel"]["leeg"] is True and "_3HeupTHP" in bewaard(gezien)["spiegel"]["beheerd"] and "Algemeen" not in bewaard(gezien)["spiegel"]["beheerd"]


def test_spiegel_is_de_hoofdprocedure_en_anders_de_eerste_met_details():
    rijen = {
        "gekozen": [{"procedure_key": "A", "procedure_name": "a", "detail_formulier": "_3HeupTHP"}, {"procedure_key": "B", "procedure_name": "b", "detail_formulier": "_3HeupTHP"}],
        "procedures": [{"procedure_key": "A", "lateraliteit": "7771000"}, {"procedure_key": "B", "lateraliteit": "7771000"}],
        "ingreep": {"procedure_key": "B"},
    }
    invoer = [{"procedure_key": k, "zijde": "Links", "formulier": None, "details": {"_3HeupTHP_X": k}, "notitie": None} for k in "AB"]
    asyncio.run(procedure_details.valideer(invoer, rijen, nieuw=False))
    assert rijen["spiegel"]["details"] == {"_3HeupTHP_X": "B"}
    rijen["procedures"] = [{"procedure_key": "A", "lateraliteit": "7771000"}, {"procedure_key": "B", "lateraliteit": "7771000"}]
    asyncio.run(procedure_details.valideer(invoer[:1], rijen, nieuw=False))  # de hoofdprocedure B heeft er geen
    assert rijen["spiegel"]["details"] == {"_3HeupTHP_X": "A"}


def test_bilateraal_geeft_twee_rijen_met_elk_eigen_details():
    rijen = {
        "gekozen": [{"procedure_key": "A", "procedure_name": "a", "detail_formulier": "_3HeupTHP"}],
        "procedures": [{"procedure_key": "A", "lateraliteit": "7771000"}, {"procedure_key": "A", "lateraliteit": "24028007"}],
        "ingreep": {"procedure_key": "A"},
    }
    invoer = [{"procedure_key": "A", "zijde": z, "formulier": "_3HeupTHP", "details": {"_3HeupTHP_X": z}, "notitie": None} for z in ("Links", "Rechts")]
    asyncio.run(procedure_details.valideer(invoer, rijen, nieuw=True))
    assert [r["details"] for r in rijen["procedures"]] == [{"_3HeupTHP_X": "Links"}, {"_3HeupTHP_X": "Rechts"}]


# --- Terug naar de frontend: een bestaande ingreep openen ---

def test_uit_rijen_geeft_details_en_notitie_per_zijde():
    rijen = [
        {"procedure_key": "A", "lateraliteit": "7771000", "detailformulier": "_3HeupTHP", "details": {"k": "1"}, "notitie": None},
        {"procedure_key": "A", "lateraliteit": "24028007", "detailformulier": None, "details": None, "notitie": "rechts"},
        {"procedure_key": "B", "lateraliteit": "24847006", "detailformulier": None, "details": None, "notitie": None},  # niets: valt weg
    ]
    assert procedure_details.uit_rijen(rijen, {}) == [
        {"procedure_key": "A", "zijde": "Links", "formulier": "_3HeupTHP", "details": {"k": "1"}, "notitie": None},
        {"procedure_key": "A", "zijde": "Rechts", "formulier": None, "details": {}, "notitie": "rechts"},
    ]


def test_uit_rijen_oude_ingreep_krijgt_de_details_van_de_ingreep_bij_de_hoofdprocedure():
    rijen = [{"procedure_key": "A", "lateraliteit": "7771000"}, {"procedure_key": "B", "lateraliteit": "7771000"}]
    ingreep = {"procedure_key": "B", "detailformulier": "_3HeupTHP", "details": {"_3HeupTHP_X": "1"}}
    uit = procedure_details.uit_rijen(rijen, ingreep)
    assert uit == [{"procedure_key": "B", "zijde": "Links", "formulier": "_3HeupTHP", "details": {"_3HeupTHP_X": "1"}, "notitie": None}]


def test_uit_rijen_gebruikt_de_ingreep_niet_als_de_rijen_zelf_details_hebben():
    rijen = [{"procedure_key": "A", "lateraliteit": "7771000", "detailformulier": "_3HeupTHP", "details": {"nieuw": "1"}}]
    uit = procedure_details.uit_rijen(rijen, {"procedure_key": "A", "detailformulier": "_3HeupTHP", "details": {"oud": "1"}})
    assert uit[0]["details"] == {"nieuw": "1"}


def test_uit_rijen_zonder_rijen_of_details():
    assert procedure_details.uit_rijen([], {"details": {"x": "1"}}) == []
    assert procedure_details.uit_rijen([{"procedure_key": "A", "lateraliteit": "7771000"}], {"details": None}) == []
