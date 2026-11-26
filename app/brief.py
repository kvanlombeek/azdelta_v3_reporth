"""De AI-brief bij een ingreep: prompt opbouwen, Gemini aanroepen, brief bewaren.

De prompt is een lijst blokken (`blokken`). Dezelfde lijst gaat naar het model én naar het inspectiescherm, zodat wat de arts
(of Kasper) controleert exact is wat het model kreeg. `voorbereiden()` roept Gemini nooit aan.

TODO vóór een tweede ziekenhuis: anonimiseer de prompt via één centrale functie vóór `genereer()` (CLAUDE.md, privacy).
Voorlopig bewust niet: de geboortedatum gaat ongewijzigd mee.
"""

import asyncio

from app import brief_parsers as parsers, brief_voorbeelden as voorbeelden, db, detailformulier, generic_formulier, procedure_details
from app.brief_instructies import CORRECTIES_INSTRUCTIE, INSTRUCTIES
from app.cache import gecached
from app.config import settings
from app.tarificatie import _alle

INGREEP_SQL = "SELECT * FROM procedures_production.ingrepen WHERE ingreep_id = %(ingreep_id)s"

PATIENT_SQL = """
SELECT date_of_birth, gewicht, lengte, postcode, bmi, geslacht, asa_klasse
FROM procedures_production.patient
WHERE patient_id = %(patient_id)s
"""

PROCEDURES_SQL = """
SELECT procedure_key, procedure_name, description_snomed, snomed_code_main, lateraliteit, stralen, detailformulier, details, notitie
FROM procedures_production.procedures_ingrepen_autoid
WHERE ingreep_id = %(ingreep_id)s
ORDER BY procedure_id
"""

TARIEVEN_SQL = """
SELECT nomenclatuur, n_waarde, label_short_nl, lateraliteit, straal
FROM procedures_production.tarificaties_ingrepen_autoid
WHERE ingreep_id = %(ingreep_id)s
"""

BRIEF_SQL = """
SELECT aibrief, aibrief_origineel, date_entry
FROM procedures_production.aibrieven_ingrepen
WHERE ingreep_id = %(ingreep_id)s
ORDER BY date_entry DESC
LIMIT 1
"""

# Geen COALESCE met parameters: PostgreSQL kan het type dan niet afleiden (AmbiguousParameter). Python kiest de variant:
# met een nieuw AI-origineel wordt dat mee bewaard, zonder blijft het bestaande origineel staan (een nieuwe rij krijgt de brief als origineel).
#
# Eén rij per ingreep. De tabel is uniek op (patient_id, ingreep_id, procedure_key): veranderde de hoofdprocedure na het bewaren, dan gaf
# `ON CONFLICT` alleen een tweede rij voor dezelfde ingreep (6 gevallen in nov 2026). Daarom per ingreep: oudere rijen weg, de recentste
# bijwerken (ook de sleutel, met behoud van het origineel), en enkel als er niets was een nieuwe rij.
_OPRUIM_SQL = """
DELETE FROM procedures_production.aibrieven_ingrepen
WHERE ingreep_id = %(ingreep_id)s
  AND ctid <> (SELECT ctid FROM procedures_production.aibrieven_ingrepen WHERE ingreep_id = %(ingreep_id)s ORDER BY date_entry DESC LIMIT 1)
"""
_UPDATE_SQL = """
UPDATE procedures_production.aibrieven_ingrepen
SET patient_id = %(patient_id)s, procedure_key = %(procedure_key)s, domein = %(domein)s, date_entry = CURRENT_TIMESTAMP, aibrief = %(brief)s{origineel}
WHERE ingreep_id = %(ingreep_id)s
"""
UPDATE_MET_ORIGINEEL_SQL = _UPDATE_SQL.format(origineel=", aibrief_origineel = %(origineel)s")
UPDATE_ZONDER_ORIGINEEL_SQL = _UPDATE_SQL.format(origineel="")
_BEWAAR_SQL = """
INSERT INTO procedures_production.aibrieven_ingrepen
    (patient_id, ingreep_id, procedure_key, domein, date_entry, aibrief, aibrief_origineel, arts_email, type_ai_brief)
VALUES (%(patient_id)s, %(ingreep_id)s, %(procedure_key)s, %(domein)s, CURRENT_TIMESTAMP, %(brief)s,
        %(origineel)s, %(arts_email)s, 'selfLearning')
ON CONFLICT (patient_id, ingreep_id, procedure_key)
DO UPDATE SET date_entry = CURRENT_TIMESTAMP, domein = EXCLUDED.domein, aibrief = EXCLUDED.aibrief{origineel}
"""
BEWAAR_MET_ORIGINEEL_SQL = _BEWAAR_SQL.format(origineel=",\n              aibrief_origineel = EXCLUDED.aibrief_origineel")
BEWAAR_ZONDER_ORIGINEEL_SQL = _BEWAAR_SQL.format(origineel="")

