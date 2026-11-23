"""Chat met je data: Gemini met gereedschappen (function calling) over de ingrepen en brieven van de groep.

Het model rekent en telt niet zelf. Het kiest gereedschappen (`GEREEDSCHAPPEN`), Python voert ze uit via `chat_data` en `chat_embeddings`
(altijd binnen de groep van de gebruiker, nooit vrije SQL) en het model verwoordt het resultaat. Elke gereedschapsaanroep komt als bron
terug in het scherm ("Hoe is dit berekend"): filters, aantal ingrepen en de cijfers zelf.

Privacy: het model krijgt geen patiëntnummers of geboortedatums; ingrepen worden verwezen met het ingreepnummer, brieven gaan door `scrub`.
Ook de vraag van de arts wordt gescrubd. Er wordt niets gelogd in stdout; het logboek (`chat_logboek`) is een tabel voor admins.
"""

import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import AsyncIterator

from pydantic import ValidationError

from app import chat_data, chat_embeddings, procedures
from app.auth import log
from app.chat_data import ChatFilters
from app.config import settings
from app.db import fout_tekst

MAX_STAPPEN = 8  # gereedschapsrondes per vraag
MAX_TIJD = 150  # seconden per vraag
MAX_GESCHIEDENIS = 12  # eerdere berichten die meegaan
MAX_BERICHT = 4000
MAX_RESULTAAT = 60000  # tekens van een gereedschapsresultaat dat naar het model gaat
POGINGEN = 2
_gemini = None

SYSTEEMPROMPT = """Je bent de data-assistent van Reporth, voor orthopedisch chirurgen in België. Je beantwoordt vragen over de geregistreerde ingrepen en de operatieverslagen (AI-brieven) van de groep van de gebruiker. Antwoord in het Nederlands (Belgisch), kort en feitelijk.

Werkwijze:
- Je rekent nooit zelf. Aantallen, gemiddelden, medianen en verdelingen haal je altijd met `tel_en_aggregeer`. Rond af zoals het gereedschap het geeft.
- Procedures vind je met `zoek_procedures`: zoek eerst, kies dan de passende procedure_keys en geef die door als filter. Gebruik nooit een procedure_key die je niet van dat gereedschap kreeg. Staan er meerdere varianten (bv. primaire en revisie), neem dan alle passende, tenzij de vraag ze onderscheidt.
- Inhoud van de brieven (complicaties, techniek, verloop, vrije tekst) haal je met `zoek_brieven`; wil je een brief volledig lezen, gebruik `lees_brieven`. Citeer of vat enkel samen wat er echt in staat en verwijs naar het ingreepnummer.
- Een lijst of cohort van ingrepen geef je met `zoek_ingrepen`.
- Is de vraag onduidelijk op een manier die het antwoord verandert (welke periode? welke procedure?), stel dan één korte vraag. Anders kies je een redelijke interpretatie, zeg welke, en ga door.
- Vermeld bij elk cijfer de gebruikte filters (periode, procedures, arts) en het aantal ingrepen (n). Is n kleiner dan 10, zeg dan dat het weinig is. Heeft een deel van de ingrepen geen waarde (bv. geen geboortedatum), zeg dat.
- Verzin niets. Staat het niet in de data of kan geen gereedschap het geven, zeg dat dan duidelijk. Geef geen medisch advies.
- Verwijs naar een ingreep als #<nummer> (bv. #5012): dat wordt een link. Gebruik markdown: korte alinea's, opsommingen of een tabel voor verdelingen. Geen code, geen HTML.

Over de data:
- Een ingreep is één registratie van een arts en kan meerdere procedures hebben. "Mijn ingrepen" = filter `enkel_mijn_ingrepen`. Standaard geldt de hele groep.
- De registraties lopen van april 2025 tot vandaag. Een AI-brief bestaat enkel voor een deel van de ingrepen (ongeveer de helft); tellingen van ingrepen gebruiken alle ingrepen, brieven zijn enkel voor inhoudelijke vragen.
- Leeftijd is de leeftijd op de dag van de ingreep. Verblijf is Ambulant of Gehospitaliseerd. Zijde is Links, Rechts of Bilateraal.
- Je krijgt nooit patiëntnummers of geboortedatums en vraagt er ook niet naar.
"""

