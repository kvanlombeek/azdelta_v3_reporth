"""Opslaan van de tarificatie (nieuw en bestaand) en van het detailformulier.

Twee stappen, zodat elke stap apart te testen is:
- `voorbereiden()` controleert de invoer en bouwt de rijen (leest enkel; alle afgeleide waarden komen uit de database,
  niet van de client). Elke query krijgt `ortho_group`, zodat een tweede groep later enkel een andere waarde nodig heeft.
- `bewaar()` schrijft alles in één transactie weg.
"""

import re
from typing import Any

from psycopg.types.json import Jsonb

from app import db, detailformulier, tarificatie, tarificatie_codes
from app import markers as markers_module
from app.formulier_override import formulier_voor
from app.sciensano import is_sciensano
from app.tarificatie_codes import VERBLIJVEN, hoofdcode



class OpslagFout(Exception):
    """Ongeldige invoer; de boodschap is bedoeld voor de gebruiker (422)."""


class IngreepOnbekend(Exception):
    pass


ARTS_SQL = """
SELECT naam, email, rizivnr, internnummer
FROM procedures_production.artsen
WHERE actief AND rizivnr <> '' AND ortho_group = %(ortho_group)s AND lower(email) = %(email)s
"""

# Boven deze N-waarde (van de hoofdcode van de procedures; de hoogste telt) is een assistent of collega arts verplicht (nieuwe ingrepen).
ASSISTENT_VERPLICHT_BOVEN_N = 200