MAX_BRIEF = 30000  # tekens
POGINGEN = 3  # zoals in Retool: bij een fout tot drie keer opnieuw, met een seconde pauze
GEMINI_TIMEOUT_MS = 30000
CACHE_SECONDEN = 600


class BriefFout(Exception):
    """Een fout die de arts mag lezen (de tekst bevat nooit patiëntgegevens)."""


_gemini = None


async def ingreep(ingreep_id: int) -> dict | None:
    rijen = await _alle(INGREEP_SQL, {"ingreep_id": ingreep_id})
    return rijen[0] if rijen else None


@gecached(CACHE_SECONDEN)
async def algemene_velden() -> dict[str, dict]:
    """Keuzelijsten van de `CA_*`-velden (alle domeinen)."""
    return parsers.algemene_velden(await _alle(detailformulier.ALGEMENE_VELDEN_SQL, {}))


def blok(sleutel: str, titel: str, tag: str, tekst: str, **extra) -> dict:
    return {"sleutel": sleutel, "titel": titel, "tag": tag, "tekst": tekst, **extra}


def genummerd(tag: str, teksten: list[str]) -> str:
    return "\n".join(f"<{tag}_{n}>\n{t}\n</{tag}_{n}>" for n, t in enumerate(teksten, 1))


def bouw_prompt(blokken: list[dict]) -> str:
    """De volledige prompt: elk blok tussen zijn tag, lege blokken weggelaten."""
    delen = [f"<{b['tag']}>\n{b['tekst']}\n</{b['tag']}>" for b in blokken if b["tekst"].strip()]
    return "<brief_prompt>\n" + "\n\n".join(delen) + "\n</brief_prompt>"


GEEN_EXTRA = {"mirror": None, "extras": [], "notities": []}
GEDEELD_UITLEG = "Eigen opmerkingen van de operateur, per procedure. Neem elke notitie inhoudelijk op in de brief, bij de procedure waar ze bij staat; laat er geen weg. Ze wegen zwaarder dan de voorbeeldbrieven."


def extra_rijen(procedures: list[dict], ingreep: dict) -> dict:
    """Wat er naast het formulier van de hoofdprocedure (`ingrepen.details`, de spiegel) nog is: de formulieren van de andere rijen
    (procedure + zijde) en de snelle notities. {"mirror": {naam, zijde} | None, "extras": [{naam, zijde, formulier, procedure_key, details}], "notities": [{naam, zijde, tekst}]}."""
    namen = {p["procedure_key"]: p["procedure_name"] for p in procedures}
    spiegel = detailformulier.details_json(ingreep.get("details"))
    mirror, extras, notities = None, [], []
    for e in procedure_details.uit_rijen(procedures, ingreep):
        info = {"naam": namen.get(e["procedure_key"]) or e["procedure_key"], "zijde": {"Links": "links", "Rechts": "rechts"}.get(e["zijde"], "")}
        if e["notitie"]:
            notities.append({**info, "tekst": e["notitie"]})
        if not e["details"]:
            continue
        if mirror is None and spiegel and e["details"] == spiegel and (e["formulier"] or None) == (ingreep.get("detailformulier") or None):
            mirror = info  # dit is het formulier dat al als hoofdformulier in de prompt zit
        elif e["formulier"] in detailformulier.FORMULIEREN or e["formulier"] == parsers.GENERIEK:
            extras.append({**info, "formulier": e["formulier"], "procedure_key": e["procedure_key"], "details": e["details"]})
    return {"mirror": mirror, "extras": extras, "notities": notities}


