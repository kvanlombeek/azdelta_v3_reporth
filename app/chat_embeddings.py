"""Embeddings van de AI-brieven (één per brief) en het zoeken erin voor de chat.

Zelfde model en dimensie als de procedurezoeker (`procedures.EMBED_MODEL`/`EMBED_DIM`), zodat er één embeddingmodel in de app is. Brieven gaan
met `RETRIEVAL_DOCUMENT`, de zoekvraag met `RETRIEVAL_QUERY`. Voor de tekst die we embedden komen domein en procedures vooraan, zodat de vector
weet om welke ingreep het gaat. Brieven worden eerst gescrubd (patiëntnummer, geboortedatum), zoals alles wat naar Gemini gaat.

Tabel: `procedures_production.brief_embeddings` (schema: migraties/go_live_database.sql). `stuk_nr` is nu altijd 1; opsplitsen per alinea kan later zonder migratie.
Zonder tabel, sleutel of vectoren valt `zoek` terug op full-text zoeken (Postgres `dutch`).
"""

import math
import re

from psycopg.rows import dict_row

from app import db
from app.auth import log
from app.chat_data import PROCEDURES_PER_INGREEP, ChatFilters, bouw_where, lees_brieven, scrub
from app.config import settings
from app.db import fout_tekst
from app.procedures import EMBED_DIM, EMBED_MODEL
from app.tarificatie import _alle

MAX_TEKENS = 8000  # van de brief (ruim boven het gemiddelde van ±3 300)
BATCH = 50
_gemini = None

# Een ingreep kan meer dan één rij in aibrieven_ingrepen hebben (±5 van de 11 800). De app gebruikt de recentste (brief.BRIEF_SQL); wij ook.
# Zonder dit overschrijven twee brieven van dezelfde ingreep elkaar bij elke indexeerronde, zodat het nooit klaar is.
LAATSTE_BRIEF = """(SELECT * FROM (SELECT DISTINCT ON (ingreep_id) ingreep_id, aibrief, domein
                    FROM procedures_production.aibrieven_ingrepen ORDER BY ingreep_id, date_entry DESC) x
                  WHERE aibrief IS NOT NULL AND btrim(aibrief) <> '')"""

TE_DOEN_SQL = """
SELECT a.ingreep_id, a.aibrief, md5(a.aibrief) AS hash, a.domein, pn.procedures, g.patient_id, p.date_of_birth
FROM {laatste} a
JOIN procedures_production.ingrepen g ON g.ingreep_id = a.ingreep_id
LEFT JOIN procedures_production.patient p ON p.patient_id = g.patient_id
{procedures}
LEFT JOIN procedures_production.brief_embeddings e ON e.ingreep_id = a.ingreep_id AND e.stuk_nr = 1
WHERE (e.ingreep_id IS NULL OR e.brief_hash <> md5(a.aibrief) OR e.model <> %(model)s)
  {enkel}
ORDER BY a.ingreep_id DESC
LIMIT %(n)s
"""

STATUS_SQL = """
SELECT count(*) AS brieven, count(e.ingreep_id) FILTER (WHERE e.brief_hash = md5(a.aibrief) AND e.model = %(model)s) AS actueel
FROM {laatste} a
LEFT JOIN procedures_production.brief_embeddings e ON e.ingreep_id = a.ingreep_id AND e.stuk_nr = 1
"""

UPSERT_SQL = """
INSERT INTO procedures_production.brief_embeddings (ingreep_id, stuk_nr, embedding, brief_hash, model, tsv)
VALUES (%(ingreep_id)s, 1, %(v)s::vector, %(hash)s, %(model)s, to_tsvector('dutch', %(tekst)s::text))
ON CONFLICT (ingreep_id, stuk_nr) DO UPDATE
SET embedding = EXCLUDED.embedding, brief_hash = EXCLUDED.brief_hash, model = EXCLUDED.model, tsv = EXCLUDED.tsv, aangemaakt = now()
"""