# `imported` = true markeert wat via v3 is aangemaakt (om dev-registraties later makkelijk te verwijderen).
# Enkel bij een nieuwe ingreep: een bestaande (Retool-)ingreep die in v3 bijgewerkt wordt, blijft zoals ze was.
# Comorbiditeit en `patient_gegevens` zijn een kopie van de patiënt op het moment van opslaan (zie patienten.momentopname);
# een update overschrijft ze enkel als de patiënt iets heeft (in Python, zie `samenvoegen`). De kwalitatieve markers (zie `markers.py`) komen uit de keuze van de arts; zonder keuze (oudere client) staan ze uit.
INSERT_INGREEP_SQL = """
INSERT INTO procedures_production.ingrepen (
    date_entry, arts_email, arts, arts_riziv_nummer, assistent_interne_nummer, assistent, ziekenhuis, campus_code, campus_naam,
    date_procedure, ambulant_gehospitaliseerd, cd_ltrlty, lateraliteit, revisie, infectie, patient_id, opname_id, domein,
    procedure_key, user_retool, amyloidose_biopsie, markering, markering_tekst, infectie_informatie, infectie_extra_tekst,
    imported, cd_comorb, comorbiditeiten, tx_comorb_oth, patient_gegevens
) VALUES (
    CURRENT_TIMESTAMP, %(arts_email)s, %(arts)s, %(arts_riziv_nummer)s, %(assistent_interne_nummer)s, %(assistent)s,
    %(ziekenhuis)s, %(campus_code)s, %(campus_naam)s, %(date_procedure)s, %(ambulant_gehospitaliseerd)s, %(cd_ltrlty)s,
    %(lateraliteit)s, %(revisie)s, %(infectie)s, %(patient_id)s, %(opname_id)s, %(domein)s, %(procedure_key)s, %(user_retool)s,
    %(amyloidose_biopsie)s, %(markering)s, %(markering_tekst)s, %(infectie_informatie)s, %(infectie_extra_tekst)s,
    true, %(cd_comorb)s, %(comorbiditeiten)s, %(tx_comorb_oth)s, %(patient_gegevens)s
)
RETURNING ingreep_id
"""
# Wat er al staat, om bij een update te behouden wat de patiënt niet vervangt (zie `samenvoegen`). FOR UPDATE: niemand wijzigt de rij tussendoor.
# Bewust geen COALESCE/CASE met parameters in SQL: PostgreSQL kan het type van zo'n parameter niet altijd afleiden (AmbiguousParameter).
BESTAAND_SQL = """
SELECT cd_comorb, comorbiditeiten, tx_comorb_oth, patient_gegevens,
       revisie, infectie, infectie_informatie, infectie_extra_tekst, amyloidose_biopsie, markering, markering_tekst
FROM procedures_production.ingrepen WHERE ingreep_id = %(ingreep_id)s
FOR UPDATE
"""
UPDATE_INGREEP_SQL = """
UPDATE procedures_production.ingrepen SET
    date_entry = CURRENT_TIMESTAMP, arts_email = %(arts_email)s, arts = %(arts)s, arts_riziv_nummer = %(arts_riziv_nummer)s,
    assistent_interne_nummer = %(assistent_interne_nummer)s, assistent = %(assistent)s, ziekenhuis = %(ziekenhuis)s,
    campus_code = %(campus_code)s, campus_naam = %(campus_naam)s, date_procedure = %(date_procedure)s,
    ambulant_gehospitaliseerd = %(ambulant_gehospitaliseerd)s, cd_ltrlty = %(cd_ltrlty)s, lateraliteit = %(lateraliteit)s,
    opname_id = %(opname_id)s, domein = %(domein)s, procedure_key = %(procedure_key)s, user_retool = %(user_retool)s,
    comorbiditeiten = %(comorbiditeiten)s, tx_comorb_oth = %(tx_comorb_oth)s, cd_comorb = %(cd_comorb)s,
    patient_gegevens = %(patient_gegevens)s,
    revisie = %(revisie)s, infectie = %(infectie)s, infectie_informatie = %(infectie_informatie)s,
    infectie_extra_tekst = %(infectie_extra_tekst)s, amyloidose_biopsie = %(amyloidose_biopsie)s,
    markering = %(markering)s, markering_tekst = %(markering_tekst)s
WHERE ingreep_id = %(ingreep_id)s
RETURNING ingreep_id
"""
DELETE_PROCEDURES_SQL = "DELETE FROM procedures_production.procedures_ingrepen_autoid WHERE ingreep_id = %(ingreep_id)s"
DELETE_TARIEF_SQL = "DELETE FROM procedures_production.tarificaties_ingrepen_autoid WHERE ingreep_id = %(ingreep_id)s"
INSERT_PROCEDURE_SQL = """
INSERT INTO procedures_production.procedures_ingrepen_autoid
    (ingreep_id, procedure_key, procedure_name, nomenclatuur, stralen, n_waarde, lateraliteit, detailformulier, details, notitie)
VALUES (%(ingreep_id)s, %(procedure_key)s, %(procedure_name)s, %(nomenclatuur)s, %(stralen)s, %(n_waarde)s, %(lateraliteit)s,
        %(detailformulier)s, %(details)s, %(notitie)s)
"""
# Details en notitie van de bestaande rijen, om over te nemen als de client ze niet meestuurt (zie `procedure_details`).
BESTAANDE_DETAILS_SQL = """
SELECT procedure_key, lateraliteit, detailformulier, details, notitie
FROM procedures_production.procedures_ingrepen_autoid
WHERE ingreep_id = %(ingreep_id)s AND (details IS NOT NULL OR notitie IS NOT NULL)
ORDER BY procedure_id
"""
# De spiegel: het formulier van de hoofdprocedure blijft tot de go-live ook in `ingrepen` staan (Retool, brief, prefills, chat).
# Alleen als het formulier er een is dat v3 beheert: de details van een Retool-ingreep (`Algemeen`, formulieren die v3 niet kent) blijven altijd staan.
WIS_DETAILS_SQL = """
UPDATE procedures_production.ingrepen SET details = NULL, detailformulier = NULL
WHERE ingreep_id = %(ingreep_id)s AND detailformulier = ANY(%(beheerd)s)
"""
INSERT_TARIEF_SQL = """
INSERT INTO procedures_production.tarificaties_ingrepen_autoid
    (ingreep_id, nomenclatuur, n_waarde, lateraliteit, straal, ambulant_gehospitaliseerd, label_short_nl)
VALUES (%(ingreep_id)s, %(nomenclatuur)s, %(n_waarde)s, %(lateraliteit)s, %(straal)s, %(ambulant_gehospitaliseerd)s, %(label_short_nl)s)
"""
# Procedures, tarificatie en brieven hangen met ON DELETE CASCADE aan de ingreep en verdwijnen mee.
DELETE_INGREEP_SQL = """
DELETE FROM procedures_production.ingrepen WHERE ingreep_id = %(ingreep_id)s RETURNING ingreep_id
"""
UPDATE_DETAILS_SQL = """
UPDATE procedures_production.ingrepen SET details = %(details)s, detailformulier = %(formulier)s
WHERE ingreep_id = %(ingreep_id)s
RETURNING ingreep_id
"""


async def arts_van(ortho_group: str, email: str) -> dict | None:
    rijen = await tarificatie._alle(ARTS_SQL, {"ortho_group": ortho_group, "email": email.lower()})
    return rijen[0] if rijen else None


def _straal_tekst(straal: int | None) -> str | None:
    return f"straal{straal}" if straal else None


