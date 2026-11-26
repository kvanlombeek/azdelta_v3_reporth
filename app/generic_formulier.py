"""Generiek detailformulier (`_3GenericDetailForm`): de velden komen per `procedure_key` uit `curated_form_fields.generic_proc`
(velden) en `generic_options` (keuzelijsten), niet uit een vaste configuratie in de frontend.

Hier: de metadata ophalen en normaliseren (`required`, `field_type`, `visible_if`, `required_if`, `default_value`, opties).
De metadata is referentiedata zonder ingreep of patiënt en wordt dus gecached. Rijen met een `email_adres` (persoonlijke
aanpassingen van één arts, nu 1 rij) laten we voorlopig weg.
"""

import json
import logging

from app import tarificatie
from app.cache import gecached
from app.opslag import OpslagFout
from app.generic_regels import ParseFout, is_waar, koppel_naam, koppel_velden, parse_conditie

log = logging.getLogger("reporth.generic")

FORMULIER = "_3GenericDetailForm"
VRIJE_TEKST = "_3GenericDetail_T_ExtraInfo"  # vaste sleutel van het vrije-tekstveld; staat niet in generic_proc
CACHE_SECONDEN = 600
SECTIES = ("diagnose", "techniek", "postop")
SOORTEN = {"single_select", "multi_select", "textarea", "switch", "text", "number"}
VERPLICHT_WAARDEN = {"y", "yes", "true", "1"}
JA_WAARDEN = {"1", "yes", "true", "ja", "y"}
PLACEHOLDER_AFBEELDING = "https://jouw-domein"
# Externe afbeeldingen in `generic_options.image_url` die we zelf hosten (geen externe links in v3); bestanden in `frontend/public/classificaties/`.
LOKALE_AFBEELDINGEN = {"https://i.imgur.com/FL9bbk8.png": "/classificaties/mayo.png"}  # Mayo-FJD, proximale humerusfractuur
GEEN_VOLGORDE = 10**9

VELDEN_SQL = """
SELECT fields, technical_names, "order", field_type, required, options_key, section, default_value, visible_if,
       required_if, layout_column, options_parent_technical_name, subsection, subsection_order
FROM curated_form_fields.generic_proc
WHERE %(procedure_key)s = ANY(string_to_array(replace(procedure_key, ' ', ''), ','))
  AND coalesce(email_adres, '') = ''
"""

OPTIES_SQL = """
SELECT options_key, label, value, "order", procedure_key, enabled, parent_value, extra_info, image_url
FROM curated_form_fields.generic_options
WHERE options_key = ANY(%(sleutels)s) AND coalesce(email_adres, '') = ''
"""


LABELS_SQL = """
SELECT options_key, label, value, procedure_key, enabled
FROM curated_form_fields.generic_options
WHERE options_key = ANY(%(sleutels)s) AND coalesce(email_adres, '') = ''
"""


def _volgorde(waarde) -> int:
    try:
        return int(str(waarde).strip())
    except (TypeError, ValueError):
        return GEEN_VOLGORDE


def _lijst(tekst: str | None) -> list[str]:
    return [d for d in (x.strip() for x in (tekst or "").split(",")) if d]


def is_verplicht(waarde: str | None) -> bool:
    """`required` heeft in de tabel meerdere schrijfwijzen (Y/N, true/false, leeg)."""
    return (waarde or "").strip().lower() in VERPLICHT_WAARDEN


def soort(field_type: str | None) -> str:
    """`switch` en `text_input` komen in kleine letters en in een alternatieve naam voor."""
    t = (field_type or "").strip().lower()
    if t == "text_input":
        t = "text"
    return t if t in SOORTEN else "text"


def standaardwaarde(tekst: str | None, veldsoort: str):
    """De `default_value` als waarde van het formulier: lijst voor multi_select, tekst voor single_select, boolean voor switch, getal voor number."""
    t = (tekst or "").strip()
    if not t:
        return None
    delen: list[str] | None = None
    if t.startswith("[") and t.endswith("]"):
        try:
            gelezen = json.loads(t)
            if isinstance(gelezen, list):
                delen = [str(d) for d in gelezen]
        except ValueError:
            pass
    if veldsoort == "multi_select":
        return delen if delen is not None else _lijst(t)
    if delen is None:
        eerste = t
    else:
        eerste = delen[0] if delen else ""
    if veldsoort == "switch":
        return eerste.strip().lower() in JA_WAARDEN
    if veldsoort == "number":
        try:
            getal = float(eerste.replace(",", "."))
        except ValueError:
            return None
        return int(getal) if getal.is_integer() else getal
    return eerste or None


