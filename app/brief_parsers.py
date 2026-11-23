"""Vertaalt de opgeslagen gegevens van een ingreep naar tekst die het AI-model begrijpt.

In `ingrepen.details` staan codes (`_3KnieTKP_CD_IMPLANT: '466873001'`); het model heeft er niets aan. Elke functie hier is zuiver
(geen database): de gegevens en keuzelijsten komen als argument binnen. Het resultaat is een lijst rijen die zowel de tekst voor het
model als de ruwe bron voor het inspectiescherm bevat:

    {"veld", "label", "ruw", "ai", "status"}   status: ok | onvertaald | onbekend

- `onvertaald`: de tekst voor het model bevat nog een code of technische naam (de vertaling ontbreekt).
- `onbekend`: het veld zelf is onbekend (niet in de keuzelijsten van deze procedure): het model krijgt de technische naam en de ruwe waarde.

Alles wat ingevuld is, gaat naar het model; de statussen laten enkel zien waar de vertaling ontbreekt.
"""

import json
import re
from datetime import date, datetime

from app.tarificatie import ZIJDE_VAN_SNOMED

OK, ONVERTAALD, ONBEKEND = "ok", "onvertaald", "onbekend"

# Het keuzeveld "Andere": de vrije tekst staat in het veld met `_OTH` erachter.
ANDERE = "74964007"

# Tag in de prompt van het detailformulier. Knie-TKP behoudt de tag van Retool; de andere formulieren krijgen er een afgeleid van hun naam.
TAGS = {"_3KnieTKP": "knie_tkp_details"}


def tag_van(formulier: str) -> str:
    """`_3HeupTHP` -> `heup_thp_details`."""
    if formulier in TAGS:
        return TAGS[formulier]
    naam = re.sub(r"^_\d*", "", formulier)
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", naam).lower() + "_details"


# Velden die bij alle procedures van één ingreep dezelfde zijn (zie frontend/src/formulieren/gedeeld.ts): anesthesie, positionering, garrot en het
# postoperatieve blok. Staan ze in meerdere formulieren van de ingreep, dan gaan ze één keer naar het model (de eerste met een waarde wint).
GEDEELD = re.compile(r"^CA_(ANESTESIE|DECUBITUS|GARROT)(_OTH)?$")


def kale_naam(sleutel: str) -> str:
    """`_3KnieTKP_CA_ANESTESIE` -> `CA_ANESTESIE` (zoals `algemene_rijen`)."""
    return re.sub(r"2$", "", sleutel[sleutel.find("CA_"):])


def is_gedeeld(naam: str) -> bool:
    return bool(GEDEELD.match(naam)) or naam.startswith("CA_POSTOP_")


def gedeelde_details(details: dict, anderen: list[dict]) -> dict:
    """De details van het eerste formulier, aangevuld met de gedeelde `CA_*`-velden van de andere formulieren die er nog niet in staan."""
    uit = dict(details)
    gezien = {kale_naam(k) for k, w in uit.items() if "CA_" in k and not leeg(w)}
    for d in anderen:
        for sleutel, waarde in d.items():
            if "CA_" not in sleutel or leeg(waarde):
                continue
            naam = kale_naam(sleutel)
            if naam in gezien or not is_gedeeld(naam):
                continue
            uit[sleutel] = waarde
            gezien.add(naam)
    return uit


def eigen_algemene_details(details: dict) -> dict:
    """De `CA_*`-velden die per procedure verschillen (incisie, diagnose, portals, beschrijving): die blijven bij het formulier van die procedure."""
    return {k: w for k, w in details.items() if "CA_" in k and not is_gedeeld(kale_naam(k))}


# Het generieke formulier (velden uit `generic_proc`): geen voorvoegsel; één tag voor alles, zoals in Retool.
GENERIEK, GENERIEK_TAG = "_3GenericDetailForm", "generic_form_details"

# Velden die niet in `curated_form_fields.thptkp` staan maar wel in het knie-TKP-formulier (zelfde labels als het formulier).
EXTRA_LABELS = {
    "TX_DIAGS_OTH": "Andere diagnose", "TX_KNEE_TKP_NAME_OTH": "Andere prothese", "EXTRA_INFO_DIAGNOSE": "Extra informatie diagnose",
    "TX_ExtraInfo": "Extra informatie", "TX_OPDETAILS_OTH": "Extra details operatie", "TX_TPE_ROBOT_OTH": "Ander type robot",
    "RG_REVISIE": "Revisie", "TX_FEMO_SIZE_OTH": "Andere maat femoraal", "TX_TIB_SIZE_OTH": "Andere maat tibiaal", "TX_PTR_SIZE_OTH": "Andere maat patellair",
}