def _volgorde(selectie: tuple[str, int | None]) -> tuple[int, int]:
    return tarificatie_codes.ZIJDEN.index(selectie[0]), selectie[1] or 0


async def _hulp(ortho_group: str, v: dict, arts: dict) -> tuple[str | None, str | None]:
    """(interne nummer, naam) van de assistent of collega arts, of (None, None)."""
    if v["hulp"] == "geen":
        return None, None
    if not v["hulp_id"]:
        raise OpslagFout("Kies een assistent of collega arts.")
    if v["hulp"] == "assistent":
        assistent = next((a for a in await tarificatie.assistenten(ortho_group, v["datum"]) if a["internnummer"] == v["hulp_id"]), None)
        if not assistent:
            raise OpslagFout("Onbekende assistent.")
        return assistent["internnummer"], assistent["naam"]
    collega = await arts_van(ortho_group, v["hulp_id"])
    if not collega or collega["email"].lower() == arts["email"].lower():
        raise OpslagFout("Onbekende collega arts.")
    return collega["internnummer"], collega["naam"]


async def voorbereiden(ortho_group: str, v: dict, gebruiker_email: str, patient_id: str | None = None) -> dict:
    """Controleert de invoer en bouwt {ingreep, procedures, tarief}.

    v: datum (date), campus_code, opname_id, ambulant_gehospitaliseerd, arts_email, hulp, hulp_id, regio, lateraliteit (SNOMED),
    procedures [{procedure_key, selecties [(zijde, straal)]}], rijen [{code, zijde, straal}].
    patient_id: enkel bij een nieuwe ingreep (een bestaande behoudt haar patiënt).
    """
    arts = await arts_van(ortho_group, v["arts_email"])
    if not arts:
        raise OpslagFout("Onbekende arts.")
    campus = next((c for c in await tarificatie.campussen(ortho_group) if c["campus_code"] == v["campus_code"]), None)
    if not campus:
        raise OpslagFout("Onbekende campus.")
    if v["regio"] not in tarificatie.LICHAAMSREGIOS:
        raise OpslagFout("Onbekende lichaamsregio.")
    if v["lateraliteit"] not in tarificatie.LATERALITEIT:
        raise OpslagFout("Onbekende lateraliteit.")
    hulp_nummer, hulp_naam = await _hulp(ortho_group, v, arts)

    verblijf_tekst = v["ambulant_gehospitaliseerd"]
    verblijf = VERBLIJVEN[verblijf_tekst]
    keys = [p["procedure_key"] for p in v["procedures"]]
    if len(set(keys)) != len(keys):
        raise OpslagFout("Een procedure komt meer dan één keer voor.")
    try:
        gekozen, nomenclatuur = await tarificatie_codes.laad(keys)
        keuzes = tarificatie_codes.keuzes_van(gekozen, [p["selecties"] for p in v["procedures"]])
    except tarificatie_codes.OnbekendeProcedure:
        raise OpslagFout("Onbekende procedure.")
    except tarificatie_codes.OngeldigeKeuze:
        raise OpslagFout("Ongeldige straalkeuze voor een procedure.")
    if patient_id is not None:  # nieuwe ingreep: bij knipmesvinger en hamerteen/klauwteen moeten de stralen aangeduid zijn
        for p in gekozen:
            if p.get("straalkeuze") and any(straal is None for _, straal in keuzes[p["procedure_key"]]):
                raise OpslagFout(f"Duid de stralen aan van {p['procedure_name']}.")

    # Omschrijving en N-waarde komen uit de database. Een code die daar ontbreekt of bij het andere verblijf staat
    # (fouten in de catalogus) wordt toch bewaard: de arts heeft ze gekozen, de tarificatie mag niet vastlopen.
    info = {**nomenclatuur, **await tarificatie_codes.nomenclatuur_van([r["code"] for r in v["rijen"]])}
    gezien: set[tuple] = set()
    tarief = []
    for r in v["rijen"]:
        i = info.get(r["code"]) or {"n_waarde": None, "label": None}
        if r["code"] == tarificatie_codes.INFILTRATIE_CODE:  # ziekenhuisregel, geen RIZIV-nummer: vaste omschrijving, geen N-waarde
            i = {"n_waarde": None, "label": tarificatie_codes.INFILTRATIE_LABEL}
        sleutel = (r["code"], r["zijde"], r["straal"])
        if sleutel in gezien:
            continue
        gezien.add(sleutel)
        tarief.append({
            "nomenclatuur": r["code"], "n_waarde": i["n_waarde"], "lateraliteit": r["zijde"], "straal": _straal_tekst(r["straal"]),
            "ambulant_gehospitaliseerd": verblijf_tekst, "label_short_nl": i["label"],
        })

    procedure_rijen = []
    for p in gekozen:
        code = hoofdcode(p, verblijf)
        for zijde, straal in sorted(set(keuzes[p["procedure_key"]]), key=_volgorde):
            procedure_rijen.append({
                "procedure_key": p["procedure_key"], "procedure_name": p["procedure_name"], "nomenclatuur": code,
                "stralen": _straal_tekst(straal), "n_waarde": (nomenclatuur.get(code or "") or {}).get("n_waarde"),
                "lateraliteit": tarificatie.SNOMED_VAN_ZIJDE[zijde],
            })

    ingreep = {
        "arts_email": arts["email"].lower(), "arts": arts["naam"], "arts_riziv_nummer": arts["rizivnr"],
        "assistent_interne_nummer": hulp_nummer, "assistent": hulp_naam,
        "ziekenhuis": campus["ziekenhuis"],
        "campus_code": campus["campus_code"], "campus_naam": campus["campus_naam"], "date_procedure": v["datum"],
        "ambulant_gehospitaliseerd": verblijf_tekst, "cd_ltrlty": v["lateraliteit"],
        "lateraliteit": tarificatie.LATERALITEIT[v["lateraliteit"]], "opname_id": v["opname_id"], "domein": v["regio"],
        "procedure_key": tarificatie_codes.ingreep_procedure_key(gekozen, verblijf, nomenclatuur),
        "user_retool": gebruiker_email, "patient_id": patient_id,
    }
    sciensano = any(is_sciensano(formulier_voor(p["procedure_key"], p["detail_formulier"])) for p in gekozen)
    hoogste_n = max((tarificatie_codes.n_getal(r["n_waarde"]) for r in procedure_rijen), default=0)
    return {
        "ingreep": ingreep, "procedures": procedure_rijen, "tarief": tarief, "sciensano": sciensano, "hoogste_n": hoogste_n, "hulp": v["hulp"],
        "gekozen": gekozen,  # voor `procedure_details.valideer`
    }


