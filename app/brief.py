"""De AI-brief bij een ingreep: prompt opbouwen, Gemini aanroepen, brief bewaren.

De prompt is een lijst blokken (`blokken`). Dezelfde lijst gaat naar het model én naar het inspectiescherm, zodat wat de arts
(of Kasper) controleert exact is wat het model kreeg. `voorbereiden()` roept Gemini nooit aan.

TODO vóór een tweede ziekenhuis: anonimiseer de prompt via één centrale functie vóór `genereer()` (CLAUDE.md, privacy).
Voorlopig bewust niet: de geboortedatum gaat ongewijzigd mee.
"""

import asyncio
import time

from app import brief_parsers as parsers, brief_voorbeelden as voorbeelden, db, detailformulier
from app.brief_instructies import CORRECTIES_INSTRUCTIE, INSTRUCTIES
from app.config import ORTHO_GROUP, settings
from app.tarificatie import _alle

INGREEP_SQL = "SELECT * FROM procedures_production.ingrepen WHERE ingreep_id = %(ingreep_id)s"

PATIENT_SQL = """
SELECT date_of_birth, gewicht, lengte, postcode, bmi, geslacht, asa_klasse
FROM procedures_production.patient
WHERE patient_id = %(patient_id)s
"""

PROCEDURES_SQL = """
SELECT procedure_key, procedure_name, description_snomed, snomed_code_main, lateraliteit, stralen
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

BEWAAR_SQL = """
INSERT INTO procedures_production.aibrieven_ingrepen
    (patient_id, ingreep_id, procedure_key, domein, date_entry, aibrief, aibrief_origineel, arts_email, type_ai_brief)
VALUES (%(patient_id)s, %(ingreep_id)s, %(procedure_key)s, %(domein)s, CURRENT_TIMESTAMP, %(brief)s,
        COALESCE(%(origineel)s, %(brief)s), %(arts_email)s, 'selfLearning')
ON CONFLICT (patient_id, ingreep_id, procedure_key)
DO UPDATE SET date_entry = CURRENT_TIMESTAMP, domein = EXCLUDED.domein, aibrief = EXCLUDED.aibrief,
              aibrief_origineel = COALESCE(%(origineel)s, aibrieven_ingrepen.aibrief_origineel)
