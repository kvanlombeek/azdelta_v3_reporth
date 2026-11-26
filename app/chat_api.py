"""API van de chat met je data (alles onder /api/chat). Niet in de demo (404): daar zouden bezoekers elkaars gegevens zien.

Toegang volgt de rest van de app: wie tot de groep hoort (arts, actieve assistent, admin) mag vragen stellen over de hele groep; het logboek
en het indexeren zijn enkel voor admins.
"""

import asyncio
import json
import re
import time
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from app import api, chat, chat_data, chat_embeddings, chat_excel, chat_logboek, demo, groep, ingrepen, planning
from app.auth import log
from app.cache import gecached
from app.chat_data import ChatFilters
from app.config import settings
from app.db import fout_tekst

router = APIRouter(prefix="/api/chat", dependencies=[Depends(api.cache_modus), Depends(groep.kies), Depends(demo.controleer_ingreep)])

MAX_VRAGEN_PER_DAG = 200  # per gebruiker; Gemini kost geld
GEEN_DB = JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)


class Bericht(BaseModel):
    rol: Literal["gebruiker", "assistent"]
    tekst: str = Field(max_length=chat.MAX_BERICHT * 3)


class CohortVerzoek(BaseModel):
    naam: str = Field(default="", max_length=80)
    filters: ChatFilters


class VraagVerzoek(BaseModel):
    vraag: str = Field(min_length=1, max_length=chat.MAX_BERICHT)
    geschiedenis: list[Bericht] = Field(default_factory=list, max_length=40)
    cohort: CohortVerzoek | None = None
    arts: str | None = Field(default=None, max_length=200)  # enkel admins: e-mail van één arts van de groep (leeg = hele groep)


class ExcelVerzoek(CohortVerzoek):
    met_brief: bool = False
    met_patientnummer: bool = False


class BeoordelingVerzoek(BaseModel):
    id: int = Field(gt=0, lt=2**62)
    waarde: Literal[-1, 0, 1]


def _niet_in_demo() -> None:
    if settings.demo_mode:
        raise HTTPException(404)


def _admin(request: Request) -> None:
    _niet_in_demo()
    if not groep.is_admin(request):
        raise HTTPException(403)


@gecached(600)
async def _domeinen(ortho_group: str, emails: tuple[str, ...]) -> list[str]:
    return await chat_data.domeinen(list(emails))


def _regel(ev: dict) -> bytes:
    return (json.dumps(ev, ensure_ascii=False, default=str) + "\n").encode()


@router.get("/opties")
async def opties(request: Request):
    """Voor het scherm: is de gebruiker admin, en welke artsen kan die als bereik kiezen. Gewone gebruikers krijgen geen lijst."""
    _niet_in_demo()
    try:
        namen = await api._groep(request)  # 403 buiten de groep
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("chatopties niet geladen fout=%s", fout_tekst(exc))
        return GEEN_DB
    admin = groep.is_admin(request)
    return {"admin": admin, "artsen": [{"email": e, "naam": n} for e, n in sorted(namen.items(), key=lambda x: x[1] or "")] if admin else []}