def samenvoegen(bestaand: tuple, ingreep: dict) -> dict:
    """De comorbiditeit en momentopname voor een update: wat de patiënt/arts nu meegeeft, anders wat er al stond.

    `bestaand` = (cd_comorb, comorbiditeiten, tx_comorb_oth, patient_gegevens) uit BESTAAND_SQL. Zonder nieuwe comorbiditeit
    (`cd_comorb` leeg) blijven de drie comorbiditeitskolommen zoals ze waren; de momentopname blijft staan als er geen nieuwe is.
    """
    cd, labels, andere, gegevens = bestaand[:4]
    if ingreep.get("cd_comorb") is not None:
        cd, labels, andere = ingreep["cd_comorb"], ingreep.get("comorbiditeiten"), ingreep.get("tx_comorb_oth")
    momentopname = ingreep.get("patient_gegevens")
    if momentopname is None and gegevens is not None:
        momentopname = Jsonb(gegevens)
    return {"cd_comorb": cd, "comorbiditeiten": labels, "tx_comorb_oth": andere, "patient_gegevens": momentopname}


async def bewaar(ingreep_id: int | None, rijen: dict) -> int:
    """Schrijft ingreep, procedures en tarificatie in één transactie weg. ingreep_id None = nieuwe ingreep.

    Bij een bestaande ingreep worden de kindrijen eerst verwijderd en opnieuw aangemaakt.
    Raises IngreepOnbekend als die ingreep niet (meer) bestaat.
    """
    async with db.pool.connection(timeout=5) as conn:
        async with conn.transaction():
            cur = conn.cursor()
            if ingreep_id is None:
                await cur.execute(INSERT_INGREEP_SQL, {**markers_module.LEGE, **rijen["ingreep"]})
            else:
                await cur.execute(BESTAAND_SQL, {"ingreep_id": ingreep_id})
                bestaand = await cur.fetchone()
                if bestaand is None:
                    raise IngreepOnbekend
                # Markers: wat de arts meestuurde, anders wat er al stond (rijen["ingreep"] heeft ze dan niet).
                markers = dict(zip(markers_module.KOLOMMEN, bestaand[4:]))
                ingreep = {**markers, **rijen["ingreep"], **samenvoegen(bestaand, rijen["ingreep"]), "ingreep_id": ingreep_id}
                await cur.execute(UPDATE_INGREEP_SQL, ingreep)
            rij = await cur.fetchone()
            if rij is None:
                raise IngreepOnbekend
            nieuw_id = rij[0]
            procedures = rijen["procedures"]
            if ingreep_id is not None:
                if rijen.get("procedure_details") is None:  # de client stuurde geen details mee: wat er stond blijft staan
                    await cur.execute(BESTAANDE_DETAILS_SQL, {"ingreep_id": nieuw_id})
                    procedures = _bestaande_overnemen(procedures, await cur.fetchall())
                await cur.execute(DELETE_PROCEDURES_SQL, {"ingreep_id": nieuw_id})
                await cur.execute(DELETE_TARIEF_SQL, {"ingreep_id": nieuw_id})
            await cur.executemany(INSERT_PROCEDURE_SQL, [_procedurerij(r, nieuw_id) for r in procedures])
            await cur.executemany(INSERT_TARIEF_SQL, [{**r, "ingreep_id": nieuw_id} for r in rijen["tarief"]])
            spiegel = rijen.get("spiegel")
            if spiegel and spiegel.get("details"):
                await cur.execute(UPDATE_DETAILS_SQL, {"ingreep_id": nieuw_id, "formulier": spiegel["formulier"], "details": Jsonb(spiegel["details"])})
            elif spiegel and ingreep_id is not None:  # alle details zijn weggehaald: ook de kopie bij de ingreep
                await cur.execute(WIS_DETAILS_SQL, {"ingreep_id": nieuw_id, "beheerd": spiegel.get("beheerd", [])})
    return nieuw_id


