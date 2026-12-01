"""JSON-API van Reporth v3 (alles onder /api; de login-middleware geeft hier 401 zonder sessie)."""

import asyncio
import re
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import annulatie, brief, dagoverzicht, gemarkeerd, ontslag, brieven_overzicht, cache, chat_embeddings, demo, detailformulier, generic_formulier, groep, ingrepen, markers, nomenclatuur_zoek, opslag, patient_zoek, patienten, planning, procedure_details, procedures, tarificatie, tarificatie_codes
from app.auth import log
from app.config import ORTHO_GROUP, settings
from app.db import fout_tekst



async def cache_modus(request: Request) -> None:
    """Admins (ADMIN_EMAILS) lezen nooit uit de cache: een wijziging in Contentful of in de keuzelijsten zien ze meteen.
    (Moet `async` zijn: dan geldt de instelling voor de rest van de aanvraag.)"""
    cache.omzeilen.set(request.session["user"]["email"].lower() in settings.admin_emails)


router = APIRouter(prefix="/api", dependencies=[Depends(cache_modus), Depends(groep.kies), Depends(demo.controleer_ingreep)])

HASH_RE = re.compile(r"^[0-9a-f]{12}$")


class GroepKeuze(BaseModel):
    groep: str = Field(max_length=50)


@router.get("/groepen")
async def groepen(request: Request):
    """Voor admins: de beschikbare ortho_groups en de gekozen groep. Anderen krijgen 403."""
    if not groep.is_admin(request):
        raise HTTPException(403)
    try:
        lijst = await groep.groepen()
    except Exception as exc:
        log.warning("groepen niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    return {"groepen": lijst, "gekozen": groep.huidig.get(), "standaard": ORTHO_GROUP}


@router.put("/groep")
async def kies_groep(verzoek: GroepKeuze, request: Request):
    """Een admin bekijkt de applicatie als de artsen van deze groep (bewaard in de sessie). Anderen krijgen 403."""
    if not groep.is_admin(request):
        raise HTTPException(403)
    try:
        lijst = await groep.groepen()
    except Exception as exc:
        log.warning("groep niet gewijzigd fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    if verzoek.groep not in lijst:
        raise HTTPException(422, "Onbekende groep.")
    request.session["admin_groep"] = verzoek.groep
    log.info("admin wisselt van groep")
    return {"gekozen": verzoek.groep}


@router.get("/planning")
async def weekplanning(request: Request, week: str = "", arts: str = "", onthouden: str = ""):
    """Weekoverzicht van een arts uit de eigen groep. Voorrang: `arts` (uitdrukkelijke keuze), de aangemelde arts zelf,
    `onthouden` (de laatst gekozen arts van deze browser; voor assistenten en admins, die zelf geen arts zijn)."""
    user = request.session["user"]  # de login-middleware garandeert een gebruiker
    vandaag = planning.vandaag()
    try:
        maandag = planning.maandag_van(date.fromisoformat(week))
    except ValueError:
        maandag = planning.maandag_van(vandaag)
    try:
        artsen = await planning.artsen(groep.huidig.get())
        # Enkel artsen uit de eigen groep; onbekende waarden vallen terug op de aangemelde gebruiker.
        arts_email = planning.kies_arts(artsen, user["email"], arts, onthouden)
        overzicht = None
        ontbrekend: list[dict] = []
        if arts_email:
            # Twee onafhankelijke queries, elk op een eigen poolverbinding: tegelijk uitvoeren.
            rows, ontbrekende_rijen = await asyncio.gather(
                planning.geplande_ingrepen(groep.huidig.get(), arts_email, maandag),
                planning.ontbrekende(groep.huidig.get(), arts_email, vandaag),
            )
            overzicht = planning.weekoverzicht(rows, maandag)
            ontbrekend = planning.ontbrekend_json(ontbrekende_rijen)
    except Exception as exc:
        log.warning("planning niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)

    return {
        "vandaag": vandaag.isoformat(),
        "maandag": maandag.isoformat(),
        "weeknummer": maandag.isocalendar().week,
        "artsen": [{"email": a["email"].lower(), "naam": a["naam"]} for a in artsen if a["email"]],
        "arts_email": arts_email,
        # De jaargrafiek is persoonlijk (zie /api/jaaroverzicht): de frontend vraagt ze enkel als dit waar is.
        "jaaroverzicht_toegestaan": not settings.demo_mode and planning.mag_jaaroverzicht(groep.is_admin(request), user["email"], arts_email),
        "dag_index": planning.standaard_dag(vandaag, maandag, overzicht),
        "overzicht": overzicht,
        "ontbrekend": ontbrekend,
    }


@router.get("/jaaroverzicht")
async def jaaroverzicht(request: Request, arts: str = "", onthouden: str = ""):
    """Aantal ingrepen per dag van 1 januari tot vandaag, voor de arts die ook de planning toont (zelfde keuzeregels).

    Bewuste uitzondering op "alle artsen van de groep zien alles" (Kasper, nov 2026): de totalen zijn persoonlijk. Een arts ziet enkel de
    eigen grafiek, een admin die van elke arts van de groep (één tegelijk), een assistent nooit: 403. Niet in de demo (404)."""
    if settings.demo_mode:
        raise HTTPException(404)
    vandaag = planning.vandaag()
    eigen = request.session["user"]["email"]
    try:
        arts_email = planning.kies_arts(await planning.artsen(groep.huidig.get()), eigen, arts, onthouden)
        if not planning.mag_jaaroverzicht(groep.is_admin(request), eigen, arts_email):
            raise HTTPException(403, "Je hebt geen toegang tot dit overzicht.")
        overzicht = planning.jaaroverzicht(await planning.ingrepen_per_dag(arts_email, vandaag), vandaag)
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("jaaroverzicht niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    return {"arts_email": arts_email, "overzicht": overzicht}


@router.get("/jaaroverzicht/dag")
async def jaaroverzicht_dag(request: Request, datum: str, arts: str = "", onthouden: str = ""):
    """De ingrepen van één dag (1 januari tot en met vandaag) voor de tekstballon bij de jaarkalender: procedurenaam, geslacht en leeftijd
    plus het ingreepnummer voor de link; infiltraties worden niet getoond (enkel geteld in `verborgen`). Zelfde toegang als `/api/jaaroverzicht` (persoonlijk: eigen ingrepen, admin elke arts van de
    groep, assistent 403); niet in de demo (404); een datum buiten die periode geeft 422."""
    if settings.demo_mode:
        raise HTTPException(404)
    vandaag = planning.vandaag()
    try:
        dag = date.fromisoformat(datum)
    except ValueError:
        raise HTTPException(422, "Ongeldige datum.")
    if not (date(vandaag.year, 1, 1) <= dag <= vandaag):
        raise HTTPException(422, "Datum buiten het overzicht.")
    eigen = request.session["user"]["email"]
    try:
        arts_email = planning.kies_arts(await planning.artsen(groep.huidig.get()), eigen, arts, onthouden)
        if not planning.mag_jaaroverzicht(groep.is_admin(request), eigen, arts_email):
            raise HTTPException(403, "Je hebt geen toegang tot dit overzicht.")
        rijen = await planning.ingrepen_van_dag(arts_email, dag)
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("dag van jaaroverzicht niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    return {"datum": dag.isoformat(), **planning.dag_ingrepen(rijen, dag)}


@router.get("/gemarkeerde-ingrepen")
async def gemarkeerde_ingrepen(request: Request, arts: str = "", onthouden: str = ""):
    """Ingrepen met een algemene markering en een memo, nieuwste eerst. Persoonlijk, zoals de jaargrafiek (Kasper, dec 2026): een arts
    ziet enkel de eigen ingrepen (een andere `arts` geeft 403), een admin die van één arts van de groep (standaard de eerste), een
    assistent nooit (403). `onthouden`: de laatst gekozen arts in deze browser (zoals de planning; een arts blijft bij zichzelf).
    Niet in de demo (404)."""
    if settings.demo_mode:
        raise HTTPException(404)
    eigen = request.session["user"]["email"]
    admin = groep.is_admin(request)
    try:
        artsen = await planning.artsen(groep.huidig.get())
        arts_email = planning.kies_arts(artsen, eigen, arts, onthouden)
        if admin and not arts_email and artsen:
            arts_email = artsen[0]["email"].lower()
        if not planning.mag_jaaroverzicht(admin, eigen, arts_email):
            raise HTTPException(403, "Je hebt geen toegang tot dit overzicht.")
        rijen, procedures, met_brief = await gemarkeerd.gemarkeerde_ingrepen(arts_email)
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("gemarkeerde ingrepen niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    return {
        "arts_email": arts_email.lower(),
        # Enkel een admin kiest een arts; een arts krijgt geen lijst van collega's.
        "artsen": [{"email": a["email"].lower(), "naam": a["naam"]} for a in artsen if a["email"]] if admin else [],
        "ingrepen": gemarkeerd.als_json(rijen, procedures, met_brief),
    }


@router.get("/ontslagen")
async def ontslagen(request: Request, arts: str = "", afgewerkt: bool = False):
    """Rugopnames (gehospitaliseerd) die nog een ontslagformulier nodig hebben, zoals de Retool-tabel "Open dossiers (spine)"; met
    `afgewerkt` ook die met een bewaard ontslag. `arts` zoals in de historiek: leeg = de ingelogde arts (of alle artsen als die geen arts
    van de groep is), `alle` = alle artsen van de groep. Alle artsen, assistenten en admins van de groep (403 daarbuiten). Niet in de demo."""
    if settings.demo_mode:
        raise HTTPException(404)
    try:
        namen = await _groep(request)
        ik = request.session["user"]["email"].lower()
        standaard = ik if ik in namen else None
        if arts.lower() == ALLE_ARTSEN:
            emails = list(namen)
        elif arts:
            if arts.lower() not in namen:
                raise HTTPException(422, "Onbekende arts.")
            emails = [arts.lower()]
        else:
            emails = [standaard] if standaard else list(namen)
        rijen, procedures = await ontslag.lijst(emails, afgewerkt)
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("ontslagen niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    return {
        "artsen": [{"email": e, "naam": n} for e, n in namen.items()],
        "eigen_arts": standaard,
        "arts": emails[0] if len(emails) == 1 else ALLE_ARTSEN,
        "opnames": ontslag.per_opname(rijen, procedures, namen),
    }


@router.get("/ontslagen/aantal")
async def ontslagen_aantal(request: Request, arts: str = ""):
    """Voor de melding op de planning: open rugopnames van de arts van de getoonde planning (`arts`; leeg = de ingelogde arts).
    Een arts zonder rugpatiënten krijgt 0, dan geen melding. Zonder arts (een admin of assistent zonder gekozen planning): de hele groep.
    Een arts buiten de groep: 422. Niet in de demo (404)."""
    if settings.demo_mode:
        raise HTTPException(404)
    try:
        namen = await _groep(request)
        gekozen = (arts or request.session["user"]["email"]).lower()
        if arts and gekozen not in namen:
            raise HTTPException(422, "Onbekende arts.")
        groep_breed = gekozen not in namen
        aantal, oudste = await ontslag.aantal_open(list(namen) if groep_breed else [gekozen])
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("aantal ontslagen niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    return {"aantal": aantal, "groep": groep_breed, "arts": None if groep_breed else gekozen,
            "oudste_dagen": (planning.vandaag() - oudste).days if oudste else None}


async def _ontslag_opname(opname_id: str, request: Request) -> tuple[list[dict], dict[str, str]]:
    """De ingrepen van de opname, of 404 (onbekend, of niet van de groep) / 409 (opname-id met meerdere patiënten)."""
    if settings.demo_mode or not ontslag.OPNAME_RE.match(opname_id):
        raise HTTPException(404)
    namen = await _groep(request)
    rijen = await ontslag.opname_ingrepen(opname_id)
    try:
        ontslag.controleer_opname(rijen, set(namen))
    except LookupError:
        raise HTTPException(404, "Deze opname werd niet gevonden, of je hebt er geen toegang toe.")
    except ValueError:
        raise HTTPException(409, "Dit opnamenummer hoort bij meerdere patiënten. Een ontslag is hier niet mogelijk.")
    return rijen, namen


@router.get("/ontslag/{opname_id}")
async def ontslag_openen(opname_id: str, request: Request):
    """Ontslagformulier van één opname: de ingrepen (met procedures en brief), het bewaarde ontslag en de keuzelijsten."""
    try:
        rijen, namen = await _ontslag_opname(opname_id, request)
        (opname, procedures, brieven), velden = await asyncio.gather(
            ontslag.gegevens(opname_id, [r["ingreep_id"] for r in rijen]), ontslag.velden()
        )
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("ontslag niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    procs = gemarkeerd.procedure_namen(procedures)
    details = ontslag.geldige_keuzes(ontslag.uit_opslag(opname["ontslag_details"] if opname else None), ontslag.toegelaten(velden))
    return {
        "opname_id": opname_id,
        "patient_id": rijen[0]["patient_id"],
        "bewaard": opname is not None,
        "ontslag_datum": opname["ontslag_datum"].isoformat() if opname and opname["ontslag_datum"] else None,
        "details": details,
        "velden": velden,
        "vandaag": planning.vandaag().isoformat(),
        "ingrepen": [{
            "ingreep_id": r["ingreep_id"],
            "datum": r["date_procedure"].isoformat() if r["date_procedure"] else None,
            "arts": namen.get((r["arts_email"] or "").lower(), r["arts_email"]),
            "assistent": r.get("assistent") or None,
            "procedures": procs.get(r["ingreep_id"], []),
            "brief": brieven.get(r["ingreep_id"]),
        } for r in rijen],
    }


class OntslagOpslaan(BaseModel):
    ontslag_datum: date
    details: dict[str, str | list[str]]


@router.put("/ontslag/{opname_id}")
async def ontslag_opslaan(opname_id: str, verzoek: OntslagOpslaan, request: Request):
    """Bewaart het ontslag (upsert in `opnames`, zoals Retool). 422 bij ongeldige invoer of een ontslagdatum vóór de eerste ingreep."""
    try:
        rijen, _ = await _ontslag_opname(opname_id, request)
        eerste = min((r["date_procedure"] for r in rijen if r["date_procedure"]), default=None)
        if eerste and verzoek.ontslag_datum < eerste:
            raise HTTPException(422, "De ontslagdatum ligt vóór de eerste ingreep.")
        details = ontslag.valideer(verzoek.details, ontslag.toegelaten(await ontslag.velden()))
        await ontslag.bewaar(opname_id, rijen[0]["patient_id"], verzoek.ontslag_datum, details, request.session["user"]["email"])
    except HTTPException:
        raise
    except ontslag.OngeldigOntslag as fout:
        raise HTTPException(422, str(fout))
    except Exception as exc:
        log.warning("ontslag niet opgeslagen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "Opslaan is mislukt. Er is niets bewaard."}, status_code=503)
    log.info("ontslag bewaard")
    return {"opname_id": opname_id}


@router.get("/dagoverzicht")
async def dagoverzicht_van_dag(request: Request, datum: str = ""):
    """Eén dag (standaard vandaag) voor de groep in vier secties: open planning, geannuleerd, geplande en ongeplande geregistreerde
    ingrepen (zie `app/dagoverzicht.py`). Alle artsen van de groep mogen dit zien (403 daarbuiten); enkel lezen. Niet in de demo (404)."""
    if settings.demo_mode:
        raise HTTPException(404)
    vandaag = planning.vandaag()
    try:
        dag = date.fromisoformat(datum) if datum else vandaag
    except ValueError:
        raise HTTPException(422, "Ongeldige datum.")
    try:
        namen = await _groep(request)
        gegevens, campussen = await asyncio.gather(dagoverzicht.gegevens_van_dag(groep.huidig.get(), sorted(namen), dag), tarificatie.campussen(groep.huidig.get()))
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("dagoverzicht niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    return {
        "datum": dag.isoformat(),
        "vandaag": vandaag.isoformat(),
        **dagoverzicht.groepeer(gegevens, {c["campus_code"]: c["campus_naam"] for c in campussen}, {e.lower(): n for e, n in namen.items()}),
    }


class AnnulatieVerzoek(BaseModel):
    patient_id: str = Field(min_length=1, max_length=50)
    planning_hash: str
    reden: Literal["niet_opgedaagd", "geannuleerd", "andere"]


@router.post("/planning/annuleren")
async def planning_annuleren(verzoek: AnnulatieVerzoek, request: Request):
    """Annuleert een geplande ingreep (patiënt niet opgedaagd of ingreep geannuleerd): leegt de planning en archiveert ze met reden en
    gebruiker. Alle artsen van de groep mogen dit (geen restrictie per arts). 404: patiënt onbekend of andere groep; 409: planning ondertussen gewijzigd."""
    if settings.demo_mode:
        raise HTTPException(404)
    if not HASH_RE.match(verzoek.planning_hash):
        raise HTTPException(422, "Ongeldige planning.")
    patient_id = verzoek.patient_id.strip()
    try:
        await _groep(request)  # 403 voor wie niet tot de groep hoort
        uitkomst = await annulatie.annuleer(groep.huidig.get(), patient_id, verzoek.planning_hash, verzoek.reden, request.session["user"]["email"])
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("annulatie mislukt fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "Annuleren is mislukt. Er is niets gewijzigd."}, status_code=503)
    if uitkomst == "onbekend":
        raise HTTPException(404)
    if uitkomst == "gewijzigd":
        raise HTTPException(409, "De planning is ondertussen gewijzigd. Vernieuw de pagina.")
    log.info("planning geannuleerd reden=%s", verzoek.reden)
    return {"ok": True}


@router.get("/tarificatie/nieuw/{patient_id}/{planning_hash}")
async def nieuwe_tarificatie(patient_id: str, planning_hash: str, request: Request):
    """Voorinvulling en keuzelijsten voor stap 1, vanuit een geplande ingreep.

    404: onbekend, te oud, andere groep of arts buiten de groep. 409: planning ondertussen gewijzigd.
    """
    if not HASH_RE.match(planning_hash):
        raise HTTPException(404)
    try:
        plan = await tarificatie.geplande_ingreep(groep.huidig.get(), patient_id, tarificatie.vroegste_datum(planning.vandaag()))
        if plan is None:
            raise HTTPException(404)
        artsen = await planning.artsen(groep.huidig.get())
        plan_arts = (plan["arts_email"] or "").lower()  # leeg bij een nieuwe ingreep uit Zoek patiënt: de arts kiest in het formulier
        if plan_arts and plan_arts not in {a["email"].lower() for a in artsen if a["email"]}:
            raise HTTPException(404)
        if plan["planning_hash"] != planning_hash:
            raise HTTPException(409, "De planning is ondertussen gewijzigd. Ga terug naar de planning.")
        try:
            datum = date.fromisoformat(plan["datum"])
        except (TypeError, ValueError):
            raise HTTPException(404)
        campussen = await tarificatie.campussen(groep.huidig.get())
        assistenten = await tarificatie.assistenten(groep.huidig.get(), datum)
        # Een assistent die zelf registreert staat al als assistent aangeduid (nooit een arts: die kiest bewust).
        ik = request.session["user"]["email"].lower()
        eigen_assistent = None
        if not settings.demo_mode and ik not in {(a["email"] or "").lower() for a in artsen}:
            eigen_assistent = await tarificatie.eigen_assistent(groep.huidig.get(), ik, datum)
        comorbiditeiten = await patienten.comorbiditeit_opties()
        voorstel = demo.comorbiditeit_voorstel(plan["patient_id"]) if settings.demo_mode else await patienten.laatste_comorbiditeit(plan["patient_id"])
        gematcht = await procedures.voorgestelde_procedures(
            groep.huidig.get(), plan["beschrijving"], plan["arts_email"], plan["domein"], procedures.RESULTATEN
        )
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("tarificatie niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)

    return {
        "patient_id": plan["patient_id"],
        "patient": patienten.gegevens({**plan, **voorstel}),
        "planning_hash": plan["planning_hash"],
        "gematchte_procedures": gematcht,  # uit de lookup planning_voorstellen (verleden); de zoekfunctie zelf blijft enkel op tekst werken
        "voorinvulling": {**tarificatie.voorinvulling(plan, {c["campus_code"] for c in campussen}), "assistent": eigen_assistent},
        "opties": {
            "campussen": campussen,
            "artsen": [{"email": a["email"].lower(), "naam": a["naam"]} for a in artsen if a["email"]],
            "assistenten": assistenten,
            "regios": tarificatie.LICHAAMSREGIOS,
            "ambulant_gehospitaliseerd": tarificatie.AMBULANT_GEHOSPITALISEERD,
            "lateraliteiten": [{"code": c, "naam": n} for c, n in tarificatie.LATERALITEIT.items()],
            "comorbiditeiten": comorbiditeiten,
            "assistent_verplicht_boven_n": ASSISTENT_BOVEN_N,
            "infectie_types": markers.opties(),
        },
    }


@router.get("/procedures/catalogus")
async def catalogus_procedures():
    """Alle procedures met RIZIV-codes, door de frontend bij het openen van de app opgehaald en bijgehouden."""
    try:
        data = await procedures.catalogus()
    except Exception as exc:
        log.warning("catalogus niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    # De lijst wijzigt zelden: een uur in de browser bijhouden volstaat (admins niet: die willen wijzigingen meteen zien).
    return JSONResponse(data, headers={"Cache-Control": "no-store" if cache.omzeilen.get() else "private, max-age=3600"})


@router.get("/procedures")
async def zoek_procedures(request: Request, q: str = Query("", max_length=200), domein: str = "", voorkeur: str = "", k: int = Query(procedures.RESULTATEN, ge=1, le=50), sorteer: str = "fit"):
    """Procedures zoeken (tekst of RIZIV-code). Zonder zoekvraag: de populairste, eventueel per lichaamsregio."""
    if (domein and domein not in tarificatie.LICHAAMSREGIOS) or (voorkeur and voorkeur not in tarificatie.LICHAAMSREGIOS):
        raise HTTPException(422, "Onbekende lichaamsregio.")
    if sorteer not in procedures.SORTEREN:
        raise HTTPException(422, "Onbekende sortering.")
    if q.strip():
        demo.verbruik(request, "zoek")  # de zoektekst gaat naar Gemini (embedding)
    try:
        return await procedures.zoek(q, domein or None, k, sorteer, voorkeur or None)
    except Exception as exc:
        log.warning("procedures niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)


@router.get("/nomenclatuur/zoeken")
async def zoek_nomenclatuur(q: str = Query("", max_length=200), verblijf: Literal["ambulant", "gehospitaliseerd"] = "ambulant"):
    """RIZIV-nummers zoeken (nummer of tekst) voor de tarificatie; het verblijf volgt uit de ingreep."""
    try:
        return {"resultaten": await nomenclatuur_zoek.zoek(q, verblijf)}
    except Exception as exc:
        log.warning("nomenclatuur niet doorzocht fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)


class Selectie(BaseModel):
    zijde: Literal["Links", "Rechts", "Geen"]
    straal: int | None = Field(None, ge=1, le=5)


class ProcedureKeuze(BaseModel):
    procedure_key: str = Field(max_length=100)
    selecties: list[Selectie] = Field(min_length=1, max_length=10)


class BerekenVerzoek(BaseModel):
    ambulant_gehospitaliseerd: Literal["Ambulant", "Gehospitaliseerd"]
    procedures: list[ProcedureKeuze] = Field(min_length=1, max_length=20)


@router.post("/tarificatie/berekenen")
async def bereken_tarificatie(verzoek: BerekenVerzoek):
    """Voorstel voor de RIZIV-codes bij de gekozen procedures, zijden en stralen. Bewaart niets."""
    keys = [p.procedure_key for p in verzoek.procedures]
    if len(set(keys)) != len(keys):
        raise HTTPException(422, "Een procedure komt meer dan één keer voor.")
    try:
        gekozen, nomenclatuur = await tarificatie_codes.laad(keys)
    except tarificatie_codes.OnbekendeProcedure:
        raise HTTPException(422, "Onbekende procedure.")
    except Exception as exc:
        log.warning("tarificatie niet berekend fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)

    try:
        keuzes = tarificatie_codes.keuzes_van(gekozen, [[(s.zijde, s.straal) for s in k.selecties] for k in verzoek.procedures])
    except tarificatie_codes.OngeldigeKeuze:
        raise HTTPException(422, "Ongeldige straalkeuze voor deze procedure.")
    return tarificatie_codes.voorstel(
        gekozen, keuzes, tarificatie_codes.VERBLIJVEN[verzoek.ambulant_gehospitaliseerd], nomenclatuur
    )


async def _groep(request: Request) -> dict[str, str]:
    """De artsen van de groep ({e-mail: naam}); alle artsen van de groep mogen elkaars ingrepen, detailformulieren en
    brieven zien en bewerken. Alleen de ortho_group telt. Wie niet tot de groep hoort (geen arts, geen actieve assistent,
    geen admin), krijgt 403."""
    email = request.session["user"]["email"].lower()
    namen = {a["email"].lower(): a["naam"] for a in await ingrepen.artsen(groep.huidig.get())}
    if email not in namen and not ingrepen.mag_alle_artsen(email, await ingrepen.is_assistent(groep.huidig.get(), email, planning.vandaag())):
        raise HTTPException(403, "Geen toegang tot de historiek.")
    return namen


ALLE_ARTSEN = "alle"
ASSISTENT_BOVEN_N = None if settings.demo_mode else opslag.ASSISTENT_VERPLICHT_BOVEN_N  # de demo heeft geen assistenten: daar geldt de regel niet


@router.get("/ingrepen")
async def historiek(
    request: Request, arts: str = "", regio: str = "", q: str = Query("", max_length=100),
    van: str = "", tot: str = "", pagina: int = Query(1, ge=1, le=10000),
):
    """Reeds geregistreerde ingrepen, nieuwste eerst, met filters.

    `arts`: leeg = de ingelogde arts (of alle artsen als die geen arts van de groep is), `alle` = alle artsen van de groep, anders één arts. `q` is één zoekveld: ingreep-id, patiënt-id, opnamenummer of procedure.
    """
    if regio and regio not in tarificatie.LICHAAMSREGIOS:
        raise HTTPException(422, "Onbekende lichaamsregio.")
    try:
        datums = [date.fromisoformat(d) if d else None for d in (van, tot)]
    except ValueError:
        raise HTTPException(422, "Ongeldige datum.")
    try:
        namen = await _groep(request)
        ik = request.session["user"]["email"].lower()
        standaard = ik if ik in namen else None  # een arts opent met zijn eigen ingrepen; assistenten en admins met alle artsen
        if arts.lower() == ALLE_ARTSEN:
            emails = list(namen)
        elif arts:
            if arts.lower() not in namen:
                raise HTTPException(422, "Onbekende arts.")
            emails = [arts.lower()]
        else:
            emails = [standaard] if standaard else list(namen)
        eigen = {"ids": demo.eigen_ingrepen(request)} if settings.demo_mode else {}  # demo: enkel de eigen ingrepen
        resultaat = await ingrepen.zoek(emails, regio or None, datums[0], datums[1], q, pagina, **eigen)
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("ingrepen niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)

    return {
        "totaal": resultaat["totaal"],
        "pagina": pagina,
        "per_pagina": ingrepen.PER_PAGINA,
        "artsen": [{"email": e, "naam": n} for e, n in namen.items()],
        "eigen_arts": standaard,
        "regios": tarificatie.LICHAAMSREGIOS,
        "ingrepen": [ingrepen.ingreep_json(r, resultaat["procedures"], namen) for r in resultaat["rijen"]],
    }


@router.get("/brieven-overzicht")
async def overzicht_brieven(
    request: Request, arts: str = "", procedure_key: str = Query("", max_length=40), domein: str = Query("", max_length=60)
):
    """De 50 recentste AI-brieven van de groep met de correcties van de artsen."""
    if settings.demo_mode:
        raise HTTPException(404)  # zou de brieven van andere bezoekers tonen
    try:
        namen = await _groep(request)
        if arts and arts.lower() not in namen:
            raise HTTPException(422, "Onbekende arts.")
        rijen = await brieven_overzicht.brieven(list(namen), arts.lower() or None, procedure_key.strip() or None, domein or None)
        domeinen = await brieven_overzicht.domeinen(list(namen))
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("brievenoverzicht niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    return {
        "artsen": [{"email": e, "naam": n} for e, n in sorted(namen.items(), key=lambda x: x[1])],
        "domeinen": domeinen,
        "brieven": [
            brieven_overzicht.brief_json(r, namen) for r in rijen
        ],
    }


@router.get("/tarificatie/ingreep/{ingreep_id}")
async def bestaande_tarificatie(ingreep_id: int, request: Request):
    """Een reeds opgeslagen ingreep in dezelfde vorm als de nieuwe tarificatie, plus wat er opgeslagen staat.

    De opgeslagen codes worden getoond zoals ze zijn en niet opnieuw berekend. 404: onbekend of van een andere groep.
    """
    if not 0 < ingreep_id < 2**31:
        raise HTTPException(404)
    try:
        namen = await _groep(request)
        ingreep = await tarificatie.bestaande_ingreep(ingreep_id)
        if ingreep is None or (ingreep["arts_email"] or "").lower() not in namen:
            raise HTTPException(404)
        procedure_rijen, tarief = await tarificatie.opgeslagen_rijen(ingreep_id)
        sleutels = list(dict.fromkeys(r["procedure_key"] for r in procedure_rijen))
        gevonden = await procedures.bij_sleutels(sleutels)
        gekozen, nomenclatuur = await tarificatie_codes.laad(sleutels, streng=False)
        campussen = await tarificatie.campussen(groep.huidig.get())
        assistenten = await tarificatie.assistenten(groep.huidig.get(), ingreep["date_procedure"])
        comorbiditeiten = await patienten.comorbiditeit_opties()
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("bestaande tarificatie niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)

    voorinvulling = tarificatie.voorinvulling(
        {
            "datum": ingreep["date_procedure"].isoformat(), "campus_code": ingreep["campus_code"], "opname_id": ingreep["opname_id"],
            "ambulant_gehospitaliseerd": ingreep["ambulant_gehospitaliseerd"], "arts_email": ingreep["arts_email"],
            "domein": ingreep["domein"], "lateraliteit": ingreep["cd_ltrlty"], "beschrijving": None,
        },
        {c["campus_code"] for c in campussen},
    )
    return {
        "patient_id": ingreep["patient_id"],
        "patient": patienten.gegevens(ingreep),
        "gematchte_procedures": [],
        "voorinvulling": {**voorinvulling, "assistent": ingreep["assistent_interne_nummer"] or None},
        "opties": {
            "campussen": campussen,
            "artsen": [{"email": e, "naam": n} for e, n in namen.items()],
            "assistenten": assistenten,
            "regios": tarificatie.LICHAAMSREGIOS,
            "ambulant_gehospitaliseerd": tarificatie.AMBULANT_GEHOSPITALISEERD,
            "lateraliteiten": [{"code": c, "naam": n} for c, n in tarificatie.LATERALITEIT.items()],
            "comorbiditeiten": comorbiditeiten,
            "assistent_verplicht_boven_n": ASSISTENT_BOVEN_N,
            "infectie_types": markers.opties(),
        },
        "opgeslagen": {
            "ingreep_id": ingreep_id,
            "markers": markers.uit_rij(ingreep),
            "procedure_key": ingreep["procedure_key"],
            "procedures": tarificatie.opgeslagen_procedures(procedure_rijen, gevonden),
            "procedure_details": procedure_details.uit_rijen(procedure_rijen, ingreep),
            "rijen": tarificatie.opgeslagen_codes(tarief, gekozen, nomenclatuur),
        },
    }


def _formulier(naam: str) -> detailformulier.Formulier:
    """Het formulier uit de whitelist, of 404 (onbekende naam)."""
    f = detailformulier.formulier_van(naam)
    if f is None:
        raise HTTPException(404)
    return f


@router.get("/detailformulier-voor/{formulier}")
async def detailformulier_voor_procedure(formulier: str, request: Request, procedure_key: str = Query("", max_length=60)):
    """Het detailformulier van een procedure die nog niet bewaard is (de popup "Details" in de tarificatie): dezelfde inhoud als bij
    een bestaande ingreep, maar zonder ingreep en zonder bewaarde details. De voorstellen komen van de ingelogde arts en de groep.
    Bewaart niets; 404 voor een onbekend formulier."""
    _formulier(formulier)
    try:
        namen = await _groep(request)
        opties = await detailformulier.opties(formulier)
        if detailformulier.FORMULIEREN[formulier].algemeen_per_procedure and procedure_key:
            opties = {**opties, **await detailformulier.algemene_opties_voor_procedures(detailformulier.FORMULIEREN[formulier], [procedure_key])}
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("detailformulier niet geladen formulier=%s fout=%s", formulier, fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    try:
        ik = request.session["user"]["email"].lower()
        bron = [a["email"] for a in await ingrepen.artsen(demo.PREFILL_GROEP)] if settings.demo_mode else list(namen)
        voorstellen = await detailformulier.prefills_formulier(formulier, {"details": None, "procedure_key": procedure_key or None, "arts_email": ik if ik in namen else ""}, bron)
    except Exception as exc:  # zonder voorstellen blijft het formulier bruikbaar
        log.warning("prefills detailformulier niet berekend formulier=%s fout=%s", formulier, fout_tekst(exc))
        voorstellen = {}
    return {
        "operatienummer": None,
        "ingreep": None,
        "procedures": [{"procedure_key": procedure_key, "naam": None}] if procedure_key else [],
        "details": {},
        "prefills": voorstellen,
        "prefills_vraag": False,
        **opties,
    }


@router.get("/detailformulier/{formulier}/{ingreep_id}")
async def detailformulier_openen(formulier: str, ingreep_id: int, request: Request):
    """Het opgeslagen detailformulier met de keuzelijsten.

    404: onbekend formulier, onbekende ingreep, ingreep van een arts buiten de groep of een ingreep met een ander detailformulier.
    """
    _formulier(formulier)
    if not 0 < ingreep_id < 2**31:
        raise HTTPException(404)
    try:
        namen = await _groep(request)
        ingreep = await detailformulier.ingreep_met_details(ingreep_id)
        if ingreep is None or (ingreep["arts_email"] or "").lower() not in namen:
            raise HTTPException(404)
        if not await detailformulier.hoort_bij_formulier(ingreep, formulier):
            raise HTTPException(404)
        procedure_rijen, tarief_rijen = await tarificatie.opgeslagen_rijen(ingreep_id)
        opties = await detailformulier.opties(formulier)
        if detailformulier.FORMULIEREN[formulier].algemeen_per_procedure:
            opties = {**opties, **await detailformulier.algemene_opties_voor_procedures(detailformulier.FORMULIEREN[formulier], [r["procedure_key"] for r in procedure_rijen if r["procedure_key"]])}
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("detailformulier niet geladen formulier=%s fout=%s", formulier, fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)

    try:
        # groep = artsen van de huidige groep; in de demo die van AZDelta (de bezoeker kiest in de popup of hij ze gebruikt)
        bron = [a["email"] for a in await ingrepen.artsen(demo.PREFILL_GROEP)] if settings.demo_mode else list(namen)
        voorstellen = await detailformulier.prefills_formulier(formulier, ingreep, bron)
    except Exception as exc:  # zonder voorstellen blijft het formulier bruikbaar
        log.warning("prefills detailformulier niet berekend formulier=%s fout=%s", formulier, fout_tekst(exc))
        voorstellen = {}

    nummer = None
    if formulier == "_3Rug":  # enkel de rug heeft een operatienummer (`CD_BILL`); zonder voorstel blijft het veld leeg
        try:
            codes = [t["nomenclatuur"] for t in tarief_rijen if t["nomenclatuur"]]
            nummer = tarificatie_codes.operatienummer(tarief_rijen, await tarificatie_codes.nomenclatuur_van(codes)) if codes else None
        except Exception as exc:
            log.warning("operatienummer niet berekend fout=%s", fout_tekst(exc))

    return {
        "operatienummer": nummer,
        "ingreep": {
            "ingreep_id": ingreep_id,
            "patient_id": ingreep["patient_id"],
            "datum": ingreep["date_procedure"].isoformat(),
            "arts": namen.get((ingreep["arts_email"] or "").lower()),
            "revisie": str(ingreep.get("revisie")).lower() == "true",  # kolom is tekst
        },
        "procedures": [{"procedure_key": r["procedure_key"], "naam": r["procedure_name"]} for r in procedure_rijen],
        "details": detailformulier.details_json(ingreep["details"]),
        "prefills": voorstellen,
        "prefills_vraag": settings.demo_mode and bool(voorstellen),  # demo: de frontend vraagt of de voorstellen gebruikt worden
        **opties,
    }


@router.get("/generic-formulier-voor")
async def generic_formulier_voor_procedure(request: Request, procedure_key: str = Query("", max_length=60)):
    """Het generieke detailformulier van een procedure die nog niet bewaard is (popup "Details" in de tarificatie). Bewaart niets."""
    try:
        await _groep(request)
        velden = await generic_formulier.formulier(procedure_key) if procedure_key else None
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("generiek formulier niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    return {
        "ingreep": None,
        "procedures": [{"procedure_key": procedure_key, "naam": None}] if procedure_key else [],
        "details": {},
        "formulier": velden or generic_formulier.leeg_formulier(procedure_key or None),
    }


@router.get("/generic-formulier/{ingreep_id}")
async def generic_formulier_openen(ingreep_id: int, request: Request):
    """Het generieke detailformulier: de velden en keuzelijsten van de hoofdprocedure van de ingreep, met de opgeslagen waarden.

    404 zoals bij de andere detailformulieren (onbekende ingreep, arts buiten de groep, ingreep met een ander detailformulier).
    """
    if not 0 < ingreep_id < 2**31:
        raise HTTPException(404)
    try:
        namen = await _groep(request)
        ingreep = await detailformulier.ingreep_met_details(ingreep_id)
        if ingreep is None or (ingreep["arts_email"] or "").lower() not in namen:
            raise HTTPException(404)
        if not await detailformulier.hoort_bij_formulier(ingreep, generic_formulier.FORMULIER):
            raise HTTPException(404)
        procedure_rijen, _ = await tarificatie.opgeslagen_rijen(ingreep_id)
        velden = await generic_formulier.formulier(ingreep["procedure_key"]) if ingreep["procedure_key"] else None
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("generiek formulier niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)

    return {
        "ingreep": {
            "ingreep_id": ingreep_id,
            "patient_id": ingreep["patient_id"],
            "datum": ingreep["date_procedure"].isoformat(),
            "arts": namen.get((ingreep["arts_email"] or "").lower()),
        },
        "procedures": [{"procedure_key": r["procedure_key"], "naam": r["procedure_name"]} for r in procedure_rijen],
        "details": detailformulier.details_json(ingreep["details"]),
        "formulier": velden or generic_formulier.leeg_formulier(ingreep["procedure_key"]),
    }


class GenericOpslaan(BaseModel):
    details: dict[str, str | list[str] | bool | int | float]  # plat, sleutels = `technical_names` (zonder voorvoegsel)


@router.post("/generic-formulier/{ingreep_id}")
async def generic_formulier_opslaan(ingreep_id: int, verzoek: GenericOpslaan, request: Request):
    """Slaat het generieke detailformulier op (vervangt `details`). De server controleert de velden en de verplichte velden,
    en laat waarden van verborgen velden weg. 404 zoals bij het openen, 422 bij een ongeldige of onvolledige invoer."""
    if not 0 < ingreep_id < 2**31:
        raise HTTPException(404)
    try:
        namen = await _groep(request)
        ingreep = await detailformulier.ingreep_met_details(ingreep_id)
        if ingreep is None or (ingreep["arts_email"] or "").lower() not in namen:
            raise HTTPException(404)
        if not await detailformulier.hoort_bij_formulier(ingreep, generic_formulier.FORMULIER):
            raise HTTPException(404)
        formulier = await generic_formulier.formulier(ingreep["procedure_key"]) if ingreep["procedure_key"] else generic_formulier.leeg_formulier(None)
        details = generic_formulier.valideer(formulier, verzoek.details)
        await opslag.bewaar_details(ingreep_id, generic_formulier.FORMULIER, details)
    except HTTPException:
        raise
    except opslag.IngreepOnbekend:
        raise HTTPException(404)
    except opslag.OpslagFout as fout:
        raise HTTPException(422, str(fout))
    except Exception as exc:
        log.warning("generiek formulier niet opgeslagen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "Opslaan is mislukt. Er is niets bewaard."}, status_code=503)
    return {"ingreep_id": ingreep_id}


class Rijkeuze(BaseModel):
    code: str = Field(max_length=20)
    zijde: Literal["Links", "Rechts"] | None = None
    straal: int | None = Field(None, ge=1, le=5)


class Comorbiditeit(BaseModel):
    codes: list[str] = Field(max_length=20)
    andere: str | None = Field(None, max_length=200)


class Markers(BaseModel):
    revisie: bool
    infectie: bool
    infectie_types: list[str] = Field(max_length=10)
    infectie_tekst: str | None = Field(None, max_length=500)
    amyloidose: bool
    markering: bool
    markering_tekst: str | None = Field(None, max_length=1000)


class ProcedureDetails(BaseModel):
    """Het detailformulier en de snelle notitie van één gekozen rij (procedure + zijde), uit de popups in de tarificatie."""
    procedure_key: str = Field(max_length=100)
    zijde: Literal["Links", "Rechts", "Geen"]
    formulier: str | None = Field(None, max_length=60)
    details: dict[str, str | list[str] | bool | int | float] | None = None  # plat, sleutels van het formulier (zie detailformulier / generic_formulier)
    notitie: str | None = Field(None, max_length=2000)


class TarificatieOpslaan(BaseModel):
    datum: date
    campus_code: str = Field(max_length=20)
    opname_id: str = Field(pattern=r"^\d{8,9}$")
    ambulant_gehospitaliseerd: Literal["Ambulant", "Gehospitaliseerd"]
    arts_email: str = Field(max_length=200)
    hulp: Literal["geen", "assistent", "collega"]
    hulp_id: str | None = Field(None, max_length=200)
    regio: str = Field(max_length=50)
    lateraliteit: str = Field(max_length=20)  # SNOMED-code
    procedures: list[ProcedureKeuze] = Field(min_length=1, max_length=20)
    rijen: list[Rijkeuze] = Field(min_length=1, max_length=100)
    comorbiditeit: Comorbiditeit | None = None  # de keuze in de kaart Patiëntgegevens; verplicht bij een nieuwe gehospitaliseerde ingreep
    markers: Markers | None = None  # de kaart Kwalitatieve markers; zonder blijft een bestaande ingreep zoals ze was (nieuw: alles uit)
    procedure_details: list[ProcedureDetails] | None = Field(None, max_length=40)  # details en notitie per rij; zonder blijft wat er stond


class NieuweTarificatie(TarificatieOpslaan):
    patient_id: str = Field(max_length=40)
    planning_hash: str


def _opslag_invoer(v: TarificatieOpslaan) -> dict:
    return {
        **v.model_dump(exclude={"procedures", "rijen", "patient_id", "planning_hash", "comorbiditeit", "markers", "procedure_details"}),
        "procedures": [{"procedure_key": p.procedure_key, "selecties": [(s.zijde, s.straal) for s in p.selecties]} for p in v.procedures],
        "rijen": [r.model_dump() for r in v.rijen],
    }


async def _comorbiditeit(verzoek: TarificatieOpslaan) -> dict | None:
    """De kolomwaarden van de gekozen comorbiditeit, of None als de arts er geen meestuurde. 422 bij een ongeldige keuze."""
    if verzoek.comorbiditeit is None:
        return None
    try:
        return patienten.valideer(verzoek.comorbiditeit.codes, verzoek.comorbiditeit.andere, await patienten.comorbiditeit_opties())
    except patienten.ComorbiditeitFout as fout:
        raise HTTPException(422, str(fout))


def _procedure_details(verzoek: TarificatieOpslaan) -> list[dict] | None:
    """De details en notities per rij, of None als de client ze niet meestuurde (dan blijft wat er stond)."""
    return None if verzoek.procedure_details is None else [p.model_dump() for p in verzoek.procedure_details]


def _markers(verzoek: TarificatieOpslaan) -> dict:
    """De kolomwaarden van de kwalitatieve markers, of {} als de arts ze niet meestuurde. 422 bij een ongeldige keuze."""
    if verzoek.markers is None:
        return {}
    try:
        return markers.valideer(verzoek.markers.model_dump())
    except markers.MarkersFout as fout:
        raise HTTPException(422, str(fout))


@router.post("/tarificatie/opslaan")
async def nieuwe_tarificatie_opslaan(verzoek: NieuweTarificatie, request: Request):
    """Slaat een nieuwe ingreep op, vanuit de planning. Antwoord: {ingreep_id}.

    Zelfde controles als bij het openen: 404 (onbekende patiënt, andere groep, arts buiten de groep), 409 (planning gewijzigd).
    422 ook bij een nieuwe gehospitaliseerde of Sciensano-ingreep zonder comorbiditeit en bij een procedure met N-waarde > 200 zonder assistent of collega arts (bij een bestaande ingreep of ambulant geldt dit niet).
    """
    if not HASH_RE.match(verzoek.planning_hash):
        raise HTTPException(404)
    gebruiker = request.session["user"]["email"].lower()
    try:
        plan = await tarificatie.geplande_ingreep(groep.huidig.get(), verzoek.patient_id, tarificatie.vroegste_datum(planning.vandaag()))
        if plan is None:
            raise HTTPException(404)
        if plan["planning_hash"] != verzoek.planning_hash:
            raise HTTPException(409, "De planning is ondertussen gewijzigd. Ga terug naar de planning.")
        artsen = await planning.artsen(groep.huidig.get())
        plan_arts = (plan["arts_email"] or "").lower()  # leeg bij een nieuwe ingreep uit Zoek patiënt: de arts kiest in het formulier
        if plan_arts and plan_arts not in {a["email"].lower() for a in artsen if a["email"]}:
            raise HTTPException(404)
        rijen = await opslag.voorbereiden(groep.huidig.get(), _opslag_invoer(verzoek), gebruiker, plan["patient_id"])
        comorbiditeit = await _comorbiditeit(verzoek)
        rijen["ingreep"].update(_markers(verzoek))
        if comorbiditeit is None and rijen["ingreep"]["ambulant_gehospitaliseerd"] == "Gehospitaliseerd":
            raise HTTPException(422, "Vul eerst de comorbiditeiten van de patiënt in (verplicht bij een gehospitaliseerde patiënt).")
        if ASSISTENT_BOVEN_N is not None and rijen["hoogste_n"] > ASSISTENT_BOVEN_N and rijen["hulp"] == "geen":
            raise HTTPException(422, f"Duid een assistent of collega arts aan (verplicht bij een procedure met een N-waarde hoger dan {ASSISTENT_BOVEN_N}).")
        if comorbiditeit is None and rijen["sciensano"]:
            raise HTTPException(422, "Vul eerst de comorbiditeiten van de patiënt in (verplicht bij een ingreep die naar Sciensano gaat).")
        rijen["ingreep"].update(await patienten.momentopname(groep.huidig.get(), plan["patient_id"], comorbiditeit))
        await procedure_details.valideer(_procedure_details(verzoek), rijen, nieuw=True)
        ingreep_id = await opslag.bewaar(None, rijen)
        demo.onthoud(request, ingreep_id)
    except HTTPException:
        raise
    except opslag.OpslagFout as fout:
        raise HTTPException(422, str(fout))
    except Exception as exc:
        log.warning("tarificatie niet opgeslagen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "Opslaan is mislukt. Er is niets bewaard."}, status_code=503)
    log.info("ingreep opgeslagen nieuw")
    return {"ingreep_id": ingreep_id}


@router.put("/tarificatie/ingreep/{ingreep_id}")
async def bestaande_tarificatie_opslaan(ingreep_id: int, verzoek: TarificatieOpslaan, request: Request):
    """Werkt een bestaande ingreep bij (procedures en tarificatie worden vervangen). 404 zoals bij het openen."""
    if not 0 < ingreep_id < 2**31:
        raise HTTPException(404)
    gebruiker = request.session["user"]["email"].lower()
    try:
        namen = await _groep(request)
        ingreep = await tarificatie.bestaande_ingreep(ingreep_id)
        if ingreep is None or (ingreep["arts_email"] or "").lower() not in namen:
            raise HTTPException(404)
        rijen = await opslag.voorbereiden(groep.huidig.get(), _opslag_invoer(verzoek), gebruiker)
        rijen["ingreep"].update(_markers(verzoek))
        rijen["ingreep"].update(await patienten.momentopname(groep.huidig.get(), ingreep["patient_id"], await _comorbiditeit(verzoek)))
        await procedure_details.valideer(_procedure_details(verzoek), rijen, nieuw=False)
        await opslag.bewaar(ingreep_id, rijen)
    except HTTPException:
        raise
    except opslag.IngreepOnbekend:
        raise HTTPException(404)
    except opslag.OpslagFout as fout:
        raise HTTPException(422, str(fout))
    except Exception as exc:
        log.warning("tarificatie niet opgeslagen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "Opslaan is mislukt. Er is niets bewaard."}, status_code=503)
    log.info("ingreep opgeslagen bijgewerkt")
    return {"ingreep_id": ingreep_id}


class DetailformulierOpslaan(BaseModel):
    details: dict[str, str | list[str]]  # plat, sleutels `<voorvoegsel><naam>` van het formulier


@router.post("/detailformulier/{formulier}/{ingreep_id}")
async def detailformulier_opslaan(formulier: str, ingreep_id: int, verzoek: DetailformulierOpslaan, request: Request):
    """Slaat het detailformulier op (vervangt `details`). 404 zoals bij het openen."""
    f = _formulier(formulier)
    if not 0 < ingreep_id < 2**31:
        raise HTTPException(404)
    try:
        details = opslag.valideer_details(f, verzoek.details)
        namen = await _groep(request)
        ingreep = await detailformulier.ingreep_met_details(ingreep_id)
        if ingreep is None or (ingreep["arts_email"] or "").lower() not in namen:
            raise HTTPException(404)
        if not await detailformulier.hoort_bij_formulier(ingreep, formulier):
            raise HTTPException(404)
        await opslag.bewaar_details(ingreep_id, formulier, details)
    except HTTPException:
        raise
    except opslag.IngreepOnbekend:
        raise HTTPException(404)
    except opslag.OpslagFout as fout:
        raise HTTPException(422, str(fout))
    except Exception as exc:
        log.warning("detailformulier niet opgeslagen formulier=%s fout=%s", formulier, fout_tekst(exc))
        return JSONResponse({"detail": "Opslaan is mislukt. Er is niets bewaard."}, status_code=503)
    return {"ingreep_id": ingreep_id}


async def _brief_ingreep(ingreep_id: int, request: Request) -> tuple[dict, dict[str, str]]:
    """De ingreep voor de brief, of 404 (onbekend of van een andere arts)."""
    if not 0 < ingreep_id < 2**31:
        raise HTTPException(404)
    namen = await _groep(request)
    ingreep = await brief.ingreep(ingreep_id)
    if ingreep is None or (ingreep["arts_email"] or "").lower() not in namen:
        raise HTTPException(404)
    return ingreep, namen


def _ingreep_kop(ingreep: dict, namen: dict[str, str]) -> dict:
    return {
        "ingreep_id": ingreep["ingreep_id"], "patient_id": ingreep["patient_id"], "datum": ingreep["date_procedure"].isoformat(),
        "arts": namen.get((ingreep["arts_email"] or "").lower()), "domein": ingreep["domein"], "detailformulier": ingreep["detailformulier"],
    }


@router.get("/brief/{ingreep_id}")
async def brief_voorbereiden(ingreep_id: int, request: Request):
    """De bestaande brief (indien er een is) en alles wat het AI-model zou krijgen, om te inspecteren. Roept Gemini niet aan."""
    try:
        ingreep, namen = await _brief_ingreep(ingreep_id, request)
        voorbereid = await brief.voorbereiden(ingreep, groep.huidig.get())
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("brief niet voorbereid fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    return {"ingreep": _ingreep_kop(ingreep, namen), **voorbereid}


@router.get("/brief/{ingreep_id}/tekst")
async def brief_tekst(ingreep_id: int, request: Request):
    """Enkel de bewaarde brieftekst (404 als er geen is), om hem in een lijst te tonen zonder de prompt op te bouwen."""
    try:
        await _brief_ingreep(ingreep_id, request)
        bewaard = await brief.bewaarde_brief(ingreep_id)
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("brieftekst niet geladen fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    if bewaard is None:
        raise HTTPException(404)
    return bewaard


@router.post("/brief/{ingreep_id}/genereren")
async def brief_genereren(ingreep_id: int, request: Request):
    """Laat het AI-model een brief schrijven. De prompt wordt hier opnieuw opgebouwd (nooit van de client overgenomen) en
    teruggegeven, zodat te zien is wat er verstuurd werd. De brief wordt pas bewaard met PUT."""
    demo.verbruik(request, "brief")
    try:
        ingreep, _ = await _brief_ingreep(ingreep_id, request)
        voorbereid = await brief.voorbereiden(ingreep, groep.huidig.get())
        if not voorbereid["kan_genereren"]:
            return JSONResponse({"detail": " ".join(voorbereid["waarschuwingen"])}, status_code=503)
        tekst = await brief.genereer(voorbereid["prompt"])
    except HTTPException:
        raise
    except brief.BriefFout as fout:
        log.warning("brief niet gegenereerd")
        return JSONResponse({"detail": str(fout)}, status_code=503)
    except Exception as exc:
        log.warning("brief niet gegenereerd fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De brief kon niet worden gemaakt. Probeer het zo meteen opnieuw."}, status_code=503)
    log.info("brief gegenereerd tekens=%d", len(tekst))
    return {"brief": tekst, "prompt": voorbereid["prompt"]}


class BriefOpslaan(BaseModel):
    tekst: str = Field(min_length=1, max_length=brief.MAX_BRIEF)
    origineel: str | None = Field(None, max_length=brief.MAX_BRIEF)  # de AI-tekst bij een nieuw gegenereerde brief


@router.put("/brief/{ingreep_id}")
async def brief_opslaan(ingreep_id: int, verzoek: BriefOpslaan, request: Request):
    """Bewaart de brief (zoals de arts hem nalas). Met `origineel` wordt ook de AI-versie bewaard, anders blijft die ongewijzigd."""
    try:
        ingreep, _ = await _brief_ingreep(ingreep_id, request)
        await brief.bewaar(ingreep, verzoek.tekst, verzoek.origineel)
    except HTTPException:
        raise
    except brief.BriefFout as fout:
        raise HTTPException(422, str(fout))
    except Exception as exc:
        log.warning("brief niet opgeslagen ingreep=%s fout=%s", ingreep_id, fout_tekst(exc))
        return JSONResponse({"detail": "Opslaan is mislukt. Er is niets bewaard."}, status_code=503)
    log.info("brief opgeslagen")
    # Voor het zoeken in de chat: best effort en kort (het indexeerscript haalt het anders later in); nooit een fout naar de arts.
    try:
        await asyncio.wait_for(chat_embeddings.probeer_te_indexeren(ingreep_id), timeout=8)
    except Exception:
        pass
    return {"ingreep_id": ingreep_id}


@router.delete("/ingrepen/{ingreep_id}")
async def verwijder_ingreep(ingreep_id: int, request: Request):
    """Verwijdert een ingreep definitief. Alle artsen van de groep mogen dit; ingrepen van een andere groep geven 404."""
    if not 0 < ingreep_id < 2**31:
        raise HTTPException(404)
    try:
        namen = await _groep(request)
        ingreep = await tarificatie.bestaande_ingreep(ingreep_id)
        if ingreep is None or (ingreep["arts_email"] or "").lower() not in namen:
            raise HTTPException(404)
        await opslag.verwijder(ingreep_id)
    except HTTPException:
        raise
    except opslag.IngreepOnbekend:
        raise HTTPException(404)
    except Exception as exc:
        log.warning("ingreep niet verwijderd fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "Verwijderen is mislukt. Er is niets verwijderd."}, status_code=503)
    return {"ingreep_id": ingreep_id}


@router.get("/demo/patienten")
async def demo_patienten():
    """De acht fictieve patiënten van de landingspagina (enkel in demo-modus)."""
    if not settings.demo_mode:
        raise HTTPException(404)
    return {"patienten": demo.kaarten()}


@router.post("/demo/start/{nr}")
async def demo_start(nr: int):
    """Zet de geplande ingreep van de gekozen demopatiënt op vandaag. Antwoord: {patient_id, planning_hash} voor de tarificatielink."""
    if not settings.demo_mode:
        raise HTTPException(404)
    profiel = demo.profiel(nr)
    if profiel is None:
        raise HTTPException(404)
    try:
        resultaat = await demo.start(profiel, planning.vandaag())
    except Exception as exc:
        log.warning("demo niet gestart fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    if resultaat is None:
        log.warning("demopatient ontbreekt nr=%d", nr)
        return JSONResponse({"detail": "Deze demopatiënt staat niet in de database."}, status_code=503)
    return resultaat


async def _planning_arts(email: str) -> str | None:
    """De arts voor een nieuwe planning: de ingelogde gebruiker als die een arts is (actief, met RIZIV-nummer), anders niemand;
    de arts kiest dan zelf in het tarificatieformulier."""
    artsen = {a["email"].lower() for a in await planning.artsen(groep.huidig.get()) if a["email"]}
    return email if email in artsen else None


@router.get("/patienten/{patient_id}")
async def zoek_patient(patient_id: str, request: Request):
    """Een patiënt opzoeken op patiëntnummer (uit het EPD): kaartgegevens, alle ingrepen van de groep en de planning die nog
    getarificeerd moet worden. `patient` is null als de patiënt niet bestaat (vermoedelijk een spoedopname).
    """
    if settings.demo_mode:
        raise HTTPException(404)
    patient_id = patient_id.strip()
    if not patient_zoek.PATIENT_ID_RE.match(patient_id):
        raise HTTPException(422, "Ongeldig patiëntnummer.")
    try:
        namen = await _groep(request)
        rij = await patienten.laad(groep.huidig.get(), patient_id)
        resultaat = await ingrepen.zoek(list(namen), None, None, None, "", 1, patient_id=patient_id)
        lijst = [ingrepen.ingreep_json(r, resultaat["procedures"], namen) for r in resultaat["rijen"]]
        plan = await tarificatie.geplande_ingreep(groep.huidig.get(), patient_id, tarificatie.vroegste_datum(planning.vandaag()))
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("patiënt niet gezocht fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "De database is even niet bereikbaar."}, status_code=503)
    return {
        "patient_id": patient_id,
        "patient": patienten.gegevens(rij) if rij else None,
        "ingrepen": lijst,
        "planning": patient_zoek.zichtbare_planning(plan, lijst, set(namen), namen) if rij else None,
        "patient_id_regel": patient_zoek.patient_id_regel(groep.huidig.get()),  # {patroon, uitleg} voor een nieuwe patiënt, of null
    }


class NieuwePatient(BaseModel):
    patient_id: str = Field(pattern=patient_zoek.PATIENT_ID_PATROON)
    geslacht: Literal["man", "vrouw"]
    geboortedatum: date
    asa_klasse: Literal["ASA klasse I", "ASA klasse II", "ASA klasse III", "ASA klasse IV", "ASA klasse V"] | None = None
    lengte: int | None = None  # cm, hele getallen (bigint)
    gewicht: int | None = None  # kg


@router.post("/patienten")
async def nieuwe_patient(verzoek: NieuwePatient, request: Request):
    """Maakt een patiënt aan die niet in het EPD-overzicht staat (spoedopname), met een minimale planning (vandaag; is de gebruiker een arts, dan
    die arts, anders kiest de arts in de tarificatie). Antwoord: {patient_id, planning_hash} voor de gewone tarificatielink. Elk lid van de groep mag dit."""
    if settings.demo_mode:
        raise HTTPException(404)
    email = request.session["user"]["email"].lower()
    try:
        await _groep(request)
        arts = await _planning_arts(email)
        vandaag = planning.vandaag()
        regel = patient_zoek.patient_id_regel(groep.huidig.get())
        if not patient_zoek.klopt_patient_id(groep.huidig.get(), verzoek.patient_id):
            raise HTTPException(422, f"Een patiëntnummer heeft {regel['uitleg']}. Controleer het nummer in het EPD.")
        patient_zoek.valideer(verzoek.geboortedatum, verzoek.lengte, verzoek.gewicht, vandaag)
        if await patienten.laad(groep.huidig.get(), verzoek.patient_id):
            raise HTTPException(409, "Dit patiëntnummer bestaat al. Zoek de patiënt opnieuw.")
        hash_ = await patient_zoek.maak_aan(
            groep.huidig.get(), verzoek.patient_id, verzoek.geslacht, verzoek.geboortedatum, verzoek.lengte, verzoek.gewicht, arts, vandaag, verzoek.asa_klasse
        )
    except HTTPException:
        raise
    except patient_zoek.PatientFout as fout:
        raise HTTPException(409 if "bestaat al" in str(fout) else 422, str(fout))
    except Exception as exc:
        log.warning("patiënt niet aangemaakt fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "Aanmaken is mislukt. Er is niets bewaard."}, status_code=503)
    log.info("patiënt aangemaakt")
    return {"patient_id": verzoek.patient_id, "planning_hash": hash_}


@router.post("/patienten/{patient_id}/nieuwe-ingreep")
async def nieuwe_ingreep_voor_patient(patient_id: str, request: Request):
    """Start een nieuwe ingreep voor een bestaande patiënt zonder planning (bv. een tweede ingreep in spoed): zet de planning op
    vandaag (de arts kiest in de tarificatie). 409 als er al een geplande ingreep te tarificeren is (gebruik die). Antwoord: {patient_id, planning_hash}."""
    if settings.demo_mode:
        raise HTTPException(404)
    patient_id = patient_id.strip()
    if not patient_zoek.PATIENT_ID_RE.match(patient_id):
        raise HTTPException(422, "Ongeldig patiëntnummer.")
    email = request.session["user"]["email"].lower()
    try:
        namen = await _groep(request)
        arts = await _planning_arts(email)
        if not await patienten.laad(groep.huidig.get(), patient_id):
            raise HTTPException(404)
        vandaag = planning.vandaag()
        resultaat = await ingrepen.zoek(list(namen), None, None, None, "", 1, patient_id=patient_id)
        lijst = [ingrepen.ingreep_json(r, resultaat["procedures"], namen) for r in resultaat["rijen"]]
        plan = await tarificatie.geplande_ingreep(groep.huidig.get(), patient_id, tarificatie.vroegste_datum(vandaag))
        if patient_zoek.zichtbare_planning(plan, lijst, set(namen)):
            raise HTTPException(409, "Er is al een geplande ingreep voor deze patiënt. Start de tarificatie daarvan.")
        hash_ = await patient_zoek.zet_planning(groep.huidig.get(), patient_id, arts, vandaag)
        if hash_ is None:
            raise HTTPException(404)
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("nieuwe ingreep niet gestart fout=%s", fout_tekst(exc))
        return JSONResponse({"detail": "Starten is mislukt. Er is niets bewaard."}, status_code=503)
    log.info("nieuwe ingreep gestart voor bestaande patiënt")
    return {"patient_id": patient_id, "planning_hash": hash_}
