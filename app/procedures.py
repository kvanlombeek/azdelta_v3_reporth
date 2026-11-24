"""Procedures zoeken voor de tarificatie: semantisch (Gemini-embedding) + trigram + RIZIV-code.

Overgenomen uit azdelta_procedure_finder. Alles komt uit curated_form_fields.procedure_embeddings.
Enkel de zoektekst gaat naar Gemini (procedurewoorden, nooit patiëntgegevens); de zoektekst wordt niet gelogd.
"""

import math
import re

from psycopg.rows import dict_row

from app import db, planning_voorstellen
from app.formulier_override import formulier_voor
from app.sciensano import is_sciensano, is_verplicht
from app.cache import gecached
from app.config import settings

EMBED_MODEL = "gemini-embedding-001"
EMBED_DIM = 768
RRF_K = 60
CANDIDATES = 50
CODE_RE = re.compile(r"^[0-9.\-]{4,}$")
# Populariteit telt licht mee: score x (1 + gewicht x populariteit/5), dus max. +15%.
POPULARITY_WEIGHT = 0.15
# Zoeken met tekst: procedures van de regio van de planning tellen zwaarder (nooit een filter: andere regio's blijven vindbaar).
REGIO_VOORKEUR = 1.5
# Populariteit 0-5 op een log-schaal (~factor 3 per stap): 1-2, 3-9, 10-29, 30-99, >=100.
POPULARITY_STEPS = [1, 3, 10, 30, 100]

# Alleen de naam staat als regel "Procedure: ..." in search_text; een naam kan meerdere regels beslaan.
SEARCH_TEXT_FIELD = re.compile(r"^(Procedure|Type ingreep|Domein|Omschrijving|Details): ", re.M)

# Het domein-filter is optioneel (NULL = alle regio's); altijd als parameter, nooit in de SQL-tekst.
DOMEIN_FILTER = "(%(domein)s::text IS NULL OR domein = %(domein)s)"

SQL_CODE = f"""
    SELECT procedure_key,
           "nc_main_a" LIKE ANY(%(prefixes)s) AS match_a,
           "nc_main_h" LIKE ANY(%(prefixes)s) AS match_h,
           ("nc_main_a" = ANY(%(parts)s) OR "nc_main_h" = ANY(%(parts)s)) AS exact
    FROM curated_form_fields.procedure_embeddings
    WHERE ("nc_main_a" LIKE ANY(%(prefixes)s) OR "nc_main_h" LIKE ANY(%(prefixes)s)) AND {DOMEIN_FILTER}
    LIMIT 200
"""
SQL_VECTOR = f"""
    SELECT procedure_key FROM curated_form_fields.procedure_embeddings
    WHERE {DOMEIN_FILTER}
    ORDER BY embedding <=> %(v)s::vector
    LIMIT %(n)s
"""
# word_similarity i.p.v. similarity: search_text is lang, similarity() blijft dan rond 0.08.
SQL_TRGM = f"""
    SELECT procedure_key FROM curated_form_fields.procedure_embeddings
    WHERE word_similarity(%(q)s, search_text) > 0.3 AND {DOMEIN_FILTER}
    ORDER BY word_similarity(%(q)s, search_text) DESC, procedure_key
    LIMIT %(n)s
"""
SQL_POPULAIR = f"""
    SELECT procedure_key FROM curated_form_fields.procedure_embeddings
    WHERE {DOMEIN_FILTER}
    ORDER BY frequentie DESC NULLS LAST, procedure_key
    LIMIT %(n)s
"""
# label_short_nl: de korte omschrijving die het RIZIV aan de nomenclatuurcode geeft (A = ambulant, H = gehospitaliseerd).
# Bron: nomenclatuur_paar_latest (één rij per paar van een ambulante en een gehospitaliseerde code).
SQL_DETAILS = """
    SELECT e.procedure_key, e.search_text, e.domein, e."nc_main_a", e."nc_main_h", e.frequentie,
           a.label_short_nl AS label_a, COALESCE(h.label_short_nl_gehospitaliseerd, h.label_short_nl) AS label_h,
           a.waarde AS n_a, h.waarde_gehospitaliseerd AS n_h_gehosp, h.waarde AS n_h_algemeen, pr.verschillende_stralen, pr.draft
    FROM curated_form_fields.procedure_embeddings e
    LEFT JOIN curated_form_fields.procedures pr ON pr.procedure_key = e.procedure_key
    LEFT JOIN curated_form_fields.nomenclatuur_paar_latest a ON a.riziv_ambulant = e."nc_main_a"
    LEFT JOIN curated_form_fields.nomenclatuur_paar_latest h ON h.riziv_gehospitaliseerd = e."nc_main_h"
    WHERE e.procedure_key = ANY(%(keys)s)
"""