def _voorwaarde(tekst: str | None, sleutel: str, fouten: list[str]):
    try:
        return parse_conditie(tekst)
    except ParseFout:
        fouten.append(sleutel)
        return None  # onbekende schrijfwijze: het veld blijft zichtbaar (en niet verplicht) i.p.v. onterecht te verdwijnen


def bouw_opties(rijen: list[dict], procedure_key: str) -> dict[str, list[dict]]:
    """{options_key: [{waarde, label, ouder_waarde, afbeelding, extra}]}: enkel actieve opties van deze procedure."""
    uit: dict[str, list[dict]] = {}
    gezien: set[tuple] = set()
    for r in sorted(rijen, key=lambda r: _volgorde(r["order"])):
        if (r["enabled"] or "").strip().lower() == "false":
            continue
        scope = _lijst(r["procedure_key"])
        if scope and procedure_key not in scope:
            continue
        ouder = (r["parent_value"] or "").strip() or None
        sleutel = (r["options_key"], r["value"], ouder)
        if sleutel in gezien:
            continue
        gezien.add(sleutel)
        afbeelding = (r["image_url"] or "").strip()
        uit.setdefault(r["options_key"], []).append(
            {
                "waarde": r["value"],
                "label": r["label"],
                "ouder_waarde": ouder,
                "afbeelding": None if not afbeelding or afbeelding.startswith(PLACEHOLDER_AFBEELDING) else LOKALE_AFBEELDINGEN.get(afbeelding, afbeelding),
                "extra": (r["extra_info"] or "").strip() or None,
            }
        )
    return uit


def bouw_velden(rijen: list[dict], opties: dict[str, list[dict]]) -> tuple[list[dict], list[str]]:
    """De velden van de procedure, gesorteerd op sectie en volgorde. Geeft ook de velden met een onbekende voorwaarde terug.

    Bij dubbele technische namen wint de eerste rij (op volgorde): een sleutel in `details` kan maar één waarde hebben.
    Een verplicht keuzeveld zonder opties kan niemand invullen en telt daarom niet als verplicht (`zonder_opties`).
    """
    velden: list[dict] = []
    gezien: set[str] = set()
    fouten: list[str] = []
    for r in sorted(rijen, key=lambda r: (SECTIES.index(r["section"]) if r["section"] in SECTIES else len(SECTIES), _volgorde(r["order"]))):
        sleutel = (r["technical_names"] or "").strip()
        if not sleutel or sleutel in gezien or r["section"] not in SECTIES:
            continue
        gezien.add(sleutel)
        veldsoort = soort(r["field_type"])
        keuze = veldsoort in ("single_select", "multi_select")
        zonder_opties = keuze and not opties.get(r["options_key"])
        velden.append(
            {
                "sleutel": sleutel,
                "label": r["fields"],
                "sectie": r["section"],
                "subsectie": (r["subsection"] or "").strip() or None,
                "subsectie_volgorde": r["subsection_order"],
                "kolom": 2 if r["layout_column"] == 2 else 1,
                "volgorde": r["order"],
                "soort": veldsoort,
                "verplicht": is_verplicht(r["required"]) and not zonder_opties,
                "verplicht_als": _voorwaarde(r["required_if"], sleutel, fouten),
                "zichtbaar_als": _voorwaarde(r["visible_if"], sleutel, fouten),
                "opties_sleutel": r["options_key"] if keuze else None,
                "ouder": (r["options_parent_technical_name"] or "").strip() or None,
                "standaard": standaardwaarde(r["default_value"], veldsoort),
                "zonder_opties": zonder_opties,
            }
        )
    sleutels = {v["sleutel"] for v in velden}
    for v in velden:
        v["zichtbaar_als"] = koppel_velden(v["zichtbaar_als"], sleutels)
        v["verplicht_als"] = koppel_velden(v["verplicht_als"], sleutels)
        v["ouder"] = koppel_naam(v["ouder"], sleutels) if v["ouder"] else None
    return velden, fouten


