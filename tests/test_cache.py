import asyncio

import pytest

from app import cache, procedures
from app.cache import gecached
from app.config import settings
from tests.test_planning import login


def maak(resultaten):
    """Een gecachte functie die de opgegeven resultaten één voor één teruggeeft (een uitzondering wordt opgegooid)."""
    oproepen = []

    @gecached(60)
    async def haal(groep):
        oproepen.append(groep)
        r = resultaten[min(len(oproepen), len(resultaten)) - 1]
        if isinstance(r, Exception):
            raise r
        return r

    return haal, oproepen


def klok(monkeypatch, nu):
    monkeypatch.setattr(cache.time, "monotonic", lambda: nu[0])


def test_tweede_oproep_komt_uit_de_cache_tot_de_tijd_om_is(monkeypatch):
    nu = [1000.0]
    klok(monkeypatch, nu)
    haal, oproepen = maak(["a", "b"])
    assert asyncio.run(haal("AZDelta")) == "a" and asyncio.run(haal("AZDelta")) == "a"
    assert len(oproepen) == 1
    nu[0] += 61
    assert asyncio.run(haal("AZDelta")) == "b" and len(oproepen) == 2


def test_andere_groep_deelt_de_cache_niet():
    haal, oproepen = maak(["a", "b"])
    assert asyncio.run(haal("AZDelta")) == "a"
    assert asyncio.run(haal("Maria")) == "b"  # de groep zit in de sleutel
    assert oproepen == ["AZDelta", "Maria"]


def test_fout_bij_verversen_geeft_het_oude_resultaat(monkeypatch):
    nu = [1000.0]
    klok(monkeypatch, nu)
    haal, oproepen = maak(["a", ConnectionError("weg")])
    assert asyncio.run(haal("AZDelta")) == "a"
    nu[0] += 61
    assert asyncio.run(haal("AZDelta")) == "a"  # verversen mislukt: oud resultaat
    assert len(oproepen) == 2


def test_fout_zonder_oud_resultaat_wordt_niet_bewaard():
    haal, oproepen = maak([ConnectionError("weg"), "a"])
    with pytest.raises(ConnectionError):
        asyncio.run(haal("AZDelta"))
    assert asyncio.run(haal("AZDelta")) == "a" and len(oproepen) == 2


def test_omzeilen_leest_niet_uit_de_cache_maar_ververst_ze_wel(monkeypatch):
    haal, oproepen = maak(["oud", "nieuw", ConnectionError("weg")])
    assert asyncio.run(haal("AZDelta")) == "oud"
    cache.omzeilen.set(True)
    assert asyncio.run(haal("AZDelta")) == "nieuw"  # de admin ziet meteen de wijziging
    with pytest.raises(ConnectionError):
        asyncio.run(haal("AZDelta"))  # een admin krijgt geen oud resultaat bij een fout
    cache.omzeilen.set(False)
    assert asyncio.run(haal("AZDelta")) == "nieuw" and len(oproepen) == 3  # en voor iedereen is de cache ververst


def fake_catalogus(monkeypatch):
    oproepen = []

    @gecached(600)
    async def catalogus():
        oproepen.append(1)
        return {"procedures": []}

    monkeypatch.setattr(procedures, "catalogus", catalogus)
    return oproepen


def test_gewone_gebruiker_gebruikt_de_cache(monkeypatch):
    oproepen = fake_catalogus(monkeypatch)
    client = login(monkeypatch)
    r = client.get("/api/procedures/catalogus")
    client.get("/api/procedures/catalogus")
    assert len(oproepen) == 1
    assert r.headers["cache-control"] == "private, max-age=3600"


def test_admin_omzeilt_de_cache_en_de_browsercache(monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", frozenset({"dr.test@azdelta.be"}))
    oproepen = fake_catalogus(monkeypatch)
    client = login(monkeypatch)
    r = client.get("/api/procedures/catalogus")
    client.get("/api/procedures/catalogus")
    assert len(oproepen) == 2
    assert r.headers["cache-control"] == "no-store"