FILTERS_SCHEMA = {
    "type": "object",
    "description": "Alle voorwaarden gelden samen (EN). Laat weg wat niet van toepassing is.",
    "properties": {
        "van": {"type": "string", "description": "Eerste dag van de periode, YYYY-MM-DD."},
        "tot": {"type": "string", "description": "Laatste dag van de periode, YYYY-MM-DD."},
        "domeinen": {"type": "array", "items": {"type": "string"}, "description": "Domeinen, bv. Knie, Heup, Schouder, Hand/Pols."},
        "procedure_keys": {"type": "array", "items": {"type": "string"}, "description": "procedure_keys uit zoek_procedures."},
        "artsen": {"type": "array", "items": {"type": "string"}, "description": "Namen van artsen uit de groep."},
        "enkel_mijn_ingrepen": {"type": "boolean", "description": "Enkel de ingrepen van de gebruiker zelf."},
        "zijde": {"type": "string", "enum": ["Links", "Rechts", "Bilateraal"]},
        "verblijf": {"type": "string", "enum": ["Ambulant", "Gehospitaliseerd"]},
        "geslacht": {"type": "string", "enum": ["man", "vrouw"]},
        "leeftijd_min": {"type": "integer", "description": "Leeftijd bij de ingreep, ten minste."},
        "leeftijd_max": {"type": "integer", "description": "Leeftijd bij de ingreep, ten hoogste."},
        "revisie": {"type": "boolean"},
        "infectie": {"type": "boolean", "description": "Als infectie gemarkeerd is bij de ingreep."},
        "comorbiditeit": {"type": "string", "description": "Tekst die in de comorbiditeiten moet voorkomen, bv. diabetes."},
        "met_brief": {"type": "boolean", "description": "Enkel ingrepen mét (true) of zonder (false) AI-brief."},
    },
}

GEREEDSCHAPPEN = [
    {
        "name": "zoek_procedures",
        "description": "Zoekt procedures in de procedurelijst op naam of RIZIV-code en geeft procedure_key, naam en domein. Gebruik dit vóór je op een procedure filtert.",
        "parameters_json_schema": {"type": "object", "properties": {"tekst": {"type": "string", "description": "Bv. 'totale knieprothese' of 'meniscectomie'."}}, "required": ["tekst"]},
    },
    {
        "name": "tel_en_aggregeer",
        "description": "Telt ingrepen of berekent een gemiddelde/mediaan/minimum/maximum van leeftijd, gewicht, lengte of BMI, optioneel per groep. Dit is de enige bron voor cijfers.",
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "filters": FILTERS_SCHEMA,
                "metriek": {"type": "string", "enum": list(chat_data.METRIEKEN), "description": "aantal = aantal ingrepen."},
                "variabele": {"type": "string", "enum": list(chat_data.VARIABELEN), "description": "Nodig bij gemiddelde, mediaan, minimum, maximum."},
                "groepeer_per": {"type": "string", "enum": list(chat_data.GROEPERINGEN), "description": "Optioneel: een rij per waarde."},
            },
            "required": ["metriek"],
        },
    },
    {
        "name": "zoek_ingrepen",
        "description": "Geeft het aantal ingrepen van een cohort en de recentste ingrepen (nummer, datum, arts, procedures, leeftijd, geslacht).",
        "parameters_json_schema": {
            "type": "object",
            "properties": {"filters": FILTERS_SCHEMA, "max_resultaten": {"type": "integer", "description": "Standaard 25, maximaal 100."}},
        },
    },
    {
        "name": "zoek_brieven",
        "description": "Zoekt in de tekst van de operatieverslagen (AI-brieven) naar brieven die bij een vraag of onderwerp passen (complicaties, techniek, postoperatief verloop...). Geeft de gescrubde brieven met ingreepnummer.",
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "zoektekst": {"type": "string", "description": "Waar de brief over moet gaan, in gewone taal."},
                "filters": FILTERS_SCHEMA,
                "aantal": {"type": "integer", "description": "Standaard 8, maximaal 12."},
                "modus": {"type": "string", "enum": ["betekenis", "trefwoord"], "description": "betekenis (standaard) vindt ook synoniemen; trefwoord zoekt op de woorden zelf."},
            },
            "required": ["zoektekst"],
        },
    },
    {
        "name": "lees_brieven",
        "description": "Leest de volledige AI-brieven van maximaal 6 ingrepen (ingreepnummers uit eerdere resultaten).",
        "parameters_json_schema": {"type": "object", "properties": {"ingreep_ids": {"type": "array", "items": {"type": "integer"}}}, "required": ["ingreep_ids"]},
    },
]

