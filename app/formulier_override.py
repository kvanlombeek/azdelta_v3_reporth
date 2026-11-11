"""Tijdelijke koppeling procedure -> detailformulier in code, vóór `curated_form_fields.procedures.detail_formulier` in de database aangepast is.

Zodra de database voor deze procedures `_3DuimCMC` bevat (en `ingrepen.detailformulier` van de historische ingrepen niet meer `Algemeen` is),
kan dit bestand weg: `formulier_voor` geeft dan dezelfde waarde als de database en `app/procedures.py` en `app/detailformulier.py`
gebruiken het niet meer nodig.
"""

OVERRIDES: dict[str, str] = {
    "239478005": "_3DuimCMC",  # CMC - Duim prothese
    "609176006_THUMB_1": "_3DuimCMC",  # CMC I revisie: component
    "609176006_THUMB_INSERT": "_3DuimCMC",  # CMC I revisie: insertwissel
    "609176006_THUMB_TOT": "_3DuimCMC",  # CMC I revisie: totale vervanging
}


def formulier_voor(procedure_key: str | None, uit_database: str | None) -> str | None:
    """Het detailformulier van een procedure: de override in code, anders de waarde uit de database."""
    return OVERRIDES.get(procedure_key or "", uit_database)