# Catalogus: alle (niet-draft) procedures met hun RIZIV-codes, één keer op te halen door de frontend.
# Zonder lange tekstvelden (Contentfull_brief e.d.), zodat het klein blijft.
SQL_CATALOGUS = """
    SELECT procedure_key, procedure_name, domein, "nc_main_a", "nc_main_h",
           nc_extra, nc_gips, nc_beeldvorming, infiltratie, courant, revisie, detail_formulier, verschillende_stralen
    FROM curated_form_fields.procedures
    WHERE NOT draft
    ORDER BY procedure_key
"""
# Per code: omschrijving, N-waarde, verblijf en de partner (A <-> H staat op dezelfde rij van het paar).
SQL_NOMENCLATUUR = """
    SELECT riziv_ambulant, riziv_gehospitaliseerd, label_short_nl, label_short_nl_gehospitaliseerd, waarde, waarde_gehospitaliseerd
    FROM curated_form_fields.nomenclatuur_paar_latest
    WHERE riziv_ambulant = ANY(%(codes)s) OR riziv_gehospitaliseerd = ANY(%(codes)s)
"""
# Gips en radioscopie: de keuzelijsten, één rij per paar. domein: komma-gescheiden regio's (enkel gips).
SQL_EXTRA = """
    SELECT g.categorie, g.domein, g.zeldzaam, p.riziv_ambulant, p.riziv_gehospitaliseerd,
           p.label_short_nl, p.label_short_nl_gehospitaliseerd, p.waarde, p.waarde_gehospitaliseerd
    FROM curated_form_fields.gips_radioscopie_nummers g
    JOIN curated_form_fields.nomenclatuur_paar_latest p USING (riziv_gehospitaliseerd)
"""
CODE = re.compile(r"^\d+$")
# Infiltratie: geen RIZIV-nummer maar een ziekenhuisregel (zie tarificatie_codes); staat niet in de nomenclatuurtabel.
INFILTRATIE_CODE = "1021"
INFILTRATIE_LABEL = "Infiltratie"

_embeddings: dict[str, str] = {}  # eenvoudige cache (max. 512 zoekvragen)
_gemini = None


# Draft-procedures (curated_form_fields.procedures.draft) mogen nooit getoond of voorgesteld worden. De zoektabel
# `procedure_embeddings` bevat ze wel, dus ze worden na het ophalen weggefilterd; de lege zoekvraag haalt daarom iets meer op.
EXTRA_VOOR_DRAFT = 10


def is_draft(detail: dict) -> bool:
    return bool(detail.get("draft"))


# Aantal resultaten in de lijst; de voorgestelde procedures bij de planning nemen de eerste plaatsen.
RESULTATEN = 10

SORTEREN = ("fit", "populariteit")
# Bij sorteren op populariteit wordt gekozen uit de beste POOL treffers, zodat onbelangrijke treffers niet bovenaan komen.
POOL = 25


def orden(gerangschikt: list[tuple[str, list[str]]], details: dict[str, dict], sorteer: str, k: int) -> list[tuple[str, list[str]]]:
    """'fit': de volgorde van de zoekopdracht. 'populariteit': de beste POOL treffers, meest uitgevoerd eerst."""
    if sorteer != "populariteit":
        return gerangschikt[:k]
    pool = sorted(gerangschikt[:POOL], key=lambda t: -(details[t[0]]["frequentie"] or 0))  # stabiel: gelijk = op fit
    return pool[:k]


def codes(tekst: str | None) -> list[str]:
    """'288945|288960' -> ['288945', '288960']. Alles wat geen cijfercode is (bv. 'true') wordt genegeerd."""
    return [c for c in (deel.strip() for deel in (tekst or "").split("|")) if CODE.match(c)]


def popularity(freq: float | None) -> int:
    return sum(1 for t in POPULARITY_STEPS if (freq or 0) >= t)


