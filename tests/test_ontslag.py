from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import ingrepen, ontslag, planning
from app.main import app
from tests.test_planning import ARTSEN, login

VELDEN = {
    "CD_REINTVENT_IDX_SURG": {"label": "Re-intervention", "opties": [{"label": "Geen", "waarde": "none"}, {"label": "Andere", "waarde": "other"}]},
    "CD_POSTOP_SURG_COMPLIC": {"label": "Chir", "opties": [{"label": "Geen", "waarde": "none"}, {"label": "Radiculopathy", "waarde": "radiculopathy"}, {"label": "Andere", "waarde": "other"}]},
    "CD_POSTOP_GEN_COMPLIC": {"label": "Alg", "opties": [{"label": "Geen", "waarde": "none"}, {"label": "Andere", "waarde": "other"}]},
    "CD_STA_SURG_COMPLIC": {"label": "Status", "opties": [{"label": "Opgelost", "waarde": "1"}]},
    "CD_THERPC_GOA_DISCH": {"label": "Doel", "opties": [{"label": "Doel bereikt", "waarde": "1"}]},
    "CD_HOSP_STAY": {"label": "Verblijf", "opties": [{"label": "Probleemloos", "waarde": "uneventful"}]},
    "CD_DISCHARGE_NEURO_STATUS": {"label": "Neuro", "opties": [{"label": "Intact", "waarde": "neuro_intact"}, {"label": "Voetheffer", "waarde": "foot_drop"}]},
    "TX_DISCHARGE_NEURO_COMMENT": {"label": "Opmerking", "opties": []},
}
VLOT = {"CD_REINTVENT_IDX_SURG": ["none"], "CD_POSTOP_SURG_COMPLIC": ["none"], "CD_POSTOP_GEN_COMPLIC": ["none"],
        "CD_THERPC_GOA_DISCH": "1", "CD_HOSP_STAY": ["uneventful"]}
OPTIES = ontslag.toegelaten(VELDEN)


def ingreep(id, arts="dr.test@azdelta.be", patient="P1", dag=date(2026, 11, 20)):
    return {"ingreep_id": id, "patient_id": patient, "date_procedure": dag, "arts_email": arts, "assistent": "Dr Assistent",
            "opname_id": "205935265", "geslacht": "man", "geboortedatum": date(1950, 1, 2), "ontslag_datum": None}


def fake(monkeypatch, opname=(ingreep(1),), bewaard=None):
    gezien = {"bewaar": [], "lijst": []}

    async def artsen(ortho_group):
        return ARTSEN

    async def is_assistent(*a):
        return False

    async def opname_ingrepen(opname_id):
        return list(opname)

    async def gegevens(opname_id, ids):
        return bewaard, [{"ingreep_id": 1, "procedure_key": "x", "procedure_name": "Discectomie", "lateraliteit": None, "stralen": None}], {1: "Brief"}

    async def velden():
        return VELDEN

    async def bewaar(*a):
        gezien["bewaar"].append(a)

    async def lijst(emails, afgewerkt):
        gezien["lijst"].append((emails, afgewerkt))
        return [ingreep(1), ingreep(2, dag=date(2026, 11, 22))], []

    monkeypatch.setattr(ingrepen, "artsen", artsen)
    monkeypatch.setattr(ingrepen, "is_assistent", is_assistent)
    monkeypatch.setattr(ontslag, "opname_ingrepen", opname_ingrepen)
    monkeypatch.setattr(ontslag, "gegevens", gegevens)
    monkeypatch.setattr(ontslag, "velden", velden)
    monkeypatch.setattr(ontslag, "bewaar", bewaar)
    monkeypatch.setattr(ontslag, "lijst", lijst)
    monkeypatch.setattr(planning, "vandaag", lambda: date(2026, 11, 24))
    return gezien


def test_zonder_sessie_401():
    client = TestClient(app)
    assert client.get("/api/ontslagen").status_code == 401
    assert client.get("/api/ontslag/123").status_code == 401
    assert client.put("/api/ontslag/123", json={}).status_code == 401


def test_buiten_de_groep_403(monkeypatch):
    fake(monkeypatch)
    monkeypatch.setattr(ingrepen, "artsen", _geen_artsen)
    client = login(monkeypatch)
    assert client.get("/api/ontslagen").status_code == 403
    assert client.get("/api/ontslag/205935265").status_code == 403


async def _geen_artsen(ortho_group):
    return [{"naam": "dr. Iemand", "email": "iemand@elders.be"}]