TITELS = {
    "zoek_procedures": "Procedures opgezocht", "tel_en_aggregeer": "Geteld en berekend", "zoek_ingrepen": "Ingrepen opgezocht",
    "zoek_brieven": "Brieven doorzocht", "lees_brieven": "Brieven gelezen",
}
STATUS = {
    "zoek_procedures": "Procedures opzoeken…", "tel_en_aggregeer": "Cijfers berekenen…", "zoek_ingrepen": "Ingrepen opzoeken…",
    "zoek_brieven": "Brieven doorzoeken…", "lees_brieven": "Brieven lezen…",
}


@dataclass
class Context:
    """Wie vraagt en binnen welke groep. `emails`/`namen` zijn de artsen van de groep (zelfde als de rest van de API)."""

    groep: str
    emails: list[str]
    namen: dict[str, str]
    gebruiker: str
    gebruiker_naam: str
    domeinen: list[str]
    vandaag: str
    procedure_namen: dict[str, str] = field(default_factory=dict)  # uit zoek_procedures, voor de bronnen in het scherm
    vast_arts: str | None = None  # admin koos in het scherm één arts: alle gereedschappen blijven bij deze arts (in code afgedwongen)


@dataclass
class Verloop:
    """Wat er tijdens één vraag gebeurde; de API logt dit."""

    antwoord: str = ""
    bronnen: list[dict] = field(default_factory=list)
    tokens_in: int = 0
    tokens_uit: int = 0
    fout: str | None = None


def scrub_vraag(tekst: str) -> str:
    """Een patiëntnummer in de vraag gaat niet naar het model (en niet in het logboek)."""
    return chat_data.scrub(tekst[:MAX_BERICHT])


def systeemprompt(ctx: Context, cohort: dict | None) -> str:
    tekst = SYSTEEMPROMPT + f"\nVandaag is het {ctx.vandaag}. De gebruiker is {ctx.gebruiker_naam or 'een arts'}.\n"
    tekst += f"Domeinen in de data: {', '.join(ctx.domeinen)}.\n"
    tekst += f"Artsen van de groep: {', '.join(sorted(n for n in ctx.namen.values() if n))}.\n"
    if ctx.vast_arts:
        naam = ctx.namen.get(ctx.vast_arts, "de gekozen arts")
        tekst += (f"\nDe gebruiker koos in het scherm één arts: {naam}. Alle cijfers en lijsten gaan over de ingrepen van deze arts; 'mijn', 'zijn' en 'haar' "
                  f"betekenen deze arts. Je kunt geen andere arts of de hele groep bevragen: vraagt de gebruiker dat, zeg dan dat hij het bereik bovenaan "
                  f"op 'Hele groep' of een andere arts moet zetten.\n")
    if cohort:
        tekst += (f"\nDe gebruiker koos het bewaarde cohort '{cohort['naam']}'. Gebruik dit als basis voor je filters (voeg toe wat de vraag extra vraagt): "
                  f"{json.dumps(filters_naar_model(cohort['filters'], ctx), ensure_ascii=False)}\n")
    return tekst