def leeg_formulier(procedure_key: str | None) -> dict:
    """Een procedure zonder velden (of een ingreep zonder procedure): enkel de vrije tekst."""
    return {"procedure_key": procedure_key, "velden": [], "opties": {}, "vrije_tekst": VRIJE_TEKST}


def bouw_labels(rijen: list[dict], procedure_key: str) -> dict[str, dict[str, str]]:
    """{options_key: {waarde: label}} voor de vertaling naar de AI-brief.

    Anders dan `bouw_opties` ook uitgeschakelde opties en opties van andere procedures: een bewaarde waarde moet vertaalbaar blijven
    als de lijst later wijzigt. Actieve opties van deze procedure gaan voor; de eerste vermelding wint.
    """
    def rang(r: dict) -> int:
        scope = _lijst(r["procedure_key"])
        actief = (r["enabled"] or "").strip().lower() != "false"
        return 0 if actief and (not scope or procedure_key in scope) else 1 if actief else 2

    uit: dict[str, dict[str, str]] = {}
    for r in sorted(rijen, key=rang):
        if r["label"] is not None and r["value"] is not None:
            uit.setdefault(r["options_key"], {}).setdefault(str(r["value"]), str(r["label"]).strip())
    return uit


@gecached(CACHE_SECONDEN)
async def vertaalgegevens(procedure_key: str | None) -> dict:
    """Wat de AI-brief nodig heeft om de bewaarde waarden te vertalen: de velden (op volgorde) en de labels van de keuzelijsten."""
    if not procedure_key:
        return {"velden": [], "labels": {}, "vrije_tekst": VRIJE_TEKST}
    f = await formulier(procedure_key)
    sleutels = sorted({v["opties_sleutel"] for v in f["velden"] if v["opties_sleutel"]})
    rijen = await tarificatie._alle(LABELS_SQL, {"sleutels": sleutels}) if sleutels else []
    return {"velden": f["velden"], "labels": bouw_labels(rijen, procedure_key), "vrije_tekst": f["vrije_tekst"]}


@gecached(CACHE_SECONDEN)
async def formulier(procedure_key: str) -> dict:
    """De velden en keuzelijsten voor een procedure. Leeg als de procedure geen velden heeft (dan toont het scherm enkel de vrije tekst)."""
    veldrijen = await tarificatie._alle(VELDEN_SQL, {"procedure_key": procedure_key})
    sleutels = sorted({r["options_key"] for r in veldrijen if r["options_key"]})
    optierijen = await tarificatie._alle(OPTIES_SQL, {"sleutels": sleutels}) if sleutels else []
    opties = bouw_opties(optierijen, procedure_key)
    velden, fouten = bouw_velden(veldrijen, opties)
    if fouten:
        log.warning("generic_proc: voorwaarde in onbekende schrijfwijze procedure_key=%s velden=%s", procedure_key, ",".join(fouten))
    gebruikt = {v["opties_sleutel"] for v in velden if v["opties_sleutel"]}
    return {**leeg_formulier(procedure_key), "velden": velden, "opties": {k: o for k, o in opties.items() if k in gebruikt}}


# --- Opslaan: opruimen en controleren (de frontend doet hetzelfde live, zie frontend/src/formulieren/generiek.ts) ---

MAX_TEKST = 2000
MAX_VRIJE_TEKST = 5000
MAX_LIJST = 100


def is_leeg(waarde) -> bool:
    return waarde is None or waarde is False or waarde == [] or (isinstance(waarde, str) and not waarde.strip())


def toegelaten_opties(veld: dict, opties: list[dict], details: dict) -> list[dict]:
    """De opties die bij de waarde van het ouderveld horen: een optie zonder `ouder_waarde` geldt altijd."""
    if not veld["ouder"]:
        return opties
    ouder = details.get(veld["ouder"])
    huidig = [str(w).strip() for w in (ouder if isinstance(ouder, list) else [] if is_leeg(ouder) else [ouder])]
    return [o for o in opties if o["ouder_waarde"] is None or o["ouder_waarde"] in huidig]