"""

MAX_BRIEF = 30000  # tekens
POGINGEN = 3  # zoals in Retool: bij een fout tot drie keer opnieuw, met een seconde pauze
GEMINI_TIMEOUT_MS = 30000
CACHE_SECONDEN = 600


class BriefFout(Exception):
    """Een fout die de arts mag lezen (de tekst bevat nooit patiëntgegevens)."""


_algemeen: tuple[float, dict] | None = None
_gemini = None


async def ingreep(ingreep_id: int) -> dict | None:
    rijen = await _alle(INGREEP_SQL, {"ingreep_id": ingreep_id})
    return rijen[0] if rijen else None


async def algemene_velden() -> dict[str, dict]:
    """Keuzelijsten van de `CA_*`-velden (alle domeinen), tien minuten in het geheugen."""
    global _algemeen
    nu = time.monotonic()
    if _algemeen and nu - _algemeen[0] < CACHE_SECONDEN:
        return _algemeen[1]
    velden = parsers.algemene_velden(await _alle(detailformulier.ALGEMENE_VELDEN_SQL, {}))
    _algemeen = (nu, velden)
    return velden


def blok(sleutel: str, titel: str, tag: str, tekst: str, **extra) -> dict:
    return {"sleutel": sleutel, "titel": titel, "tag": tag, "tekst": tekst, **extra}


def genummerd(tag: str, teksten: list[str]) -> str:
    return "\n".join(f"<{tag}_{n}>\n{t}\n</{tag}_{n}>" for n, t in enumerate(teksten, 1))


def bouw_prompt(blokken: list[dict]) -> str:
    """De volledige prompt: elk blok tussen zijn tag, lege blokken weggelaten."""
    delen = [f"<{b['tag']}>\n{b['tekst']}\n</{b['tag']}>" for b in blokken if b["tekst"].strip()]
    return "<brief_prompt>\n" + "\n\n".join(delen) + "\n</brief_prompt>"


def bouw_blokken(
    ingreep: dict, patient: dict | None, procedures: list[dict], tarieven: list[dict], algemeen: dict[str, dict],
    detail: dict, stijl: dict, selflearning: list[dict], correcties: list[dict], referenties: list[dict],
) -> list[dict]:
    """De blokken van de prompt, in de volgorde van Retool. `rijen` (gegevens) en `items` (voorbeelden) zijn enkel voor het scherm."""
    details = ingreep["details"] if isinstance(ingreep["details"], dict) else {}
    formulier = ingreep["detailformulier"]
    patient_r = parsers.patient_rijen(patient, ingreep["domein"], ingreep["date_procedure"])
    ingreep_r = parsers.ingreep_rijen(ingreep)
    procedure_r = parsers.procedure_rijen(procedures)
    tarief_r = parsers.tarificatie_rijen(tarieven)
    detail_r = parsers.detail_rijen(formulier, details, detail.get("velden", {}), detail.get("cementen", {}))
    blokken = [blok("instructies", "Instructies voor het AI-model", "instructies", INSTRUCTIES)]
    if correcties:
        blokken += [
            blok("correcties_instructie", "Hoe het model de correcties gebruikt", "ai_correcties_instructie", CORRECTIES_INSTRUCTIE),
            blok(
                "correcties", "Correcties van de arts", "ai_correcties",
                genummerd("correctie", [f"vervangen:\n{c['vervangen']}\n\ndoor:\n{c['door']}" for c in correcties]), items=correcties,
            ),
        ]
    perop_r = parsers.algemene_rijen(details, algemeen, postop=False)
    postop_r = parsers.algemene_rijen(details, algemeen, postop=True)
    blokken += [
        blok("patient", "Patiënt", "patient_informatie", parsers.regels(patient_r), rijen=patient_r),
        blok("ingreep", "Ingreep, procedures en tarificatie", "ingreep_informatie", parsers.ingreep_tekst(ingreep_r, procedure_r, tarief_r), rijen=ingreep_r + procedure_r + tarief_r),
        blok("perop", "Peroperatieve details", "peroperatieve_details", parsers.regels(perop_r), rijen=perop_r),
    ]
    if formulier in parsers.DETAILFORMULIEREN:
        tag = parsers.DETAILFORMULIEREN[formulier][1]
        blokken.append(blok("detail", f"Detailformulier ({formulier})", tag, parsers.regels(detail_r), rijen=detail_r))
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
    onvertaald = sum(r["status"] == parsers.ONVERTAALD for r in rijen)
    genegeerd = sum(r["status"] == parsers.GENEGEERD for r in rijen)
    if onvertaald:
        w.append(f"{onvertaald} veld(en) zijn niet vertaald: het model krijgt daar nog een code of technische naam.")
    if genegeerd:
        w.append(f"{genegeerd} veld(en) hebben een waarde maar gaan niet naar het model (onbekend in de keuzelijsten).")
    formulier = ingreep["detailformulier"]
    if formulier and formulier not in parsers.DETAILFORMULIEREN:
        w.append(f"Het detailformulier {formulier} kan v3 nog niet vertalen: die gegevens ontbreken in de brief.")
    if contentful_fout:
        w.append("De voorbeeldbrieven uit Contentful konden niet worden opgehaald. Genereren is uitgeschakeld.")
    elif not referenties:
        w.append("Er zijn geen medische referentiebrieven in Contentful voor dit domein.")
    return w


async def voorbereiden(ingreep: dict) -> dict:
    """Alles wat het model zou krijgen, zonder Gemini aan te roepen."""
    ingreep_id, arts = ingreep["ingreep_id"], ingreep["arts_email"] or ""
    id_ = {"ingreep_id": ingreep_id}
    patient = (await _alle(PATIENT_SQL, {"patient_id": ingreep["patient_id"]}) or [None])[0]
    procedures = await _alle(PROCEDURES_SQL, id_)
    tarieven = await _alle(TARIEVEN_SQL, id_)
    algemeen = await algemene_velden()
    detail = await detailformulier.opties_knie_tkp() if ingreep["detailformulier"] == detailformulier.FORMULIER_KNIE_TKP else {}
    stijl = await voorbeelden.stijlbrief(arts)
    leer = await voorbeelden.selflearning_brieven(arts, ORTHO_GROUP, ingreep["procedure_key"], ingreep["domein"], ingreep_id)
    corr = await voorbeelden.correcties(arts, ORTHO_GROUP, ingreep["domein"], ingreep_id)
    contentful_fout = False
    try:
        referenties = voorbeelden.kies_referentiebrieven(await voorbeelden.contentful_brieven(ingreep["domein"] or ""), ingreep["procedure_key"], ingreep_id)
    except voorbeelden.ContentfulFout:
        referenties, contentful_fout = [], True
    blokken = bouw_blokken(ingreep, patient, procedures, tarieven, algemeen, detail, stijl, leer, corr, referenties)
    prompt = bouw_prompt(blokken)
    bestaand = (await _alle(BRIEF_SQL, id_) or [None])[0]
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
        "domein": ingreep["domein"], "brief": brief, "origineel": origineel, "arts_email": ingreep["arts_email"],
    }
    async with db.pool.connection(timeout=5) as conn:
        await conn.execute(BEWAAR_SQL, params)