# De embeddingtabel heeft geen foreign key naar `ingrepen`: bij een verwijderde ingreep blijft de embedding (en de tekstindex `tsv`) staan.
WEZEN_SQL = """
DELETE FROM procedures_production.brief_embeddings e
WHERE NOT EXISTS (SELECT 1 FROM procedures_production.ingrepen g WHERE g.ingreep_id = e.ingreep_id)
"""

VECTOR_SQL = """
SELECT e.ingreep_id, 1 - (e.embedding <=> %(v)s::vector) AS score
FROM procedures_production.brief_embeddings e
JOIN procedures_production.ingrepen g ON g.ingreep_id = e.ingreep_id
LEFT JOIN procedures_production.patient p ON p.patient_id = g.patient_id
WHERE e.stuk_nr = 1 AND e.model = %(model)s AND {where}
ORDER BY e.embedding <=> %(v)s::vector
LIMIT %(k)s
"""

# Full-text op de kolom `tsv` (met GIN-index) van de embeddingtabel: sneller dan to_tsvector over alle brieven (±10 s).
TREFWOORD_SQL = """
SELECT e.ingreep_id, ts_rank(e.tsv, q) AS score
FROM procedures_production.brief_embeddings e
JOIN procedures_production.ingrepen g ON g.ingreep_id = e.ingreep_id
LEFT JOIN procedures_production.patient p ON p.patient_id = g.patient_id,
     websearch_to_tsquery('dutch', %(q)s::text) q
WHERE e.stuk_nr = 1 AND e.tsv @@ q AND {where}
ORDER BY score DESC
LIMIT %(k)s
"""


def document_tekst(brief: str, domein: str | None, procedures: str | None, patient_id: str | None, geboortedatum) -> str:
    """De tekst die we embedden: eerst domein en procedures, dan de gescrubde brief."""
    kop = f"Domein: {domein or 'onbekend'}. Procedures: {procedures or 'onbekend'}.\n"
    return (kop + scrub(brief, patient_id, geboortedatum.date() if geboortedatum else None))[:MAX_TEKENS]


def als_literal(v: list[float]) -> str:
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return "[" + ",".join(f"{x / norm:.7f}" for x in v) + "]"


async def embed(teksten: list[str], taak: str) -> list[str]:
    """Embeddings (L2-genormaliseerd, als pgvector-literal) van een lijst teksten. `taak`: RETRIEVAL_DOCUMENT of RETRIEVAL_QUERY."""
    global _gemini
    if not settings.gemini_api_key:
        raise RuntimeError("Gemini is niet ingesteld")
    from google import genai
    from google.genai import types

    if _gemini is None:
        _gemini = genai.Client(api_key=settings.gemini_api_key, http_options=types.HttpOptions(timeout=60000))
    res = await _gemini.aio.models.embed_content(
        model=EMBED_MODEL, contents=teksten, config=types.EmbedContentConfig(task_type=taak, output_dimensionality=EMBED_DIM)
    )
    if len(res.embeddings) != len(teksten):
        raise RuntimeError("onverwacht aantal embeddings")
    return [als_literal(e.values) for e in res.embeddings]


async def indexeer(max_aantal: int = 200, ingreep_id: int | None = None) -> dict:
    """Maakt de embeddings van brieven die er nog geen hebben of die sinds de vorige keer veranderd zijn (hoogstens `max_aantal`).
    Geeft {"verwerkt", "mislukt"}; een mislukte batch wordt de volgende keer opnieuw geprobeerd."""
    params = {"model": EMBED_MODEL, "n": max_aantal}
    if ingreep_id is not None:
        params["enkel"] = ingreep_id
    rijen = await _alle(TE_DOEN_SQL.format(laatste=LAATSTE_BRIEF, procedures=PROCEDURES_PER_INGREEP, enkel="AND a.ingreep_id = %(enkel)s" if ingreep_id is not None else ""), params)
    verwerkt = mislukt = 0
    for i in range(0, len(rijen), BATCH):
        deel = rijen[i : i + BATCH]
        try:
            teksten = [document_tekst(r["aibrief"], r["domein"], r["procedures"], r["patient_id"], r["date_of_birth"]) for r in deel]
            vectoren = await embed(teksten, "RETRIEVAL_DOCUMENT")
            async with db.pool.connection(timeout=10) as conn:
                for r, v, tekst in zip(deel, vectoren, teksten):
                    await conn.execute(UPSERT_SQL, {"ingreep_id": r["ingreep_id"], "v": v, "hash": r["hash"], "model": EMBED_MODEL, "tekst": tekst})
            verwerkt += len(deel)
        except Exception as exc:
            mislukt += len(deel)
            log.warning("brieven indexeren mislukt fout=%s", fout_tekst(exc))
    return {"verwerkt": verwerkt, "mislukt": mislukt, "resterend": max(0, len(rijen) - verwerkt - mislukt)}