# Patiënt: enkel deze kolommen, in deze volgorde. BMI alleen waar het voor de ingreep telt.
PATIENT_VELDEN = ("date_of_birth", "gewicht", "lengte", "postcode", "bmi", "geslacht", "asa_klasse")
BMI_DOMEINEN = {"Knie", "Rug", "Heup"}

# Ingreep: alles behalve deze kolommen (interne ID's, e-mail, technische velden).
INGREEP_NIET = {
    "cd_ltrlty", "campus_code", "date_entry", "patient_id", "procedure_id", "ingreep_id", "opname_id", "cd_comorb", "procedures",
    "details", "arts_email", "imported", "user_retool", "tarificatie", "arts_riziv_nummer", "assistent_interne_nummer",
    "tmp_uuid", "detailformulier", "procedure_key",
}


def rij(veld: str, label: str, ruw, ai: str, status: str = OK) -> dict:
    return {"veld": veld, "label": label, "ruw": tekst(ruw), "ai": ai, "status": status}


def tekst(waarde) -> str:
    """Een waarde als tekst: lijsten komma-gescheiden, objecten als JSON, True/False als ja/nee."""
    if waarde is None:
        return ""
    if isinstance(waarde, bool):
        return "ja" if waarde else "nee"
    if isinstance(waarde, (list, tuple)):
        return ", ".join(tekst(w) for w in waarde)
    if isinstance(waarde, (dict, set)):
        return json.dumps(waarde, ensure_ascii=False, default=str)
    if isinstance(waarde, datetime):
        return waarde.date().isoformat()  # YYYY-MM-DD; het tijdstip doet er niet toe
    if isinstance(waarde, date):
        return waarde.isoformat()
    return str(waarde).strip()


def leeg(waarde) -> bool:
    """Niets ingevuld: ontbrekend, leeg, enkel spaties, of een lijst zonder ingevulde waarden (`['']`)."""
    if isinstance(waarde, (list, tuple)):
        return all(leeg(w) for w in waarde)
    return waarde is None or waarde is False or waarde == {} or (isinstance(waarde, str) and not waarde.strip())


def regels(rijen: list[dict]) -> str:
    """De tekst voor het model: één regel `label: waarde` per rij."""
    return "\n".join(f"{r['label']}: {r['ai']}" for r in rijen if r["ai"] != "")


# --- Patiënt en ingreep ---


def patient_rijen(patient: dict | None, domein: str | None, datum: date | None) -> list[dict]:
    if not patient:
        return []
    rijen = []
    for veld in PATIENT_VELDEN:
        waarde = patient.get(veld)
        if leeg(waarde) or (veld == "bmi" and domein not in BMI_DOMEINEN):
            continue
        rijen.append(rij(veld, veld, waarde, tekst(waarde)))
    geboorte = patient.get("date_of_birth")
    if geboorte and datum:
        geboorte = geboorte.date() if hasattr(geboorte, "date") else geboorte
        jaren = datum.year - geboorte.year - ((datum.month, datum.day) < (geboorte.month, geboorte.day))
        rijen.append(rij("leeftijd", "leeftijd", jaren, str(jaren)))
    return rijen


# Velden die enkel meegaan als hun vlag aan staat (niet-actief veld = geen waarde, ook niet in oude rijen waar de tekst bleef staan).
AFHANKELIJK_VAN = {"infectie_informatie": "infectie", "infectie_extra_tekst": "infectie", "markering_tekst": "markering"}


def _aan(waarde) -> bool:
    return str(waarde).strip().lower() == "true"


def ingreep_rijen(ingreep: dict) -> list[dict]:
    rijen = []
    for veld, waarde in ingreep.items():
        if veld in INGREEP_NIET or leeg(waarde):
            continue
        if veld in AFHANKELIJK_VAN and not _aan(ingreep.get(AFHANKELIJK_VAN[veld])):
            continue
        # Een aantal ja/nee-kolommen zijn tekst ('false', 'Nee'): "nee" is geen informatie voor het model.
        if str(waarde).strip().lower() in ("false", "nee"):
            continue
        ai = "ja" if str(waarde).strip().lower() == "true" else tekst(waarde)
        rijen.append(rij(veld, veld, waarde, ai))
    return rijen