def filters_naar_model(f: ChatFilters, ctx: Context) -> dict:
    """De filters in de vorm van het gereedschapsschema (artsen met naam)."""
    uit: dict = {}
    if f.van:
        uit["van"] = f.van.isoformat()
    if f.tot:
        uit["tot"] = f.tot.isoformat()
    if f.domeinen:
        uit["domeinen"] = f.domeinen
    if f.procedure_keys:
        uit["procedure_keys"] = f.procedure_keys
    if f.arts_emails:
        uit["artsen"] = [ctx.namen.get(e.lower(), e) for e in f.arts_emails]
    for sleutel, waarde in (("zijde", f.lateraliteit), ("verblijf", f.verblijf), ("geslacht", f.geslacht), ("leeftijd_min", f.leeftijd_min),
                            ("leeftijd_max", f.leeftijd_max), ("revisie", f.revisie), ("infectie", f.infectie), ("comorbiditeit", f.comorbiditeit),
                            ("met_brief", f.met_brief)):
        if waarde is not None:
            uit[sleutel] = waarde
    return uit


class GereedschapsFout(Exception):
    """Een fout die het model te zien krijgt (en kan herstellen)."""


def maak_filters(args: dict | None, ctx: Context) -> ChatFilters:
    """De filters van het model naar een gevalideerde `ChatFilters`. Raises GereedschapsFout met een uitleg voor het model."""
    args = {k: v for k, v in (args or {}).items() if v not in (None, "", [])}
    waarden: dict = {}
    for sleutel in ("van", "tot", "procedure_keys", "geslacht", "leeftijd_min", "leeftijd_max", "revisie", "infectie", "comorbiditeit", "met_brief", "verblijf"):
        if sleutel in args:
            waarden[sleutel] = args[sleutel]
    if "zijde" in args:
        waarden["lateraliteit"] = args["zijde"]
    if "domeinen" in args:
        waarden["domeinen"] = [kies_domein(d, ctx.domeinen) for d in args["domeinen"]]
    emails: list[str] = []
    if args.get("artsen"):
        emails, onbekend = chat_data.kies_artsen(ctx.namen, [str(a) for a in args["artsen"]])
        if onbekend:
            raise GereedschapsFout(f"Onbekende arts(en): {', '.join(onbekend)}. Artsen van de groep: {', '.join(sorted(n for n in ctx.namen.values() if n))}.")
    if args.get("enkel_mijn_ingrepen"):
        if ctx.gebruiker.lower() not in ctx.namen:
            raise GereedschapsFout("De gebruiker is zelf geen arts van de groep, dus 'mijn ingrepen' bestaat niet. Vraag welke arts bedoeld wordt.")
        emails = [ctx.gebruiker.lower()]
    if ctx.vast_arts:
        emails = [ctx.vast_arts]  # de keuze van de admin gaat voor op wat het model vroeg
    waarden["arts_emails"] = emails
    try:
        return ChatFilters(**waarden)
    except (ValidationError, TypeError) as exc:
        velden = ", ".join(sorted({str(f["loc"][0]) for f in exc.errors()})) if isinstance(exc, ValidationError) else "onbekend"
        raise GereedschapsFout(f"Ongeldige filter(s): {velden}. Controleer de waarden (datums als YYYY-MM-DD).")


def kies_domein(tekst: str, domeinen: list[str]) -> str:
    z = str(tekst).strip().casefold()
    exact = [d for d in domeinen if d.casefold() == z]
    deels = [d for d in domeinen if z and (d.casefold().startswith(z) or z in d.casefold())]
    gevonden = exact or deels
    if len(gevonden) != 1:
        raise GereedschapsFout(f"Onbekend of dubbelzinnig domein '{tekst}'. Kies uit: {', '.join(domeinen)}.")
    return gevonden[0]