async def ruim_op() -> int:
    """Verwijdert de embeddings van ingrepen die niet meer bestaan (harde delete). Geeft het aantal verwijderde rijen."""
    async with db.pool.connection(timeout=10) as conn:
        cur = await conn.execute(WEZEN_SQL)
        return cur.rowcount


async def probeer_te_indexeren(ingreep_id: int) -> None:
    """Na het bewaren van een brief: best effort, nooit een fout naar buiten (het script haalt het later in)."""
    if not settings.gemini_api_key or settings.demo_mode:
        return
    try:
        await indexeer(1, ingreep_id)
    except Exception as exc:
        log.warning("brief niet geïndexeerd fout=%s", fout_tekst(exc))


async def status() -> dict:
    r = (await _alle(STATUS_SQL.format(laatste=LAATSTE_BRIEF), {"model": EMBED_MODEL}))[0]
    return {"brieven": r["brieven"], "geindexeerd": r["actueel"], "te_doen": r["brieven"] - r["actueel"], "model": EMBED_MODEL}


async def zoek(vraag: str, f: ChatFilters, emails: list[str], namen: dict[str, str], k: int = 8, modus: str = "betekenis") -> dict:
    """De brieven die het best bij de vraag passen, binnen de filters en de groep. Modus `betekenis` (embeddings) of `trefwoord` (full-text).
    Lukt betekenis niet (geen sleutel, tabel of vectoren), dan volgt trefwoord, met een opmerking."""
    k = max(1, min(k, 12))
    where, params = bouw_where(f, emails)
    opmerking = None
    treffers: list[dict] = []
    if modus == "betekenis":
        try:
            v = (await embed([vraag], "RETRIEVAL_QUERY"))[0]
            treffers = await _alle(VECTOR_SQL.format(where=where), {**params, "v": v, "model": EMBED_MODEL, "k": k})
            if not treffers:
                opmerking = "Geen geïndexeerde brieven in dit cohort; er is op trefwoord gezocht."
        except Exception as exc:
            log.warning("zoeken op betekenis mislukt fout=%s", fout_tekst(exc))
            opmerking = "Zoeken op betekenis was niet beschikbaar; er is op trefwoord gezocht."
        if not treffers:
            modus = "trefwoord"
    if modus == "trefwoord":
        # Natuurlijke taal: een brief hoeft niet alle woorden te bevatten; ts_rank zet de beste bovenaan.
        woorden = [w for w in re.findall(r"\w{3,}", vraag.lower())][:12]
        treffers = await _alle(TREFWOORD_SQL.format(where=where), {**params, "q": " or ".join(woorden) or vraag, "k": k})
    ids = [t["ingreep_id"] for t in treffers]
    score = {t["ingreep_id"]: round(float(t["score"]), 3) for t in treffers}
    brieven = await lees_brieven(ids, emails, namen, max_tekens=3500) if ids else []
    for b in brieven:
        b["score"] = score[b["ingreep_id"]]
    uit = {"modus": modus, "aantal": len(brieven), "brieven": brieven}
    if opmerking:
        uit["opmerking"] = opmerking
    return uit
