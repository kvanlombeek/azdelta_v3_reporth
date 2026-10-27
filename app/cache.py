"""Kleine in-memory cache voor referentiedata die voor iedereen gelijk is (keuzelijsten, artsenlijst, Contentful…).

Gebruik `@gecached(seconden)` enkel op functies zonder `ingreep_id` of `patient_id` in de argumenten: wat per ingreep, patiënt
of arts verandert, hoort er niet in. De cache zit in het geheugen van één serverinstantie en is gedeeld over alle gebruikers.
De argumenten (ook de groep) zitten in de sleutel, dus een tweede ziekenhuis deelt niets met het eerste.

- Een fout bij het verversen geeft het oude resultaat terug (als dat er is) in plaats van een fout.
- Admins (`ADMIN_EMAILS`) lezen nooit uit de cache, zodat wijzigingen meteen zichtbaar zijn. Wat zij ophalen, ververst wel de
  cache voor iedereen. Zie `api.cache_modus`.
- Het teruggegeven resultaat is gedeeld: niet wijzigen.
"""

import functools
import logging
import time
from contextvars import ContextVar

log = logging.getLogger("reporth.cache")

omzeilen: ContextVar[bool] = ContextVar("cache_omzeilen", default=False)
MAX_SLEUTELS = 1000

_opslag: dict[tuple, tuple[float, object]] = {}


def leegmaken() -> None:
    _opslag.clear()


def gecached(seconden: int):
    def decorator(f):
        @functools.wraps(f)
        async def omhulsel(*args, **kwargs):
            sleutel = (f.__module__, f.__qualname__, args, tuple(sorted(kwargs.items())))
            nu = time.monotonic()
            gevonden = _opslag.get(sleutel)
            if gevonden and nu - gevonden[0] < seconden and not omzeilen.get():
                return gevonden[1]
            try:
                resultaat = await f(*args, **kwargs)
            except Exception as fout:
                if gevonden and not omzeilen.get():
                    log.warning("%s niet ververst, oud resultaat gebruikt fout=%s", f.__qualname__, type(fout).__name__)
                    return gevonden[1]
                raise
            if len(_opslag) >= MAX_SLEUTELS:
                _opslag.clear()
            _opslag[sleutel] = (nu, resultaat)
            return resultaat

        return omhulsel

    return decorator