def procedure_rijen(procedures: list[dict]) -> list[dict]:
    """`1. naam - omschrijving | Snomed: code | Links | Stralen: straal3`, zoals in Retool."""
    uit = []
    for n, p in enumerate(procedures, 1):
        delen = [f"{n}. {p['procedure_name'] or 'Onbekende procedure'}"]
        if p.get("description_snomed"):
            delen[0] += f" - {p['description_snomed']}"
        if p.get("snomed_code_main"):
            delen.append(f"Snomed: {p['snomed_code_main']}")
        zijden = ZIJDE_VAN_SNOMED.get(p.get("lateraliteit") or "", [])
        delen += [z for z in zijden if z != "Geen"]
        if p.get("stralen"):
            delen.append(f"Stralen: {p['stralen']}")
        uit.append(rij(p["procedure_key"], f"procedure {n}", p["procedure_key"], " | ".join(delen)))
    return uit


def tarificatie_rijen(tarieven: list[dict]) -> list[dict]:
    uit = []
    for n, t in enumerate(tarieven, 1):
        zijde = t.get("lateraliteit") or ""
        zijde = " en ".join(ZIJDE_VAN_SNOMED[zijde]) if zijde in ZIJDE_VAN_SNOMED else zijde
        delen = [t["nomenclatuur"], t.get("n_waarde"), t.get("label_short_nl"), zijde, t.get("straal")]
        uit.append(rij(t["nomenclatuur"], f"tarificatie {n}", t["nomenclatuur"], f"{n}. " + " ".join(str(d) for d in delen if d)))
    return uit


def ingreep_tekst(rijen: list[dict], procedures: list[dict], tarieven: list[dict]) -> str:
    """Ingreepvelden, dan `Procedures:` en `Tarificaties:` als genummerde lijsten."""
    uit = regels(rijen) + "\n\nProcedures:\n"
    uit += "\n".join(p["ai"] for p in procedures) if procedures else "Geen procedures gevonden."
    if tarieven:
        uit += "\n\nTarificaties:\n" + "\n".join(t["ai"] for t in tarieven)
    return uit


# --- Vertaling van codes ---


def opties_map(opties: list[dict]) -> dict[str, str]:
    """[{label, waarde}] -> {waarde: label}; de eerste vermelding wint."""
    uit: dict[str, str] = {}
    for o in opties:
        if o.get("waarde") not in (None, "") and o.get("label") is not None:
            uit.setdefault(str(o["waarde"]), str(o["label"]).strip())
    return uit


def vertaal(waarde, opties: dict[str, str], andere: str = "") -> tuple[str, bool]:
    """(tekst voor het model, alles vertaald?). Zonder keuzelijst (`opties` leeg) is het vrije tekst: ongewijzigd en in orde."""
    delen = waarde if isinstance(waarde, list) else [waarde]
    if not opties:
        return tekst(delen), True
    uit, volledig = [], True
    for d in delen:
        d = tekst(d)
        if (d == ANDERE or d.endswith("_oth")) and andere:  # "Andere": code 74964007, bij huisarts `huisarts_oth`
            uit.append(andere)
        elif d in opties:
            uit.append(opties[d])
        else:
            uit.append(d)
            volledig = False
    return ", ".join(uit), volledig


def schoon_label(label: str | None) -> str:
    """`3.2 | Toegangsweg` -> `Toegangsweg`."""
    return re.sub(r"\s+", " ", re.sub(r"^\d+(\.\d+)*", "", (label or "").replace("|", " "))).strip(" .")


def algemene_velden(rijen: list[dict]) -> dict[str, dict]:
    """curated_form_fields.algemene_velden -> {veldnaam: {label, opties: {waarde: label}}}."""
    uit: dict[str, dict] = {}
    for r in rijen:
        if not r["fieldname"]:
            continue
        veld = uit.setdefault(r["fieldname"], {"label": r["fieldlabel"], "opties": {}})
        if r["optionvalue"] not in (None, "") and r["optionlabel"] is not None:
            veld["opties"].setdefault(str(r["optionvalue"]), str(r["optionlabel"]).strip())
    return uit


def _algemene_rij(sleutel: str, naam: str, waarde, details: dict, velden: dict[str, dict], vrije_tekst: dict[str, str]) -> dict:
    if naam in vrije_tekst:
        return rij(sleutel, vrije_tekst[naam], waarde, tekst(waarde))
    veld = velden.get(naam)
    if veld is None:
        return rij(sleutel, naam, waarde, tekst(waarde), ONBEKEND)  # veld uit een ander domein: het model krijgt de technische naam
    ai, volledig = vertaal(waarde, veld["opties"], tekst(details.get(sleutel + "_OTH")))
    return rij(sleutel, veld["label"] or naam, waarde, ai, OK if volledig else ONVERTAALD)


