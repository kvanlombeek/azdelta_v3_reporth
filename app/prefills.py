"""Voorinvulling van detailformulieren: de courante waarden van de arts, met de groep als terugval.

Per veld wordt de meest gekozen waarde uit de eigen ingrepen van de arts (zelfde `procedure_key`) voorgesteld,
mits die vaak en duidelijk genoeg voorkomt. Anders de meest gekozen waarde van alle artsen van de groep.
Enkel lezen. Ingrepen van artsen buiten de groep tellen nooit mee (isolatie per ziekenhuis/groep).
"""

from collections import Counter

from app.tarificatie import _alle

MAANDEN = 12
MIN_AANTAL = 3  # een waarde moet minstens zo vaak gekozen zijn...
MIN_AANDEEL = 0.5  # ...en bij méér dan de helft van de keren dat het veld ingevuld werd
MIN_INGREEP_ID = 1000  # lagere ids zijn testregistraties (zoals in Retool)

BRON_ARTS = "arts"
BRON_GROEP = "groep"

# `ingrepen.details` is jsonb; de filter op de sleutel houdt de resultaten tot dit formulier beperkt.
INGREPEN_SQL = """
SELECT lower(arts_email) AS arts_email, details
FROM procedures_production.ingrepen
WHERE procedure_key = %(procedure_key)s
  AND lower(arts_email) = ANY(%(emails)s)
  AND ingreep_id > %(min_id)s
  AND date_procedure >= (now() - make_interval(months => %(maanden)s))::date
  AND details ? %(kenmerk)s
"""


def _normaal(waarde) -> str | tuple[str, ...] | None:
    """Vergelijkbare vorm van een opgeslagen waarde; None voor leeg of onbekend. Lijsten worden gesorteerd."""
    if isinstance(waarde, str):
        return waarde.strip() or None
    if isinstance(waarde, list):
        items = sorted({w.strip() for w in waarde if isinstance(w, str) and w.strip()})
        return tuple(items) or None
    return None


def _meest_courant(waarden: list) -> str | tuple[str, ...] | None:
    """De waarde die vaak én duidelijk genoeg voorkomt, anders None."""
    if not waarden:
        return None
    waarde, aantal = Counter(waarden).most_common(1)[0]
    return waarde if aantal >= MIN_AANTAL and aantal / len(waarden) > MIN_AANDEEL else None


def bereken(rijen: list[dict], arts_email: str, voorvoegsel: str | tuple[str, ...]) -> dict[str, dict]:
    """{opslagsleutel: {"waarde": str | list[str], "bron": "arts" | "groep"}} uit eerdere ingrepen.

    `rijen`: `arts_email` en `details` van de ingrepen van de groep met dezelfde procedure_key.
    Enkel sleutels met het formuliervoorvoegsel (bv. `_3KnieTKP_`) komen in aanmerking.
    """
    arts_email = arts_email.lower()
    per_veld: dict[str, tuple[list, list]] = {}  # sleutel -> (waarden van de arts, waarden van de groep)
    for rij in rijen:
        if not isinstance(rij["details"], dict):
            continue
        eigen = (rij["arts_email"] or "").lower() == arts_email
        for sleutel, ruw in rij["details"].items():
            waarde = _normaal(ruw)
            if waarde is None or not sleutel.startswith(voorvoegsel):
                continue
            arts_waarden, groep_waarden = per_veld.setdefault(sleutel, ([], []))
            groep_waarden.append(waarde)
            if eigen:
                arts_waarden.append(waarde)

    uit: dict[str, dict] = {}
    for sleutel, (arts_waarden, groep_waarden) in per_veld.items():
        for bron, waarden in ((BRON_ARTS, arts_waarden), (BRON_GROEP, groep_waarden)):
            gekozen = _meest_courant(waarden)
            if gekozen is not None:
                uit[sleutel] = {"waarde": list(gekozen) if isinstance(gekozen, tuple) else gekozen, "bron": bron}
                break
    return uit


async def voor_formulier(procedure_key: str | None, arts_email: str, groep_emails: list[str], voorvoegsel: str | tuple[str, ...], kenmerk: str) -> dict[str, dict]:
    """Voorstellen voor een nieuw detailformulier. `kenmerk`: een sleutel die in elk ingevuld formulier staat."""
    if not procedure_key:
        return {}
    rijen = await _alle(
        INGREPEN_SQL,
        {"procedure_key": procedure_key, "emails": [e.lower() for e in groep_emails], "min_id": MIN_INGREEP_ID, "maanden": MAANDEN, "kenmerk": kenmerk},
    )
    return bereken(rijen, arts_email, voorvoegsel)