def _procedurerij(r: dict, ingreep_id: int) -> dict:
    """De parameters van één procedurerij; de kolommen voor details en notitie zijn leeg als er niets is."""
    return {**r, "ingreep_id": ingreep_id, "detailformulier": r.get("detailformulier"), "notitie": r.get("notitie"),
            "details": Jsonb(r["details"]) if r.get("details") else None}


def _bestaande_overnemen(procedures: list[dict], bestaand: list[tuple]) -> list[dict]:
    """De nieuwe procedurerijen met de details en notitie die er per (procedure, lateraliteit) al stonden (de eerste rij met een waarde wint)."""
    per: dict[tuple, dict] = {}
    for key, lateraliteit, formulier, details, notitie in bestaand:
        e = per.setdefault((key, lateraliteit), {"detailformulier": None, "details": None, "notitie": None})
        if e["details"] is None and details:
            e["detailformulier"], e["details"] = formulier, details
        if e["notitie"] is None and notitie:
            e["notitie"] = notitie
    return [{**r, **per.get((r["procedure_key"], r.get("lateraliteit")), {})} for r in procedures]


_SLEUTEL = re.compile(r"^[A-Za-z0-9_]{1,120}$")


def valideer_details(formulier: detailformulier.Formulier, details: dict[str, Any]) -> dict[str, str | list[str]]:
    """Plat object `<voorvoegsel><naam>` -> tekst of lijst van teksten. Lege waarden vallen weg.

    Bewust enkel de vorm: welke velden verplicht of uitgeschakeld zijn, bewaakt de frontend.
    """
    if len(details) > 400:
        raise OpslagFout("Te veel velden.")
    schoon: dict[str, str | list[str]] = {}
    for sleutel, w in details.items():
        if not _SLEUTEL.match(sleutel) or not detailformulier.sleutel_toegelaten(formulier, sleutel):
            raise OpslagFout("Ongeldig veld in het detailformulier.")
        if isinstance(w, str) and len(w) <= 2000:
            if w.strip():
                schoon[sleutel] = w
        elif isinstance(w, list) and len(w) <= 100 and all(isinstance(x, str) and len(x) <= 200 for x in w):
            if w:
                schoon[sleutel] = w
        else:
            raise OpslagFout("Ongeldige waarde in het detailformulier.")
    return schoon


async def bewaar_details(ingreep_id: int, formulier: str, details: dict[str, Any]) -> None:
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor()
        await cur.execute(UPDATE_DETAILS_SQL, {"ingreep_id": ingreep_id, "formulier": formulier, "details": Jsonb(details)})
        if await cur.fetchone() is None:
            raise IngreepOnbekend


async def verwijder(ingreep_id: int) -> None:
    """Verwijdert de ingreep definitief (met alles wat eraan hangt). Raises IngreepOnbekend als ze niet bestaat."""
    async with db.pool.connection(timeout=5) as conn:
        cur = conn.cursor()
        await cur.execute(DELETE_INGREEP_SQL, {"ingreep_id": ingreep_id})
        if await cur.fetchone() is None:
            raise IngreepOnbekend
