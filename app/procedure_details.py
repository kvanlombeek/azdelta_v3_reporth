"""Detailformulier en snelle notitie per procedure van een ingreep (per procedure en zijde).

De popups "Details" en "Snelle notitie" in de tarificatie sturen per gekozen rij (procedure + zijde) hun details en notitie mee met het opslaan.
Ze komen op de rij(en) van `procedures_ingrepen_autoid` (kolommen `detailformulier`, `details`, `notitie`; zie `migraties/procedures_ingrepen_details.sql`).
Tot de go-live blijft het formulier van de hoofdprocedure ook in `ingrepen.details` en `ingrepen.detailformulier` staan ("spiegel"), want Retool,
de brief, de voorstellen (prefills) en de chat lezen die kolommen nog.

- `valideer()` controleert de invoer en hangt ze aan de procedurerijen (leest enkel; schrijven doet `opslag.bewaar`).
- `uit_rijen()` zet de opgeslagen rijen terug om voor het openen van een bestaande ingreep.
"""

from typing import Any

from app import detailformulier, generic_formulier, tarificatie
from app.formulier_override import formulier_voor
from app.opslag import OpslagFout, valideer_details
from app.sciensano import is_sciensano

MAX_NOTITIE = 2000


def _zijde_van(rij: dict) -> str:
    return tarificatie.ZIJDE_VAN_SNOMED.get(rij["lateraliteit"] or "", ["Geen"])[0]


async def _schoon(formulier: str, procedure_key: str, details: dict[str, Any]) -> dict:
    """De details van één rij, gecontroleerd door hetzelfde formulier als bij het gewone opslaan. `OpslagFout` bij een fout."""
    if formulier == generic_formulier.FORMULIER:
        return generic_formulier.valideer(await generic_formulier.formulier(procedure_key), details)
    f = detailformulier.FORMULIEREN.get(formulier)
    if f is None:
        raise OpslagFout("Onbekend detailformulier.")
    return valideer_details(f, details)  # type: ignore[arg-type]


async def valideer(invoer: list[dict] | None, rijen: dict, nieuw: bool) -> None:
    """Controleert de details en notities per (procedure, zijde) en hangt ze aan `rijen["procedures"]`.

    invoer: [{procedure_key, zijde, formulier, details, notitie}], of None als de client ze niet meestuurde: dan blijft wat er stond ongemoeid
    (`rijen["procedure_details"]` blijft None en `opslag.bewaar` neemt de bestaande over). `nieuw`: een nieuwe ingreep, waar een formulier dat naar
    Sciensano gaat altijd ingevuld moet zijn (bestaande ingrepen nooit).
    Zet ook `rijen["spiegel"]`: het formulier van de hoofdprocedure voor `ingrepen.details` (of `{"leeg": True, "beheerd": [...]}` als er geen meer is: dan wist `opslag.bewaar` enkel een kopie van een formulier uit `beheerd`).
    """
    rijen["procedure_details"] = None
    rijen["spiegel"] = None
    if invoer is None:
        return
    gekozen = {p["procedure_key"]: p for p in rijen["gekozen"]}
    zijden: dict[str, set[str]] = {}
    for r in rijen["procedures"]:
        zijden.setdefault(r["procedure_key"], set()).add(_zijde_van(r))

    per_rij: dict[tuple[str, str], dict] = {}
    for e in invoer:
        sleutel = (e["procedure_key"], e["zijde"])
        if e["procedure_key"] not in gekozen or e["zijde"] not in zijden.get(e["procedure_key"], set()):
            raise OpslagFout("De details horen bij een procedure of zijde die niet gekozen is.")
        if sleutel in per_rij:
            raise OpslagFout("Er staan twee keer details voor dezelfde procedure en zijde.")
        notitie = (e.get("notitie") or "").strip()
        if len(notitie) > MAX_NOTITIE:
            raise OpslagFout("De notitie is te lang.")
        formulier, details = None, None
        if e.get("details"):
            formulier = formulier_voor(e["procedure_key"], gekozen[e["procedure_key"]]["detail_formulier"])
            if not formulier or (e.get("formulier") and e["formulier"] != formulier):
                raise OpslagFout("Dit detailformulier hoort niet bij de procedure.")
            details = await _schoon(formulier, e["procedure_key"], e["details"]) or None
            if details is None:
                formulier = None
        per_rij[sleutel] = {"detailformulier": formulier, "details": details, "notitie": notitie or None}

    if nieuw:
        for key, p in gekozen.items():
            if not is_sciensano(formulier_voor(key, p["detail_formulier"])):
                continue
            for zijde in sorted(zijden.get(key, ())):
                if not (per_rij.get((key, zijde)) or {}).get("details"):
                    raise OpslagFout(f"Vul het detailformulier in van {p['procedure_name']} (verplicht bij een ingreep die naar Sciensano gaat).")

    leeg = {"detailformulier": None, "details": None, "notitie": None}
    for r in rijen["procedures"]:
        r.update(per_rij.get((r["procedure_key"], _zijde_van(r)), leeg))
    rijen["procedure_details"] = per_rij

    # Spiegel: de hoofdprocedure eerst, dan de andere rijen in volgorde; het eerste formulier met details.
    hoofd = rijen["ingreep"].get("procedure_key")
    kandidaten = sorted(rijen["procedures"], key=lambda r: r["procedure_key"] != hoofd)  # stabiel: de volgorde blijft binnen de groepen
    gekozen_rij = next((r for r in kandidaten if r.get("details")), None)
    rijen["spiegel"] = {"formulier": gekozen_rij["detailformulier"], "details": gekozen_rij["details"]} if gekozen_rij else {"leeg": True, "beheerd": [*detailformulier.FORMULIEREN, generic_formulier.FORMULIER]}


def uit_rijen(procedure_rijen: list[dict], ingreep: dict) -> list[dict]:
    """De opgeslagen details en notities per (procedure, zijde), voor het openen van een bestaande ingreep.

    Staat er op de rijen niets (een ingreep van vóór deze functie of uit Retool), dan krijgt de hoofdprocedure de details uit `ingrepen.details`
    en `ingrepen.detailformulier`. De frontend gebruikt ze enkel als het formulier bij de procedure past.
    """
    per: dict[tuple[str, str], dict] = {}
    volgorde: list[tuple[str, str]] = []
    for r in procedure_rijen:
        for zijde in tarificatie.ZIJDE_VAN_SNOMED.get(r["lateraliteit"] or "", ["Geen"]):
            sleutel = (r["procedure_key"], zijde)
            if sleutel not in per:
                per[sleutel] = {"procedure_key": r["procedure_key"], "zijde": zijde, "formulier": None, "details": {}, "notitie": None}
                volgorde.append(sleutel)
            e = per[sleutel]
            if not e["details"] and detailformulier.details_json(r.get("details")):
                e["formulier"], e["details"] = r.get("detailformulier"), detailformulier.details_json(r["details"])
            if not e["notitie"] and r.get("notitie"):
                e["notitie"] = r["notitie"]
    oud = detailformulier.details_json(ingreep.get("details"))
    if oud and not any(e["details"] for e in per.values()) and volgorde:
        hoofd = ingreep.get("procedure_key")
        sleutel = next((s for s in volgorde if s[0] == hoofd), volgorde[0])
        per[sleutel]["formulier"], per[sleutel]["details"] = ingreep.get("detailformulier"), oud
    return [per[s] for s in volgorde if per[s]["details"] or per[s]["notitie"]]
