"""Voorstellen voor procedures bij een geplande ingreep, berekend uit het verleden.

Het script `scripts/bereken_planning_voorstellen.py` leert uit eerdere planningen: welke procedures koos de arts bij welke
planningsbeschrijving? Het resultaat staat in `curated_form_fields.planning_voorstellen` (een lookup). De app rekent
niets uit: `voorstellen()` doet één query op (groep, genormaliseerde beschrijving). Domein en lateraliteit zijn geen filter:
het domein geeft hoogstens een lichte voorkeur.

Zuivere functies (normaliseer, bouw_rijen, kies) zijn los van de database en getest.
"""

import re
import unicodedata
from collections import Counter, defaultdict

from psycopg.rows import dict_row

from app import db

TABEL = "curated_form_fields.planning_voorstellen"

# Zijde en andere woorden die niets zeggen over de procedure zelf.
RUIS = {"links", "rechts", "li", "re", "l", "r", "bilateraal", "bilat", "dubbel", "beide", "lnks", "rchts"}
# Hoe vaak een verband minstens moet voorkomen om als voorstel te tellen, en hoe sterk het minstens moet zijn.
MIN_AANTAL = 2
MIN_SCORE = 0.03
MAX_VOORSTELLEN = 10
# Wat de eigen keuzes van de arts tellen t.o.v. die van de hele groep, en de lichte voorkeur voor het domein van de planning.
ARTS_GEWICHT = 0.4
DOMEIN_BONUS = 1.25
# Voor een nooit eerder gezien beschrijving: de overeenkomst (Jaccard op trigrammen) met een bekende beschrijving moet minstens zo hoog zijn.
MIN_OVEREENKOMST = 0.55
# Een voorstel via een gelijkende beschrijving telt minder dan een exacte treffer.
GELIJKEND_DEMPING = 0.8


def normaliseer(tekst: str | None) -> str:
    """Kleine letters, zonder accenten, leestekens en zijde-woorden; één spatie ertussen."""
    if not tekst:
        return ""
    tekst = unicodedata.normalize("NFKD", tekst.lower())
    tekst = "".join(c for c in tekst if not unicodedata.combining(c))
    woorden = re.sub(r"[^a-z0-9]+", " ", tekst).split()
    return " ".join(w for w in woorden if w not in RUIS)


def trigrammen(tekst: str) -> set[str]:
    t = f"  {tekst} "
    return {t[i : i + 3] for i in range(len(t) - 2)}