async def voer_uit(naam: str, args: dict, ctx: Context) -> tuple[dict, dict | None]:
    """Voert één gereedschap uit. Geeft (wat het model krijgt, de bron voor het scherm of None)."""
    if naam == "zoek_procedures":
        gevonden = await procedures.zoek(str(args.get("tekst", "")).strip()[:200], None, 8)
        lijst = [{"procedure_key": r["procedure_key"], "naam": r["procedure_name"], "domein": r["domein"]} for r in gevonden["resultaten"]]
        ctx.procedure_namen.update({r["procedure_key"]: r["naam"] for r in lijst})
        return {"procedures": lijst}, {"naam": naam, "titel": TITELS[naam], "regels": [f"Gezocht: {args.get('tekst', '')}"], "procedures": lijst}

    if naam == "lees_brieven":
        ids = [int(i) for i in (args.get("ingreep_ids") or [])][:6]
        brieven = await chat_data.lees_brieven(ids, ctx.emails, ctx.namen) if ids else []
        return {"brieven": brieven}, {"naam": naam, "titel": TITELS[naam], "regels": [], "ingreep_ids": [b["ingreep_id"] for b in brieven]}

    f = maak_filters(args.get("filters"), ctx)
    regels = chat_data.beschrijf(f, ctx.namen, ctx.procedure_namen)
    bron = {"naam": naam, "titel": TITELS[naam], "regels": regels, "filters": json.loads(f.model_dump_json())}

    if naam == "tel_en_aggregeer":
        try:
            r = await chat_data.aggregeer(f, ctx.emails, ctx.namen, str(args.get("metriek", "aantal")), args.get("variabele"), args.get("groepeer_per"))
        except ValueError as fout:
            raise GereedschapsFout(str(fout))
        bron.update({"aantal": r["totaal_ingrepen_in_cohort"], "rijen": r["rijen"], "metriek": args.get("metriek"), "variabele": args.get("variabele"),
                     "groepeer_per": args.get("groepeer_per")})
        return r, bron

    if naam == "zoek_ingrepen":
        r = await chat_data.lijst(f, ctx.emails, ctx.namen, int(args.get("max_resultaten") or 25))
        bron.update({"aantal": r["totaal"], "ingrepen": r["ingrepen"]})
        return r, bron

    if naam == "zoek_brieven":
        tekst = chat_data.scrub(str(args.get("zoektekst", ""))[:500])
        r = await chat_embeddings.zoek(tekst, f, ctx.emails, ctx.namen, int(args.get("aantal") or 8), str(args.get("modus") or "betekenis"))
        bron.update({"aantal": r["aantal"], "regels": regels + [f"Gezocht naar: {tekst} ({r['modus']})"],
                     "brieven": [{"ingreep_id": b["ingreep_id"], "datum": b["datum"], "procedures": b["procedures"], "score": b["score"]} for b in r["brieven"]]})
        return r, bron

    raise GereedschapsFout(f"Onbekend gereedschap '{naam}'.")


def gemini():
    global _gemini
    if _gemini is None:
        from google import genai
        from google.genai import types

        _gemini = genai.Client(api_key=settings.gemini_api_key, http_options=types.HttpOptions(timeout=60000))
    return _gemini


def inhoud(geschiedenis: list[dict], vraag: str):
    """De eerdere berichten ({rol: 'gebruiker'|'assistent', tekst}) plus de nieuwe vraag als Gemini-inhoud. Eerdere tekst wordt opnieuw gescrubd:
    de client is niet te vertrouwen."""
    from google.genai import types

    delen = []
    for b in geschiedenis[-MAX_GESCHIEDENIS:]:
        tekst = scrub_vraag(str(b.get("tekst", "")))
        if tekst.strip():
            delen.append(types.Content(role="user" if b.get("rol") == "gebruiker" else "model", parts=[types.Part(text=tekst)]))
    delen.append(types.Content(role="user", parts=[types.Part(text=vraag)]))
    return delen


def resultaat_tekst(resultaat: dict) -> dict:
    """Een te groot resultaat wordt ingekort zodat het gesprek niet vol loopt."""
    tekst = json.dumps(resultaat, ensure_ascii=False, default=str)
    if len(tekst) <= MAX_RESULTAAT:
        return resultaat
    return {"opmerking": "Resultaat te groot, ingekort.", "begin": tekst[:MAX_RESULTAAT]}