@router.post("/vraag")
async def vraag(verzoek: VraagVerzoek, request: Request):
    """Beantwoordt een vraag als stroom JSON-regels (NDJSON): status, tekst, wis, bron, fout en tot slot klaar (met het logboek-id)."""
    _niet_in_demo()
    user = request.session["user"]
    email = user["email"].lower()
    try:
        namen = await api._groep(request)  # 403 buiten de groep
        gebruikt = await chat_logboek.vragen_laatste_dag(email)
        domeinen = await _domeinen(groep.huidig.get(), tuple(sorted(namen)))
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("chat niet gestart fout=%s", fout_tekst(exc))
        return GEEN_DB
    if verzoek.arts:
        if not groep.is_admin(request):
            raise HTTPException(403, "Enkel beheerders kunnen een arts kiezen.")
        if verzoek.arts.lower() not in namen:
            raise HTTPException(422, "Onbekende arts.")
    if gebruikt >= MAX_VRAGEN_PER_DAG:
        raise HTTPException(429, "Je hebt de dagelijkse limiet van de chat bereikt. Probeer het morgen opnieuw.")

    ctx = chat.Context(
        groep=groep.huidig.get(), emails=list(namen), namen=namen, gebruiker=email, gebruiker_naam=user.get("name") or "",
        domeinen=domeinen, vandaag=planning.vandaag().isoformat(), vast_arts=verzoek.arts.lower() if verzoek.arts else None,
    )
    schoon = chat.scrub_vraag(verzoek.vraag)
    cohort = {"naam": verzoek.cohort.naam or "naamloos", "filters": verzoek.cohort.filters} if verzoek.cohort else None
    geschiedenis = [b.model_dump() for b in verzoek.geschiedenis]
    verloop = chat.Verloop()

    async def stroom():
        start = time.monotonic()
        try:
            async for ev in chat.beantwoord(ctx, geschiedenis, schoon, cohort, verloop):
                yield _regel(ev)
        except asyncio.CancelledError:
            verloop.fout = "Afgebroken"
            raise
        finally:
            samenvatting = [
                {"naam": b["naam"], "regels": b.get("regels", []), "aantal": b.get("aantal"), "filters": b.get("filters")} for b in verloop.bronnen
            ]
            logboek_id = await asyncio.shield(chat_logboek.schrijf(
                ctx.groep, email, schoon, verloop.antwoord, samenvatting, settings.gemini_chat_model,
                int((time.monotonic() - start) * 1000), verloop.tokens_in or None, verloop.tokens_uit or None, verloop.fout,
            ))
        yield _regel({"type": "klaar", "id": logboek_id})

    return StreamingResponse(stroom(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.post("/beoordeling")
async def beoordeling(verzoek: BeoordelingVerzoek, request: Request):
    """Duim omhoog of omlaag op een eigen vraag (0 = ongedaan maken)."""
    _niet_in_demo()
    try:
        gelukt = await chat_logboek.beoordeel(verzoek.id, request.session["user"]["email"], verzoek.waarde or None)
    except Exception as exc:
        log.warning("beoordeling niet bewaard fout=%s", fout_tekst(exc))
        return GEEN_DB
    if not gelukt:
        raise HTTPException(404)
    return {"ok": True}


@router.post("/excel")
async def excel(verzoek: ExcelVerzoek, request: Request):
    """Het cohort als Excel-bestand: één rij per ingreep, standaard zonder patiëntnummer en brieftekst."""
    _niet_in_demo()
    try:
        namen = await api._groep(request)
        rijen = await chat_data.excel_rijen(verzoek.filters, list(namen), namen, verzoek.met_brief, verzoek.met_patientnummer)
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("excel niet gemaakt fout=%s", fout_tekst(exc))
        return GEEN_DB
    inhoud = chat_excel.maak_xlsx(rijen, chat_data.beschrijf(verzoek.filters, namen), verzoek.naam, verzoek.met_brief, verzoek.met_patientnummer, groep.huidig.get())
    bestandsnaam = re.sub(r"[^A-Za-z0-9_-]+", "_", verzoek.naam).strip("_") or "cohort"
    log.info("excel gemaakt rijen=%s", len(rijen))
    return Response(
        inhoud, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="reporth_{bestandsnaam}_{date.today().isoformat()}.xlsx"', "Cache-Control": "no-store"},
    )


@router.get("/logboek")
async def logboek(
    request: Request, gebruiker: str = Query("", max_length=200), van: str = "", tot: str = "", fouten: bool = False,
    beoordeling: int = Query(0, ge=-1, le=1), q: str = Query("", max_length=100), pagina: int = Query(1, ge=1, le=10000),
):
    """Admins: alle vragen van de gekozen groep met antwoord, gebruikte gereedschappen, duur en tokens."""
    _admin(request)

    def datum(tekst: str) -> date | None:
        try:
            return date.fromisoformat(tekst)
        except ValueError:
            return None

    try:
        data = await chat_logboek.lijst(groep.huidig.get(), gebruiker or None, datum(van), datum(tot), fouten, beoordeling or None, q or None, pagina)
        mensen = await chat_logboek.gebruikers(groep.huidig.get())
        namen = {a["email"].lower(): a["naam"] for a in await ingrepen.artsen(groep.huidig.get())}
    except Exception as exc:
        log.warning("chatlogboek niet geladen fout=%s", fout_tekst(exc))
        if chat_logboek.tabel_ontbreekt(exc):
            return JSONResponse({"detail": "Het logboek bestaat nog niet: de tabel is nog niet aangemaakt (zie migraties/go_live_database.sql)."}, status_code=503)
        return GEEN_DB
    return {**data, "gebruikers": [{"email": e, "naam": namen.get(e)} for e in mensen], "namen": namen}


@router.get("/index")
async def index_status(request: Request):
    """Admins: hoeveel brieven hebben een actuele embedding."""
    _admin(request)
    try:
        return await chat_embeddings.status()
    except Exception as exc:
        log.warning("indexstatus niet geladen fout=%s", fout_tekst(exc))
        if getattr(exc, "sqlstate", None) == "42P01":
            return JSONResponse({"detail": "De tabel brief_embeddings bestaat nog niet: de tabel is nog niet aangemaakt (zie migraties/go_live_database.sql)."}, status_code=503)
        return GEEN_DB


@router.post("/indexeer")
async def indexeer(request: Request, aantal: int = Query(200, ge=1, le=300)):
    """Admins: maakt de ontbrekende of verouderde embeddings aan (hoogstens `aantal` per aanroep; herhaal tot er niets meer te doen is)."""
    _admin(request)
    if not settings.gemini_api_key:
        raise HTTPException(422, "Gemini is niet ingesteld.")
    try:
        await chat_embeddings.ruim_op()  # goedkoop; houdt de index in lijn met verwijderde ingrepen
        resultaat = await chat_embeddings.indexeer(aantal)
        return {**resultaat, **await chat_embeddings.status()}
    except Exception as exc:
        log.warning("indexeren niet gelukt fout=%s", fout_tekst(exc))
        return GEEN_DB