def test_lijst_per_opname_standaard_eigen_arts(monkeypatch):
    gezien = fake(monkeypatch)
    d = login(monkeypatch).get("/api/ontslagen").json()
    assert gezien["lijst"] == [(["dr.test@azdelta.be"], False)]
    assert d["arts"] == "dr.test@azdelta.be" and d["eigen_arts"] == "dr.test@azdelta.be"
    assert len(d["opnames"]) == 1
    o = d["opnames"][0]
    assert o["opname_id"] == "205935265" and o["eerste_ingreep"] == "2026-11-20" and o["arts"] == "dr. Alexander Ryckaert"
    assert [i["ingreep_id"] for i in o["ingrepen"]] == [1, 2]


def test_lijst_alle_artsen_en_afgewerkt(monkeypatch):
    gezien = fake(monkeypatch)
    client = login(monkeypatch)
    client.get("/api/ontslagen?arts=alle&afgewerkt=true")
    assert gezien["lijst"] == [(["dr.test@azdelta.be", "andere@azdelta.be"], True)]
    assert client.get("/api/ontslagen?arts=iemand@elders.be").status_code == 422


def test_opname_van_andere_groep_404(monkeypatch):
    fake(monkeypatch, opname=[ingreep(1, arts="iemand@elders.be")])
    client = login(monkeypatch)
    assert client.get("/api/ontslag/205935265").status_code == 404
    assert client.put("/api/ontslag/205935265", json={"ontslag_datum": "2026-11-22", "details": VLOT}).status_code == 404


def test_onbekende_opname_en_ongeldig_id_404(monkeypatch):
    fake(monkeypatch, opname=[])
    client = login(monkeypatch)
    assert client.get("/api/ontslag/205935265").status_code == 404
    assert client.get("/api/ontslag/a%20b").status_code == 404


def test_meerdere_patienten_409(monkeypatch):
    fake(monkeypatch, opname=[ingreep(1), ingreep(2, patient="P2")])
    assert login(monkeypatch).get("/api/ontslag/205935265").status_code == 409


def test_openen_zet_retool_data_om(monkeypatch):
    bewaard = {"ontslag_datum": date(2026, 11, 22), "ontslag_details": {
        "_3Ontslag_CD_HOSP_STAY": "uneventful",  # oud: losse tekst
        "_3Ontslag_CD_STA_SURG_COMPLIC": None,
        "_3Ontslag_CD_THERPC_GOA_DISCH": "1",
        "_3Ontslag_CD_POSTOP_SURG_COMPLIC": ["none", "verouderd"],
        "_3Ontslag_ONBEKEND": "x",
    }}
    fake(monkeypatch, bewaard=bewaard)
    d = login(monkeypatch).get("/api/ontslag/205935265").json()
    assert d["bewaard"] and d["ontslag_datum"] == "2026-11-22"
    assert d["details"] == {"CD_HOSP_STAY": ["uneventful"], "CD_THERPC_GOA_DISCH": "1", "CD_POSTOP_SURG_COMPLIC": ["none"]}
    assert d["ingrepen"][0]["procedures"] == ["Discectomie"] and d["ingrepen"][0]["brief"] == "Brief"


def test_opslaan_met_voorvoegsel(monkeypatch):
    gezien = fake(monkeypatch)
    r = login(monkeypatch).put("/api/ontslag/205935265", json={"ontslag_datum": "2026-11-22", "details": {**VLOT, "TX_DISCHARGE_NEURO_COMMENT": "weg"}})
    assert r.status_code == 200
    opname_id, patient_id, datum, details, email = gezien["bewaar"][0]
    assert (opname_id, patient_id, datum, email) == ("205935265", "P1", date(2026, 11, 22), "dr.test@azdelta.be")
    # niet-actief veld (geen neurologische uitval) wordt niet bewaard
    assert details == {f"_3Ontslag_{k}": v for k, v in VLOT.items()}


def test_opslaan_datum_voor_eerste_ingreep_422(monkeypatch):
    gezien = fake(monkeypatch)
    r = login(monkeypatch).put("/api/ontslag/205935265", json={"ontslag_datum": "2026-11-19", "details": VLOT})
    assert r.status_code == 422 and not gezien["bewaar"]


