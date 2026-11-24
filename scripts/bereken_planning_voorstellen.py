"""Berekent de voorstellen voor procedures bij een geplande ingreep uit het verleden en schrijft ze naar
`curated_form_fields.planning_voorstellen` (de lookup die de tarificatie gebruikt; zie `app/planning_voorstellen.py`).

    python scripts/bereken_planning_voorstellen.py            # droog: toont enkel wat er zou gebeuren
    python scripts/bereken_planning_voorstellen.py --schrijf  # maakt de tabel aan (indien nodig) en ververst ze
    python scripts/bereken_planning_voorstellen.py --backtest # test op de laatste 90 dagen, schrijft niets

Het ververst de hele tabel in één transactie (DELETE + INSERT), dus veilig om vaak te herhalen (bv. 's nachts).
Leert van planningen sinds MIN_DATUM met een ingreep (zelfde "gerapporteerd"-regel: tot 1 dag verschil); voor beschrijvingen
van planningen sinds 1 jan 2026 die nog nooit voorkwamen, wordt de meest gelijkende bekende beschrijving gebruikt.
"""

import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import planning_voorstellen as pv  # noqa: E402
from app.config import settings  # noqa: E402

MIN_DATUM = "2024-06-01"
MIN_RIJEN = 500  # veiligheid: een (bijna) lege berekening vervangt nooit de bestaande tabel
DDL = f"""
CREATE TABLE IF NOT EXISTS {pv.TABEL} (
    ortho_group text NOT NULL,
    beschrijving_norm text NOT NULL,
    arts_email text NOT NULL DEFAULT '',
    procedure_key text NOT NULL,
    score real NOT NULL,
    aantal integer NOT NULL,
    totaal integer NOT NULL,
    bijgewerkt timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (ortho_group, beschrijving_norm, arts_email, procedure_key)
)
"""
SQL_PLANNING = """
    SELECT patient_id, ortho_group, geplande_procedure->>'date_procedure', lower(geplande_procedure->>'arts_email'),
           geplande_procedure->>'beschrijving'
    FROM procedures_production.patient
    WHERE geplande_procedure->>'date_procedure' >= %s AND ortho_group IS NOT NULL
"""


def laad(c: psycopg.Connection):
    """(voorbeelden, alle beschrijvingen van planningen sinds 1 jan 2026) uit de database (enkel lezen)."""
    q = lambda s, p=None: c.execute(s, p).fetchall()  # noqa: E731
    ing = defaultdict(list)
    for iid, pid, d in q("SELECT ingreep_id, patient_id, date_procedure FROM procedures_production.ingrepen WHERE date_procedure >= %s", (MIN_DATUM,)):
        ing[pid].append((iid, d if isinstance(d, date) else date.fromisoformat(str(d)[:10])))
    gekozen = defaultdict(set)
    for iid, k in q("SELECT ingreep_id, procedure_key FROM procedures_production.procedures_ingrepen_autoid"):
        if k:
            gekozen[iid].add(k)
    voorbeelden, recent = [], set()
    for pid, groep, d, arts, besch in q(SQL_PLANNING, (MIN_DATUM,)):
        dag = date.fromisoformat(d[:10])
        norm = pv.normaliseer(besch)
        if norm and d >= "2026-01-01":
            recent.add((groep, norm))
        for iid, idag in ing.get(pid, []):
            if abs((idag - dag).days) <= 1 and gekozen.get(iid):
                voorbeelden.append((dag, groep, norm, arts or "", sorted(gekozen[iid])))
                break
    voorbeelden.sort(key=lambda v: v[0])
    return voorbeelden, recent


def rijen_voor(voorbeelden, recent) -> list[dict]:
    rijen = pv.bouw_rijen([(g, b, a, k) for _, g, b, a, k in voorbeelden])
    lookup = pv.lookup_per_beschrijving(rijen)
    bekend = defaultdict(list)
    for groep, besch in lookup:
        bekend[groep].append(besch)
    # Nieuwe beschrijvingen: eenmalig via de meest gelijkende bekende, enkel op groepsniveau.
    for groep, besch in sorted(recent - set(lookup)):
        for key, score in pv.voorspel(lookup, bekend, groep, besch, "", None, {}):
            rijen.append({"ortho_group": groep, "beschrijving_norm": besch, "arts_email": "", "procedure_key": key, "aantal": 0, "totaal": 0, "score": score})
    return rijen


def backtest(voorbeelden) -> None:
    grens = date.today() - timedelta(days=90)
    train = [v for v in voorbeelden if v[0] < grens]
    test = [v for v in voorbeelden if v[0] >= grens]
    lookup = pv.lookup_per_beschrijving(pv.bouw_rijen([(g, b, a, k) for _, g, b, a, k in train]))
    bekend = defaultdict(list)
    for groep, besch in lookup:
        bekend[groep].append(besch)
    n = t1 = t3 = elk = 0
    for _, g, b, a, k in test:
        p = [key for key, _ in pv.voorspel(lookup, bekend, g, b, a, None, {})]
        n += 1
        t1 += bool(p) and p[0] in k
        t3 += bool(set(p[:3]) & set(k))
        elk += bool(set(p) & set(k))
    print(f"train {len(train)}, test {n}: top1 {100*t1/n:.1f}%  top3 {100*t3/n:.1f}%  minstens één {100*elk/n:.1f}%")


def schrijf(c: psycopg.Connection, rijen: list[dict]) -> None:
    with c.transaction():
        c.execute(DDL)
        c.execute(f"DELETE FROM {pv.TABEL}")
        with c.cursor() as cur:
            cur.executemany(
                f"INSERT INTO {pv.TABEL} (ortho_group, beschrijving_norm, arts_email, procedure_key, score, aantal, totaal) "
                "VALUES (%(ortho_group)s, %(beschrijving_norm)s, %(arts_email)s, %(procedure_key)s, %(score)s, %(aantal)s, %(totaal)s)",
                rijen,
            )


def main() -> None:
    schrijven = "--schrijf" in sys.argv
    with psycopg.connect(settings.database_url, options="" if schrijven else "-c default_transaction_read_only=on") as c:
        voorbeelden, recent = laad(c)
        print(f"{len(voorbeelden)} planningen met ingreep, {len(recent)} beschrijvingen sinds 2026")
        if "--backtest" in sys.argv:
            backtest(voorbeelden)
            return
        rijen = rijen_voor(voorbeelden, recent)
        beschr = {(r["ortho_group"], r["beschrijving_norm"]) for r in rijen}
        print(f"{len(rijen)} rijen voor {len(beschr)} beschrijvingen")
        if schrijven:
            if len(rijen) < MIN_RIJEN:
                sys.exit(f"Afgebroken: slechts {len(rijen)} rijen (minimum {MIN_RIJEN}); de bestaande tabel blijft staan.")
            schrijf(c, rijen)
            print(f"weggeschreven naar {pv.TABEL}")
        else:
            print("droog: niets weggeschreven (gebruik --schrijf)")


if __name__ == "__main__":
    main()