async def extra_opties(extra: dict) -> dict:
    """Voor elk extra formulier de keuzelijsten om de codes te vertalen (zoals voor het hoofdformulier)."""
    async def opties(e: dict) -> dict:
        if e["formulier"] == parsers.GENERIEK:
            return await generic_formulier.vertaalgegevens(e["procedure_key"])
        return await detailformulier.opties(e["formulier"])

    resultaten = await asyncio.gather(*(opties(e) for e in extra["extras"]))
    return {**extra, "extras": [{**e, "opties": o} for e, o in zip(extra["extras"], resultaten)]}


def _eigen(e: dict) -> set[str]:
    """De sleutels die een generiek extra formulier zelf vertaalt (die horen niet bij de gedeelde velden); een vast formulier heeft er geen."""
    return {v["sleutel"] for v in e.get("opties", {}).get("velden", [])} if e["formulier"] == parsers.GENERIEK else set()


def _plaats(info: dict | None) -> str:
    return f"{info['naam']}{' (' + info['zijde'] + ')' if info['zijde'] else ''}" if info else ""


def extra_blokken(extra: dict, algemeen: dict[str, dict], hoofd_aanwezig: bool) -> list[dict]:
    """Een detailblok per extra formulier (met de procedure en zijde erbij) en één blok met de snelle notities."""
    blokken = []
    meerdere = len(extra["extras"]) + (1 if hoofd_aanwezig else 0) >= 2
    for n, e in enumerate(extra["extras"], 1):
        details, opties = e["details"], e.get("opties", {})
        if e["formulier"] == parsers.GENERIEK:
            rijen = parsers.generic_rijen(details, opties.get("velden", []), opties.get("labels", {}), opties.get("vrije_tekst", ""))
        else:
            f = detailformulier.formulier_van(e["formulier"])
            voorvoegsels = (f.voorvoegsel, *f.extra_voorvoegsels) if f else ()
            rijen = parsers.detail_rijen(voorvoegsels, details, opties.get("velden", {}), opties.get("cementen", {})) if f else []
        # Wat per procedure verschilt (incisie, diagnose, …) hoort bij dit formulier; de gedeelde velden staan al bij de peroperatieve en postoperatieve blokken.
        rijen += parsers.algemene_rijen({k: w for k, w in parsers.eigen_algemene_details(details).items() if k not in _eigen(e)}, algemeen, postop=False)
        kop = [parsers.rij("procedure", "Procedure", _plaats(e), f"Procedure: {_plaats(e)}")] if meerdere else []
        tag = parsers.GENERIEK_TAG if e["formulier"] == parsers.GENERIEK else parsers.tag_van(e["formulier"])
        alle = kop + rijen
        blokken.append(blok(f"detail_extra_{n}", f"Detailformulier ({e['formulier']}) · {_plaats(e)}", tag, parsers.regels(alle), rijen=alle))
    if extra["notities"]:
        rijen = [parsers.rij("notitie", _plaats(x), x["tekst"], x["tekst"]) for x in extra["notities"]]
        tekst = GEDEELD_UITLEG + "\n" + parsers.regels(rijen)
        blokken.append(blok("notities", "Snelle notities van de arts", "snelle_notities", tekst, rijen=rijen))
    return blokken