def test_opslaan_onvolledig_422(monkeypatch):
    gezien = fake(monkeypatch)
    r = login(monkeypatch).put("/api/ontslag/205935265", json={"ontslag_datum": "2026-11-22", "details": {**VLOT, "CD_HOSP_STAY": []}})
    assert r.status_code == 422 and not gezien["bewaar"]


def test_valideer_verplichte_afhankelijke_velden():
    with pytest.raises(ontslag.OngeldigOntslag):  # complicatie zonder status
        ontslag.valideer({**VLOT, "CD_POSTOP_SURG_COMPLIC": ["radiculopathy"]}, OPTIES)
    with pytest.raises(ontslag.OngeldigOntslag):  # "Andere" zonder tekst
        ontslag.valideer({**VLOT, "CD_POSTOP_GEN_COMPLIC": ["other"]}, OPTIES)
    ok = ontslag.valideer({**VLOT, "CD_POSTOP_SURG_COMPLIC": ["radiculopathy"], "CD_STA_SURG_COMPLIC": "1"}, OPTIES)
    assert ok["_3Ontslag_CD_STA_SURG_COMPLIC"] == "1"
    # status bij "Geen" is niet actief en verdwijnt
    assert "_3Ontslag_CD_STA_SURG_COMPLIC" not in ontslag.valideer({**VLOT, "CD_STA_SURG_COMPLIC": "1"}, OPTIES)


def test_valideer_weigert_onbekend_en_ongeldige_keuze():
    with pytest.raises(ontslag.OngeldigOntslag):
        ontslag.valideer({**VLOT, "IETS": "x"}, OPTIES)
    with pytest.raises(ontslag.OngeldigOntslag):
        ontslag.valideer({**VLOT, "CD_HOSP_STAY": ["verzonnen"]}, OPTIES)
    with pytest.raises(ontslag.OngeldigOntslag):
        ontslag.valideer({**VLOT, "CD_HOSP_STAY": "uneventful"}, OPTIES)  # vinkjes zijn een lijst


def test_neuro_opmerking_enkel_bij_uitval():
    d = ontslag.valideer({**VLOT, "CD_DISCHARGE_NEURO_STATUS": ["foot_drop"], "TX_DISCHARGE_NEURO_COMMENT": " links "}, OPTIES)
    assert d["_3Ontslag_TX_DISCHARGE_NEURO_COMMENT"] == "links"


def test_demo_404(monkeypatch):
    from app.config import settings
    fake(monkeypatch)
    client = login(monkeypatch)
    monkeypatch.setattr(settings, "demo_mode", True)
    assert client.get("/api/ontslagen").status_code == 404
    assert client.get("/api/ontslag/205935265").status_code == 404


def test_aantal_eigen_arts_en_groep(monkeypatch):
    fake(monkeypatch)
    gevraagd = []

    async def aantal_open(emails):
        gevraagd.append(emails)
        return 3, date(2026, 11, 18)

    monkeypatch.setattr(ontslag, "aantal_open", aantal_open)
    d = login(monkeypatch).get("/api/ontslagen/aantal").json()
    assert d == {"aantal": 3, "groep": False, "arts": "dr.test@azdelta.be", "oudste_dagen": 6}
    assert gevraagd == [["dr.test@azdelta.be"]]


def test_aantal_niet_arts_ziet_groep(monkeypatch):
    fake(monkeypatch)
    monkeypatch.setattr(ingrepen, "is_assistent", _ja)

    async def aantal_open(emails):
        return 0, None

    monkeypatch.setattr(ontslag, "aantal_open", aantal_open)
    monkeypatch.setattr(ingrepen, "artsen", _andere_artsen)
    d = login(monkeypatch).get("/api/ontslagen/aantal").json()
    assert d == {"aantal": 0, "groep": True, "arts": None, "oudste_dagen": None}


async def _ja(*a):
    return True


async def _andere_artsen(ortho_group):
    return [{"naam": "dr. Andere Arts", "email": "andere@azdelta.be"}]


def test_aantal_volgt_de_arts_van_de_planning(monkeypatch):
    fake(monkeypatch)
    gevraagd = []

    async def aantal_open(emails):
        gevraagd.append(emails)
        return 0, None

    monkeypatch.setattr(ontslag, "aantal_open", aantal_open)
    client = login(monkeypatch)
    assert client.get("/api/ontslagen/aantal?arts=Andere@azdelta.be").json()["arts"] == "andere@azdelta.be"
    assert gevraagd == [["andere@azdelta.be"]]
    assert client.get("/api/ontslagen/aantal?arts=iemand@elders.be").status_code == 422