def boost(score: float, freq: float | None) -> float:
    return score * (1 + POPULARITY_WEIGHT * popularity(freq) / len(POPULARITY_STEPS))


def code_parts(q: str) -> list[str]:
    """'285250-285261' -> ['285250', '285261']; punten worden genegeerd."""
    return [p for p in (re.sub(r"\D", "", deel) for deel in q.split("-")) if p]


def procedure_naam(search_text: str | None) -> str | None:
    stukken = SEARCH_TEXT_FIELD.split(search_text or "")
    velden = {label: waarde.strip() for label, waarde in zip(stukken[1::2], stukken[2::2])}
    naam = velden.get("Procedure")
    return re.sub(r"\s*\n\s*", " ", naam) if naam else None


async def embed_query(q: str) -> str:
    """Embed de zoekvraag, L2-normaliseer, en geef terug als pgvector-literal."""
    global _gemini
    if q in _embeddings:
        return _embeddings[q]
    if _gemini is None:
        from google import genai  # pas laden als nodig: zonder sleutel wordt het nooit gebruikt

        _gemini = genai.Client(api_key=settings.gemini_api_key)
    from google.genai import types

    res = await _gemini.aio.models.embed_content(
        model=EMBED_MODEL,
        contents=q,
        config=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY", output_dimensionality=EMBED_DIM),
    )
    v = res.embeddings[0].values
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    literal = "[" + ",".join(f"{x / norm:.7f}" for x in v) + "]"
    if len(_embeddings) >= 512:
        _embeddings.pop(next(iter(_embeddings)))
    _embeddings[q] = literal
    return literal


def fuseer(lijsten: list[list[str]]) -> dict[str, float]:
    """Reciprocal rank fusion over meerdere rangordes."""
    scores: dict[str, float] = {}
    for sleutels in lijsten:
        for rang, sleutel in enumerate(sleutels, start=1):
            scores[sleutel] = scores.get(sleutel, 0.0) + 1 / (RRF_K + rang)
    return scores


def resultaat(sleutel: str, d: dict, code_match: list[str]) -> dict:
    freq = d["frequentie"]
    return {
        "procedure_key": sleutel,
        "procedure_name": procedure_naam(d["search_text"]),
        "domein": d["domein"],
        "nc_main_a": d["nc_main_a"],
        "nc_main_h": d["nc_main_h"],
        "label_A": d["label_a"],
        "label_H": d["label_h"],
        "n_waarde_A": d["n_a"],
        "n_waarde_H": d["n_h_gehosp"] or d["n_h_algemeen"],  # zoals `varianten`: de gehospitaliseerde waarde, anders de gewone
        "verschillende_stralen": bool(d["verschillende_stralen"]),
        "straalkeuze": straalkeuze(d["verschillende_stralen"], d["nc_main_a"], d["nc_main_h"]),
        "code_match": code_match,
        "frequentie": int(freq) if freq else None,
    }


async def _sleutels(cur, sql: str, params: dict) -> list[str]:
    await cur.execute(sql, params)
    return [r["procedure_key"] for r in await cur.fetchall()]


async def _details(cur, sleutels: list[str]) -> dict[str, dict]:
    await cur.execute(SQL_DETAILS, {"keys": sleutels})
    return {r["procedure_key"]: r for r in await cur.fetchall()}


async def bij_sleutels(sleutels: list[str]) -> dict[str, dict]:
    """{procedure_key: procedure in de vorm van zoek()} voor de sleutels die (nog) bestaan."""
    if not sleutels:
        return {}
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor(row_factory=dict_row)
        details = await _details(cur, sleutels)
    return {s: resultaat(s, d, []) for s, d in details.items()}


async def voorgestelde_procedures(groep: str, beschrijving: str | None, arts_email: str | None, domein: str | None, k: int) -> list[dict]:
    """De voorgestelde procedures bij een planning, in dezelfde vorm als zoek(): uit de lookup `planning_voorstellen`
    (berekend uit het verleden, zie `planning_voorstellen.py`). Het domein van de planning geeft enkel een lichte voorkeur,
    nooit een filter. Onbekende of draft-procedures vallen weg; zonder lookup of match is de lijst leeg."""
    scores = await planning_voorstellen.voorstellen(groep, beschrijving, arts_email)
    if not scores:
        return []
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor(row_factory=dict_row)
        details = await _details(cur, [key for key, _ in scores])
    rang = planning_voorstellen.met_domeinvoorkeur([(key, s) for key, s in scores if key in details and not is_draft(details[key])], domein, {key: d["domein"] for key, d in details.items()})
    return [resultaat(key, details[key], []) for key, _ in rang[:k]]