def bouw_blokken(
    ingreep: dict, patient: dict | None, procedures: list[dict], tarieven: list[dict], algemeen: dict[str, dict],
    detail: dict, stijl: dict, selflearning: list[dict], correcties: list[dict], referenties: list[dict], extra: dict | None = None,
) -> list[dict]:
    """De blokken van de prompt, in de volgorde van Retool. `rijen` (gegevens) en `items` (voorbeelden) zijn enkel voor het scherm."""
    details = ingreep["details"] if isinstance(ingreep["details"], dict) else {}
    formulier = ingreep["detailformulier"]
    patient_r = parsers.patient_rijen(patient, ingreep["domein"], ingreep["date_procedure"])
    ingreep_r = parsers.ingreep_rijen(ingreep)
    procedure_r = parsers.procedure_rijen(procedures)
    tarief_r = parsers.tarificatie_rijen(tarieven)
    generiek = formulier == parsers.GENERIEK
    if generiek:
        detail_r = parsers.generic_rijen(details, detail["velden"], detail["labels"], detail["vrije_tekst"])
    else:
        f = detailformulier.formulier_van(formulier or "")
        voorvoegsels = (f.voorvoegsel, *f.extra_voorvoegsels) if f else ()
        detail_r = parsers.detail_rijen(voorvoegsels, details, detail.get("velden", {}), detail.get("cementen", {})) if f else []
    blokken = [blok("instructies", "Instructies voor het AI-model", "instructies", INSTRUCTIES)]
    if correcties:
        blokken += [
            blok("correcties_instructie", "Hoe het model de correcties gebruikt", "ai_correcties_instructie", CORRECTIES_INSTRUCTIE),
            blok(
                "correcties", "Correcties van de arts", "ai_correcties",
                genummerd("correctie", [f"vervangen:\n{c['vervangen']}\n\ndoor:\n{c['door']}" for c in correcties]), items=correcties,
            ),
        ]
    # De `CA_*`-velden (anesthesie, incisie, postop…) worden voor elk formulier apart vertaald, zoals in Retool. Velden die het generieke
    # formulier zelf kent (bv. `CA_RECONSTRUCTION_TYPE`) staan al in het detailblok: niet nog eens.
    eigen = {v["sleutel"] for v in detail["velden"]} if generiek else set()
    algemene_details = {k: w for k, w in details.items() if k not in eigen}
    # Extra formulieren (andere rijen van de ingreep): hun gedeelde velden (anesthesie, postoperatief, …) gaan één keer mee, de eerste met een waarde wint.
    extra = extra or GEEN_EXTRA
    algemene_details = parsers.gedeelde_details(algemene_details, [{k: w for k, w in e["details"].items() if k not in _eigen(e)} for e in extra["extras"]])
    perop_r = parsers.algemene_rijen(algemene_details, algemeen, postop=False)
    postop_r = parsers.algemene_rijen(algemene_details, algemeen, postop=True)
    blokken += [
        blok("patient", "Patiënt", "patient_informatie", parsers.regels(patient_r), rijen=patient_r),
        blok("ingreep", "Ingreep, procedures en tarificatie", "ingreep_informatie", parsers.ingreep_tekst(ingreep_r, procedure_r, tarief_r), rijen=ingreep_r + procedure_r + tarief_r),
        blok("perop", "Peroperatieve details", "peroperatieve_details", parsers.regels(perop_r), rijen=perop_r),
    ]
    if generiek or formulier in detailformulier.FORMULIEREN:
        tag = parsers.GENERIEK_TAG if generiek else parsers.tag_van(formulier)
        if extra["mirror"] and detail_r and len(extra["extras"]) >= 1:  # meerdere formulieren: het model moet weten bij welke procedure en zijde dit hoort
            detail_r = [parsers.rij("procedure", "Procedure", _plaats(extra["mirror"]), f"Procedure: {_plaats(extra['mirror'])}")] + detail_r
        blokken.append(blok("detail", f"Detailformulier ({formulier})", tag, parsers.regels(detail_r), rijen=detail_r))
    blokken += extra_blokken(extra, algemeen, hoofd_aanwezig=bool(detail_r))
    blokken.append(blok("postop", "Postoperatieve instructies", "postoperatieve_instructies", parsers.regels(postop_r), rijen=postop_r))
    if selflearning:
        blokken.append(blok(
            "selflearning", "Recente brieven van de arts", "selflearningbrieven",
            genummerd("selflearningbrief", [b["tekst"] for b in selflearning]), items=selflearning,
        ))
    blokken.append(blok("stijl", "Stijlbrief van de arts", "stijlbrief", stijl["tekst"], info=stijl["bron"]))
    blokken.append(blok(
        "voorbeelden", "Medische referentiebrieven (Contentful)", "voorbeeldbrieven",
        genummerd("voorbeeldbrief", [b["tekst"] for b in referenties]), items=referenties,
    ))
    return blokken