def opschonen(formulier: dict, details: dict) -> dict:
    """Houdt enkel de waarden over die in het formulier zichtbaar zijn: een verborgen veld verliest zijn waarde, en een keuze die
    geen optie (meer) is van haar veld ook (kernregel: wat de arts niet kan zien of kiezen, wordt niet bewaard; dat vangt o.a. verouderde
    standaardwaarden uit `generic_proc`, en een keuzeveld zonder enige optie houdt dus nooit een waarde). Dat herhaalt tot er niets meer
    verandert, want een verborgen veld kan een ander verbergen."""
    per_sleutel = {v["sleutel"]: v for v in formulier["velden"]}
    huidig = {k: w for k, w in details.items() if (k in per_sleutel or k == formulier["vrije_tekst"]) and not is_leeg(w)}
    for _ in range(10):
        nieuw = {}
        for sleutel, waarde in huidig.items():
            veld = per_sleutel.get(sleutel)
            if veld is None:
                nieuw[sleutel] = waarde
                continue
            if not is_waar(veld["zichtbaar_als"], huidig):
                continue
            if veld["opties_sleutel"]:  # een keuzeveld (single/multi_select)
                toegelaten = {o["waarde"] for o in toegelaten_opties(veld, formulier["opties"].get(veld["opties_sleutel"], []), huidig)}
                if isinstance(waarde, list):
                    waarde = [w for w in waarde if w in toegelaten]
                elif waarde not in toegelaten:
                    waarde = None
                if is_leeg(waarde):
                    continue
            nieuw[sleutel] = waarde
        if nieuw == huidig:
            break
        huidig = nieuw
    return huidig


def ontbrekend(formulier: dict, details: dict) -> list[str]:
    """De labels van zichtbare verplichte velden zonder waarde. Een schakelaar kan niet 'ontbreken' (uit is een antwoord)."""
    uit = []
    for veld in formulier["velden"]:
        if veld["soort"] == "switch" or veld["zonder_opties"] or not is_waar(veld["zichtbaar_als"], details):
            continue
        if (veld["verplicht"] or is_waar(veld["verplicht_als"], details, standaard=False)) and is_leeg(details.get(veld["sleutel"])):
            uit.append(veld["label"] or veld["sleutel"])
    return uit


def _controleer_type(sleutel: str, soort_veld: str | None, waarde):
    if soort_veld == "multi_select":
        ok = isinstance(waarde, list) and len(waarde) <= MAX_LIJST and all(isinstance(w, str) and len(w) <= 200 for w in waarde)
    elif soort_veld == "switch":
        ok = isinstance(waarde, bool)
    elif soort_veld == "number":
        ok = isinstance(waarde, (int, float)) and not isinstance(waarde, bool) and abs(waarde) < 1e12
    else:  # single_select, text, textarea en de vrije tekst
        limiet = MAX_VRIJE_TEKST if soort_veld is None else MAX_TEKST
        ok = isinstance(waarde, str) and len(waarde) <= limiet
    if not ok:
        raise OpslagFout("Ongeldige waarde in het detailformulier.")


def valideer(formulier: dict, details: dict) -> dict:
    """De te bewaren details: enkel bekende sleutels met een waarde van het juiste type, zonder verborgen velden, en met alle
    verplichte velden ingevuld. `OpslagFout` (422) bij een onbekende sleutel, een fout type of een ontbrekend verplicht veld."""
    if len(details) > 400:
        raise OpslagFout("Te veel velden.")
    soorten = {v["sleutel"]: v["soort"] for v in formulier["velden"]}
    for sleutel, waarde in details.items():
        if sleutel != formulier["vrije_tekst"] and sleutel not in soorten:
            raise OpslagFout("Ongeldig veld in het detailformulier.")
        if not is_leeg(waarde):
            _controleer_type(sleutel, soorten.get(sleutel), waarde)
    schoon = opschonen(formulier, details)
    fout = ontbrekend(formulier, schoon)
    if fout:
        raise OpslagFout(f"Verplicht: {', '.join(fout[:5])}{' …' if len(fout) > 5 else ''}")
    return schoon