async def beantwoord(ctx: Context, geschiedenis: list[dict], vraag: str, cohort: dict | None, verloop: Verloop) -> AsyncIterator[dict]:
    """Beantwoordt één vraag als stroom gebeurtenissen: status, tekst (delta), wis (de tekst van deze ronde vervalt: het model riep nog een
    gereedschap aan), bron (een gereedschapsaanroep voor 'Hoe is dit berekend') en fout. Vult `verloop` voor het logboek."""
    from google.genai import types

    if not settings.gemini_api_key:
        verloop.fout = "GeenSleutel"
        yield {"type": "fout", "tekst": "Gemini is niet ingesteld."}
        return
    config = types.GenerateContentConfig(
        system_instruction=systeemprompt(ctx, cohort),
        tools=[types.Tool(function_declarations=[types.FunctionDeclaration(**g) for g in GEREEDSCHAPPEN])],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
        top_p=0.3,
    )
    contents = inhoud(geschiedenis, vraag)
    einde = time.monotonic() + MAX_TIJD
    try:
        for stap in range(MAX_STAPPEN + 1):
            if time.monotonic() > einde:
                raise TimeoutError("tijdslimiet")
            delen: list = []
            aanroepen: list = []
            tekst_deze_ronde = ""
            gebruik = (0, 0)
            for poging in range(POGINGEN):
                try:
                    stroom = await gemini().aio.models.generate_content_stream(model=settings.gemini_chat_model, contents=contents, config=config)
                    async for brok in stroom:
                        if brok.usage_metadata:  # elke brok geeft het lopende totaal van deze ronde
                            gebruik = (brok.usage_metadata.prompt_token_count or 0, (brok.usage_metadata.candidates_token_count or 0) + (brok.usage_metadata.thoughts_token_count or 0))
                        kandidaat = brok.candidates[0] if brok.candidates else None
                        for deel in (kandidaat.content.parts or []) if kandidaat and kandidaat.content else []:
                            delen.append(deel)
                            if deel.function_call:
                                aanroepen.append(deel.function_call)
                            elif deel.text and not deel.thought:
                                tekst_deze_ronde += deel.text
                                verloop.antwoord += deel.text
                                yield {"type": "tekst", "delta": deel.text}
                    break
                except Exception:
                    # Opnieuw proberen kan enkel als er nog niets naar de gebruiker ging.
                    if poging == POGINGEN - 1 or tekst_deze_ronde:
                        raise
                    delen, aanroepen = [], []
                    await asyncio.sleep(1)
            verloop.tokens_in += gebruik[0]
            verloop.tokens_uit += gebruik[1]
            if not aanroepen:
                if not verloop.antwoord.strip():
                    raise RuntimeError("leeg antwoord")
                return
            if stap == MAX_STAPPEN:
                raise RuntimeError("te veel gereedschapsrondes")
            if tekst_deze_ronde:
                verloop.antwoord = verloop.antwoord[: -len(tekst_deze_ronde)]
                yield {"type": "wis"}
            contents.append(types.Content(role="model", parts=delen))  # bevat ook de 'thought signatures'
            antwoorden = []
            for aanroep in aanroepen:
                yield {"type": "status", "tekst": STATUS.get(aanroep.name, "Bezig…")}
                args = dict(aanroep.args or {})
                try:
                    resultaat, bron = await voer_uit(aanroep.name, args, ctx)
                except GereedschapsFout as fout:
                    resultaat, bron = {"fout": str(fout)}, None
                except Exception as exc:
                    log.warning("chatgereedschap mislukt naam=%s fout=%s", aanroep.name, fout_tekst(exc))
                    resultaat, bron = {"fout": "Dit gereedschap is even niet beschikbaar."}, None
                if bron:
                    verloop.bronnen.append(bron)
                    yield {"type": "bron", "bron": bron}
                antwoorden.append(types.Part.from_function_response(name=aanroep.name, response={"resultaat": resultaat_tekst(resultaat)}))
            contents.append(types.Content(role="user", parts=antwoorden))
    except Exception as exc:
        verloop.fout = type(exc).__name__
        log.warning("chat mislukt fout=%s", fout_tekst(exc))
        yield {"type": "fout", "tekst": "Het AI-model gaf geen antwoord. Probeer het opnieuw."}