def overeenkomst(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def bouw_rijen(voorbeelden: list[tuple[str, str, str, list[str]]]) -> list[dict]:
    """voorbeelden: (groep, genormaliseerde beschrijving, arts_email, gekozen procedure_keys) per ingreep.

    Geeft de lookuprijen: per (groep, beschrijving, arts) en per (groep, beschrijving, arts = '') het aantal en de score
    (aandeel van de ingrepen met die beschrijving waarin de procedure gekozen werd)."""
    totaal: Counter = Counter()
    aantal: Counter = Counter()
    for groep, besch, arts, keys in voorbeelden:
        if not besch or not keys:
            continue
        for a in {"", (arts or "").lower()}:
            totaal[(groep, besch, a)] += 1
            for k in set(keys):
                aantal[(groep, besch, a, k)] += 1
    rijen = []
    for (groep, besch, a, k), n in aantal.items():
        t = totaal[(groep, besch, a)]
        if n >= MIN_AANTAL:  # ook voor een arts: een eenmalige uitzondering wordt geen voorstel
            rijen.append({"ortho_group": groep, "beschrijving_norm": besch, "arts_email": a, "procedure_key": k, "aantal": n, "totaal": t, "score": n / t})
    return rijen


def kies(
    rijen: list[dict], arts_email: str, domein: str | None, domein_van: dict[str, str | None], k: int = MAX_VOORSTELLEN, demping: float = 1.0
) -> list[tuple[str, float]]:
    """De beste procedures (key, score) uit de lookuprijen van één beschrijving.

    Score = (1 - w) · groepsscore + w · artsscore (w = ARTS_GEWICHT als de arts rijen heeft), lichte bonus voor het domein van de planning.
    Onder MIN_SCORE valt een voorstel weg. Geen harde filter op domein."""
    groep: dict[str, float] = {}
    eigen: dict[str, float] = {}
    for r in rijen:
        if r["arts_email"] == "":
            groep[r["procedure_key"]] = r["score"]
        elif r["arts_email"] == (arts_email or "").lower():
            eigen[r["procedure_key"]] = r["score"]
    scores: dict[str, float] = {}
    for key in set(groep) | set(eigen):
        s = (1 - ARTS_GEWICHT) * groep.get(key, 0.0) + ARTS_GEWICHT * eigen.get(key, 0.0) if eigen else groep.get(key, 0.0)
        if domein and domein_van.get(key) == domein:
            s *= DOMEIN_BONUS
        scores[key] = min(1.0, s) * demping
    best = sorted(((s, key) for key, s in scores.items() if s >= MIN_SCORE), key=lambda x: (-x[0], x[1]))
    return [(key, s) for s, key in best[:k]]


def met_domeinvoorkeur(scores: list[tuple[str, float]], domein: str | None, domein_van: dict[str, str | None]) -> list[tuple[str, float]]:
    """Herordent (key, score) met een lichte bonus voor procedures van het domein van de planning (geen filter)."""
    def gewicht(item):
        key, s = item
        return s * (DOMEIN_BONUS if domein and domein_van.get(key) == domein else 1.0)
    return sorted(scores, key=lambda x: (-gewicht(x), x[0]))


def lookup_per_beschrijving(rijen: list[dict]) -> dict[tuple[str, str], list[dict]]:
    d: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rijen:
        d[(r["ortho_group"], r["beschrijving_norm"])].append(r)
    return d


def gelijkende(besch: str, bekend: list[str]) -> str | None:
    """De bekende beschrijving die het meest op `besch` lijkt (≥ MIN_OVEREENKOMST), anders None."""
    t = trigrammen(besch)
    beste, score = None, 0.0
    for b in bekend:
        o = overeenkomst(t, trigrammen(b))
        if o > score:
            beste, score = b, o
    return beste if score >= MIN_OVEREENKOMST else None


def voorspel(
    lookup: dict[tuple[str, str], list[dict]], bekend: dict[str, list[str]], groep: str, besch: str, arts_email: str, domein: str | None,
    domein_van: dict[str, str | None],
) -> list[tuple[str, float]]:
    """Voorstel voor één beschrijving: exact, anders via de meest gelijkende bekende beschrijving van de groep (gedempt)."""
    if (groep, besch) in lookup:
        return kies(lookup[(groep, besch)], arts_email, domein, domein_van)
    naaste = gelijkende(besch, bekend.get(groep, []))
    if naaste:
        return kies(lookup[(groep, naaste)], arts_email, domein, domein_van, demping=GELIJKEND_DEMPING)
    return []


SQL_LOOKUP = f"""
    SELECT procedure_key, arts_email, score FROM {TABEL}
    WHERE ortho_group = %(groep)s AND beschrijving_norm = %(besch)s AND arts_email IN ('', %(arts)s)
"""


async def voorstellen(groep: str, beschrijving: str | None, arts_email: str | None) -> list[tuple[str, float]]:
    """De opgeslagen voorstellen voor een planning: [(procedure_key, score)], de beste eerst. Eén query op de lookup.
    Leeg bij geen match of als de lookup niet bereikbaar is (de tarificatie werkt dan gewoon zonder voorstellen)."""
    besch = normaliseer(beschrijving)
    if not besch:
        return []
    try:
        async with db.pool.connection(timeout=5) as conn:
            cur = conn.cursor(row_factory=dict_row)
            await cur.execute(SQL_LOOKUP, {"groep": groep, "besch": besch, "arts": (arts_email or "").lower()})
            rijen = await cur.fetchall()
    except Exception as exc:
        from app.auth import log

        log.warning("planningsvoorstellen niet geladen fout=%s", db.fout_tekst(exc))
        return []
    return kies(rijen, arts_email or "", None, {})