async def zoek(q: str, domein: str | None, k: int, sorteer: str = "fit", voorkeur: str | None = None) -> dict:
    """Zoekt procedures. Lege zoekvraag: de populairste (van het domein)."""
    q = q.strip()
    waarschuwingen: list[str] = []
    params = {"domein": domein, "n": CANDIDATES}
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor(row_factory=dict_row)

        if not q:
            sleutels = (await _sleutels(cur, SQL_POPULAIR, {**params, "n": k + EXTRA_VOOR_DRAFT}))
            details = await _details(cur, sleutels)
            gerangschikt = [(s, []) for s in sleutels if not is_draft(details[s])]
        elif CODE_RE.match(q):
            # Een cijfercode zoekt enkel op "nc_main_a" / "nc_main_h": exacte treffers eerst.
            delen = code_parts(q)
            await cur.execute(SQL_CODE, {**params, "parts": delen, "prefixes": [p + "%" for p in delen]})
            treffers = await cur.fetchall()
            details = await _details(cur, [t["procedure_key"] for t in treffers])
            basis = 2 / (RRF_K + 1)
            rij = sorted(
                (
                    (not t["exact"], -boost(basis if t["exact"] else basis * 0.9, details[t["procedure_key"]]["frequentie"]), t["procedure_key"],
                     [c for c, m in (("A", t["match_a"]), ("H", t["match_h"])) if m])
                    for t in treffers
                )
            )
            gerangschikt = [(sleutel, match) for _, _, sleutel, match in rij if not is_draft(details[sleutel])]
        else:
            vector: list[str] = []
            if settings.gemini_api_key:
                try:
                    vector = await _sleutels(cur, SQL_VECTOR, {**params, "v": await embed_query(q)})
                except Exception as exc:  # zonder Gemini blijft trigram-zoeken werken
                    waarschuwingen.append("Zoeken op betekenis is even niet beschikbaar.")
                    from app.auth import log

                    log.warning("embedding mislukt fout=%s", type(exc).__name__)
            trigram = await _sleutels(cur, SQL_TRGM, {**params, "q": q})
            scores = fuseer([vector, trigram])
            details = await _details(cur, list(scores))
            scores = {
                s: boost(sc, details[s]["frequentie"]) * (REGIO_VOORKEUR if voorkeur and details[s]["domein"] == voorkeur else 1.0)
                for s, sc in scores.items()
                if not is_draft(details[s])
            }
            gerangschikt = [(s, []) for s in sorted(scores, key=lambda s: -scores[s])]

    return {
        "totaal": len(gerangschikt),
        "resultaten": [resultaat(s, details[s], match) for s, match in orden(gerangschikt, details, sorteer, k)],
        "waarschuwingen": waarschuwingen,
    }


def varianten(r: dict) -> list[tuple[str, dict]]:
    """De twee codes van een paar-rij (SQL_NOMENCLATUUR of SQL_EXTRA) met omschrijving, N-waarde, verblijf en partner."""
    a, h = r["riziv_ambulant"], r["riziv_gehospitaliseerd"]
    return [
        (a, {"label": r["label_short_nl"], "n_waarde": r["waarde"], "verblijf": "ambulant", "partner": h}),
        (h, {"label": r["label_short_nl_gehospitaliseerd"] or r["label_short_nl"], "n_waarde": r["waarde_gehospitaliseerd"] or r["waarde"],
             "verblijf": "gehospitaliseerd", "partner": a}),
    ]


# Hoofdcodes (A en H) waarvoor de arts in de tarificatie de stralen aanduidt: knipmesvinger en hamerteen/klauwteen komen vaak op
# meerdere stralen in één ingreep voor en worden per straal aangerekend (analyse van de tarificatietabel, nov 2026).
STRAALKEUZE_CODES = frozenset({"287696", "287700", "277314", "277325"})


def straalkeuze(verschillende_stralen: bool, nc_main_a: str | None, nc_main_h: str | None) -> bool:
    """Toont de tarificatie de straalkeuze bij deze procedure? Enkel voor procedures met stralen én een van de codes hierboven."""
    return bool(verschillende_stralen) and bool({nc_main_a, nc_main_h} & STRAALKEUZE_CODES)