def waarschuwingen_van(ingreep: dict, blokken: list[dict], contentful_fout: bool, referenties: list[dict]) -> list[str]:
    """Wat de arts of Kasper moet weten voor het genereren. Nooit patiëntgegevens in de tekst."""
    w = []
    rijen = [r for b in blokken for r in b.get("rijen", [])]
    onbekend = sum(r["status"] == parsers.ONBEKEND for r in rijen)  # onvertaalde velden staan rood op het inspectiescherm, geen aparte waarschuwing
    if onbekend:
        w.append(f"{onbekend} veld(en) horen niet bij de keuzelijsten van deze procedure: het model krijgt daar de technische naam en de ruwe waarde.")
    formulier = ingreep["detailformulier"]
    if formulier and formulier not in detailformulier.FORMULIEREN and formulier != parsers.GENERIEK:
        w.append(f"Het detailformulier {formulier} kan v3 nog niet vertalen: die gegevens ontbreken in de brief.")
    if contentful_fout:
        w.append("De voorbeeldbrieven uit Contentful konden niet worden opgehaald. Genereren is uitgeschakeld.")
    elif not referenties:
        w.append("Er zijn geen medische referentiebrieven in Contentful voor dit domein.")
    return w


def spiegel_procedure_key(procedures: list[dict], ingreep: dict) -> str | None:
    """De procedure waar het formulier in `ingrepen.details` (de spiegel) bij hoort.

    Meestal de hoofdprocedure, maar heeft die geen formulier, dan komt de spiegel van een andere rij (zie `procedure_details.valideer`). Het generieke
    formulier vertaalt per procedure (velden en keuzelijsten), dus de vertaling moet die procedure gebruiken en niet blind de hoofdprocedure.
    Een ingreep van vóór de details per rij (of uit Retool) heeft geen rijdetails: dan is het de hoofdprocedure.
    """
    hoofd = ingreep["procedure_key"]
    spiegel = detailformulier.details_json(ingreep.get("details"))
    if not spiegel:
        return hoofd
    passend = [e["procedure_key"] for e in procedure_details.uit_rijen(procedures, ingreep)
               if e["details"] == spiegel and (e["formulier"] or None) == (ingreep.get("detailformulier") or None)]
    return hoofd if hoofd in passend or not passend else passend[0]


async def voorbereiden(ingreep: dict, ortho_group: str) -> dict:
    """Alles wat het model zou krijgen, zonder Gemini aan te roepen."""
    ingreep_id, arts = ingreep["ingreep_id"], ingreep["arts_email"] or ""
    id_ = {"ingreep_id": ingreep_id}
    domein = ingreep["domein"]
    procedures_rijen = await _alle(PROCEDURES_SQL, id_)  # eerst: de vertaling van het generieke formulier hangt af van welke procedure de spiegel levert
    if ingreep["detailformulier"] in detailformulier.FORMULIEREN:
        opties = detailformulier.opties(ingreep["detailformulier"])
    elif ingreep["detailformulier"] == parsers.GENERIEK:
        opties = generic_formulier.vertaalgegevens(spiegel_procedure_key(procedures_rijen, ingreep))
    else:
        opties = asyncio.sleep(0, {})
    if settings.demo_mode:
        # De demo-arts is gedeeld door alle bezoekers: geen persoonlijke stijl en geen eerdere brieven of correcties van anderen.
        persoonlijk = (asyncio.sleep(0, {"tekst": voorbeelden.STANDAARD_STIJLBRIEF, "bron": "standaard"}), asyncio.sleep(0, []), asyncio.sleep(0, []))
    else:
        persoonlijk = (
            voorbeelden.stijlbrief(arts),
            voorbeelden.selflearning_brieven(arts, ortho_group, ingreep["procedure_key"], domein, ingreep_id),
            voorbeelden.correcties(arts, ortho_group, domein, ingreep_id),
        )
    # Alles is onafhankelijk van elkaar: tegelijk ophalen (de verbindingspool regelt de wachtrij).
    patient_r, procedures, tarieven, algemeen, detail, stijl, leer, corr, contentful, bestaand_r = await asyncio.gather(
        _alle(PATIENT_SQL, {"patient_id": ingreep["patient_id"]}),
        asyncio.sleep(0, procedures_rijen),
        _alle(TARIEVEN_SQL, id_),
        algemene_velden(),
        opties,
        *persoonlijk,
        voorbeelden.contentful_brieven(domein or ""),
        _alle(BRIEF_SQL, id_),
        return_exceptions=True,
    )
    for resultaat in (patient_r, procedures, tarieven, algemeen, detail, stijl, leer, corr, bestaand_r):
        if isinstance(resultaat, BaseException):
            raise resultaat  # een databasefout: de route meldt "database niet bereikbaar"
    patient = (patient_r or [None])[0]
    bestaand = (bestaand_r or [None])[0]
    contentful_fout = isinstance(contentful, voorbeelden.ContentfulFout)
    if isinstance(contentful, BaseException) and not contentful_fout:
        raise contentful
    referenties = [] if contentful_fout else voorbeelden.kies_referentiebrieven(contentful, ingreep["procedure_key"], ingreep_id)
    extra = await extra_opties(extra_rijen(procedures, ingreep))  # alleen database-aanroepen als er extra formulieren zijn
    blokken = bouw_blokken(ingreep, patient, procedures, tarieven, algemeen, detail, stijl, leer, corr, referenties, extra)
    prompt = bouw_prompt(blokken)
    return {
        "blokken": blokken,
        "prompt": prompt,
        "tekens": len(prompt),
        "waarschuwingen": waarschuwingen_van(ingreep, blokken, contentful_fout, referenties),
        "kan_genereren": not contentful_fout,
        "bestaande_brief": bestaand and {
            "tekst": bestaand["aibrief"], "origineel": bestaand["aibrief_origineel"], "datum": bestaand["date_entry"].date().isoformat(),
        },
    }