def algemene_rijen(details: dict, velden: dict[str, dict], *, postop: bool) -> list[dict]:
    """De `CA_*`-velden (anesthesie, incisie, postoperatieve instructies…): de peroperatieve of de postoperatieve (`CA_POSTOP*`).

    De sleutel in `details` heeft een voorvoegsel per formulier (`_3KnieTKP_CA_ANESTESIE`); de veldnaam begint bij `CA_`.
    """
    vrije_tekst = {"CA_POSTOP_INSTRUCTIES_GP_OTH": "Extra postop informatie"} if postop else {"CA_PROCEDURE_DETAILS": "Extra details"}
    uit = []
    for sleutel, waarde in details.items():
        if leeg(waarde) or "CA_" not in sleutel or ("CA_POSTOP" in sleutel) != postop:
            continue
        naam = re.sub(r"2$", "", sleutel[sleutel.find("CA_"):])
        r = _algemene_rij(sleutel, naam, waarde, details, velden, vrije_tekst)
        if r["status"] == ONBEKEND and naam.endswith("_OTH"):
            continue  # de vrije tekst bij "Andere" zit al in het hoofdveld
        uit.append(r)
    return uit


# Administratieve velden (operatienummer van de rug, `CD_BILL`): worden bewaard maar zijn geen medische inhoud voor de brief.
NIET_NAAR_BRIEF = {"CD_BILL"}


def detail_rijen(voorvoegsels: tuple[str, ...], details: dict, velden: dict[str, dict], cementen: dict[str, list[dict]]) -> list[dict]:
    """Een detailformulier (`_3KnieTKP`, `_3HeupTHP`, …): `voorvoegsels` = die van de sleutels in `details` (het eigen voorvoegsel eerst),
    `velden` = {technische naam: {label, opties}} uit `curated_form_fields`, `cementen` = {lijst: [{label, waarde}]}."""
    uit = []
    for sleutel, waarde in details.items():
        voorvoegsel = next((v for v in voorvoegsels if sleutel.startswith(v)), None)
        if voorvoegsel is None or leeg(waarde):
            continue
        naam = sleutel[len(voorvoegsel):]
        if naam.startswith("CA_"):
            continue  # anesthesie e.d.: staan bij de algemene velden
        if naam in NIET_NAAR_BRIEF:
            continue
        veld = velden.get(naam)
        opties = opties_map(veld["opties"]) if veld else {}
        if naam.endswith("_CEM_NO_AB"):
            opties = opties_map(cementen.get("CEMENT_NAME_83", [])) or opties
        elif naam.endswith("_CEM_AB"):
            opties = opties_map(cementen.get("CEMENT_NAME_81", [])) or opties
        label = schoon_label(veld["label"]) if veld and veld.get("label") else EXTRA_LABELS.get(naam)
        ai, volledig = vertaal(waarde, opties)
        if label is None:  # onbekend veld: het model krijgt de technische naam
            uit.append(rij(naam, naam, waarde, ai, ONVERTAALD))
        else:
            uit.append(rij(naam, label, waarde, ai, OK if volledig else ONVERTAALD))
    return uit


def generic_rijen(details: dict, velden: list[dict], labels: dict[str, dict[str, str]], vrije_tekst: str) -> list[dict]:
    """Het generieke formulier: `sectie label: waarde` per ingevuld veld, in de volgorde van het formulier, dan `Extra info: …`.

    `velden` = de velden van de procedure (sleutel, label, sectie, opties_sleutel), `labels` = {options_key: {waarde: label}}.
    De vrije tekst gaat ongewijzigd mee. Een sleutel zonder veld bij deze procedure (verouderd, of van een andere module) is `onbekend`: het model krijgt de technische naam en de ruwe waarde.
    """
    uit, bekend = [], {vrije_tekst}
    for veld in velden:
        sleutel = veld["sleutel"]
        bekend.add(sleutel)
        waarde = details.get(sleutel)
        if leeg(waarde):
            continue
        ai, volledig = vertaal(waarde, labels.get(veld["opties_sleutel"] or "", {}))
        uit.append(rij(sleutel, f"{veld['sectie']} {(veld['label'] or sleutel).strip()}", waarde, ai, OK if volledig else ONVERTAALD))
    for sleutel, waarde in details.items():
        # `CA_*` (anesthesie, incisie, postop…) vertaalt `algemene_rijen`, ook voor dit formulier; die meldt zelf wat onbekend is.
        if sleutel not in bekend and "CA_" not in sleutel and not leeg(waarde):
            uit.append(rij(sleutel, sleutel, waarde, tekst(waarde), ONBEKEND))
    if not leeg(details.get(vrije_tekst)):
        uit.append(rij(vrije_tekst, "Extra info", details[vrije_tekst], tekst(details[vrije_tekst])))
    return uit