def catalogusregel(r: dict) -> dict:
    """Eén rij uit curated_form_fields.procedures in de vorm van de catalogus."""
    detail_formulier = formulier_voor(r["procedure_key"], r["detail_formulier"] or None)
    return {
        "procedure_key": r["procedure_key"],
        "procedure_name": r["procedure_name"],
        "domein": r["domein"],
        "nc_main_a": r["nc_main_a"] or None,
        "nc_main_h": r["nc_main_h"] or None,
        "nc_extra": codes(r["nc_extra"]),
        "nc_gips": codes(r["nc_gips"]),
        "nc_beeldvorming": codes(r["nc_beeldvorming"]),
        "infiltratie": bool(r["infiltratie"]),
        "courant": bool(r["courant"]),
        "revisie": bool(r["revisie"]),
        "detail_formulier": detail_formulier,
        "comorbiditeit_verplicht": is_sciensano(detail_formulier),  # Sciensano: de comorbiditeit is altijd verplicht
        "detail_verplicht": is_verplicht(detail_formulier),  # het detailformulier moet bij een nieuwe ingreep ingevuld zijn
        "verschillende_stralen": bool(r["verschillende_stralen"]),
        "straalkeuze": straalkeuze(r["verschillende_stralen"], r["nc_main_a"], r["nc_main_h"]),
    }


async def nomenclatuur_info(cur, codes: list[str]) -> dict[str, dict]:
    """Per code: omschrijving, N-waarde, verblijf en partner (A <-> H). Van elk paar komen beide codes mee.
    Codes die niet in nomenclatuur_paar_latest staan, ontbreken."""
    await cur.execute(SQL_NOMENCLATUUR, {"codes": codes})
    return {code: info for r in await cur.fetchall() for code, info in varianten(r)}


def keuzelijsten(rijen: list[dict]) -> tuple[list[dict], list[dict]]:
    """(radioscopie, gips) per code (beide varianten van elk paar) uit SQL_EXTRA; de frontend filtert op verblijf."""
    radioscopie, gips = [], []
    for r in rijen:
        for code, i in varianten(r):
            if r["categorie"] == "Radioscopie":
                radioscopie.append({"nc_main": code, "label": i["label"], "n_waarde": i["n_waarde"], "verblijf": i["verblijf"]})
            else:
                beschrijving = (i["label"] or "").removeprefix("° ").strip()
                gips.append({
                    "nc_main": code, "n_waarde": i["n_waarde"], "verblijf": i["verblijf"],
                    "beschrijving": beschrijving[:1].upper() + beschrijving[1:],
                    "zeldzaam": bool(r["zeldzaam"]),
                    "domeinen": [d.strip() for d in (r["domein"] or "").split(",") if d.strip()],
                })
    return sorted(radioscopie, key=lambda x: (x["label"] or "", x["nc_main"])), sorted(gips, key=lambda x: (x["beschrijving"], x["nc_main"]))


@gecached(600)
async def catalogus() -> dict:
    """Alle procedures met hun codes (hoofd A/H, extra, gips, beeldvorming), de keuzelijsten voor radioscopie en gips,
    en per code de omschrijving, N-waarde, het verblijf en de partnercode (A <-> H)."""
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor(row_factory=dict_row)
        await cur.execute(SQL_CATALOGUS)
        rijen = await cur.fetchall()
        await cur.execute(SQL_EXTRA)
        radioscopie, gips = keuzelijsten(await cur.fetchall())
        lijst = [catalogusregel(r) for r in rijen]
        alle = sorted(
            {c for p in lijst for c in (p["nc_main_a"], p["nc_main_h"], *p["nc_extra"], *p["nc_gips"], *p["nc_beeldvorming"]) if c}
            | {r["nc_main"] for r in radioscopie} | {g["nc_main"] for g in gips}
        )
        nomenclatuur = await nomenclatuur_info(cur, alle)
    return {
        "procedures": lijst,
        "nomenclatuur": nomenclatuur,
        "radioscopie": radioscopie,
        "gips": gips,
        "infiltratie": {"nc_main": INFILTRATIE_CODE, "label": INFILTRATIE_LABEL},
    }