async def bewaarde_brief(ingreep_id: int) -> dict | None:
    """{tekst, datum} van de bewaarde brief, of None. Licht: bouwt de prompt niet op (voor een brief inline bekijken)."""
    rij = (await _alle(BRIEF_SQL, {"ingreep_id": ingreep_id}) or [None])[0]
    if rij is None or not (rij["aibrief"] or "").strip():
        return None
    return {"tekst": rij["aibrief"], "datum": rij["date_entry"].date().isoformat()}


async def genereer(prompt: str) -> str:
    """Laat Gemini de brief schrijven (zelfde instellingen als in Retool). Raises BriefFout."""
    global _gemini
    if not settings.gemini_api_key:
        raise BriefFout("Gemini is niet ingesteld (GEMINI_API_KEY).")
    from google import genai
    from google.genai import types

    if _gemini is None:
        _gemini = genai.Client(api_key=settings.gemini_api_key, http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_MS))
    config = types.GenerateContentConfig(top_p=0.1, thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW))
    laatste: Exception | None = None
    for poging in range(POGINGEN):
        try:
            antwoord = await _gemini.aio.models.generate_content(model=settings.gemini_brief_model, contents=prompt, config=config)
            brief = (antwoord.text or "").strip()
            if brief:
                return brief
            laatste = BriefFout("leeg antwoord")
        except Exception as fout:  # netwerk, quota, time-out: opnieuw proberen
            laatste = fout
        if poging < POGINGEN - 1:
            await asyncio.sleep(1)
    raise BriefFout(f"Het AI-model gaf geen brief terug ({type(laatste).__name__}). Probeer het opnieuw.")


async def bewaar(ingreep: dict, brief: str, origineel: str | None) -> None:
    """Bewaart de (bewerkte) brief. `origineel` = de AI-tekst bij een nieuwe generatie; anders blijft het bestaande origineel staan."""
    brief = brief.strip()
    if not ingreep["procedure_key"]:
        raise BriefFout("Deze ingreep heeft nog geen hoofdprocedure. Open eerst de tarificatie.")
    if not brief or len(brief) > MAX_BRIEF or (origineel is not None and len(origineel) > MAX_BRIEF):
        raise BriefFout("De brief is leeg of te lang.")
    params = {
        "patient_id": ingreep["patient_id"], "ingreep_id": ingreep["ingreep_id"], "procedure_key": ingreep["procedure_key"],
        "domein": ingreep["domein"], "brief": brief, "origineel": origineel or brief, "arts_email": ingreep["arts_email"],
    }
    async with db.pool.connection(timeout=5) as conn:
        async with conn.transaction():
            await conn.execute(_OPRUIM_SQL, params)
            bijgewerkt = await conn.execute(UPDATE_MET_ORIGINEEL_SQL if origineel else UPDATE_ZONDER_ORIGINEEL_SQL, params)
            if bijgewerkt.rowcount == 0:  # nog geen brief voor deze ingreep
                await conn.execute(BEWAAR_MET_ORIGINEEL_SQL if origineel else BEWAAR_ZONDER_ORIGINEEL_SQL, params)
