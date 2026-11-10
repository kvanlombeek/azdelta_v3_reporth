import { useEffect, useState } from "react";
import { ApiFout, haalDemoPatienten, startDemoPatient } from "./api";
import { Kader } from "./Kader";
import type { DemoPatient } from "./types";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";

// Grijs-wit silhouet: geslacht en leeftijd zijn zacht af te lezen (haar, haarkleur), meer niet.
function Silhouet({ geslacht, leeftijd }: { geslacht: string; leeftijd: number }) {
  const vrouw = geslacht === "Vrouw";
  const haar = leeftijd >= 70 ? "#f1f1f1" : leeftijd >= 55 ? "#c9c9c9" : leeftijd >= 40 ? "#a6a6a6" : "#8a8a8a";
  return (
    <svg viewBox="0 0 96 96" className="h-12 w-12 shrink-0 rounded-full" role="img" aria-label={`${geslacht}, ${leeftijd} jaar`}>
      <rect width="96" height="96" fill="#ececec" />
      {vrouw && <path d="M26 56c-6-30 6-42 22-42s28 12 22 42c-2 8-6 10-6 10H32s-4-2-6-10z" fill={haar} />}
      <path d="M12 96c2-20 16-30 36-30s34 10 36 30z" fill="#bdbdbd" />
      <rect x="42" y="54" width="12" height="14" fill="#d2d2d2" />
      <ellipse cx="48" cy="40" rx="15" ry="18" fill="#dcdcdc" />
      {!vrouw && <path d="M33 38c0-14 6-20 15-20s15 6 15 20c-4-8-9-11-15-11s-11 3-15 11z" fill={haar} />}
      {vrouw && <path d="M33 40c0-12 5-20 15-20s15 8 15 20c-4-6-10-9-15-9s-11 3-15 9z" fill={haar} />}
    </svg>
  );
}

export function DemoStart() {
  const [patienten, setPatienten] = useState<DemoPatient[] | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [bezig, setBezig] = useState<number | null>(null);

  useEffect(() => {
    haalDemoPatienten().then((d) => setPatienten(d.patienten)).catch((e: unknown) => setFout(e instanceof ApiFout ? e.message : "Er ging iets mis."));
  }, []);

  const kies = (nr: number) => {
    setBezig(nr);
    setFout(null);
    startDemoPatient(nr)
      .then((r) => window.location.assign(`/tarificatie/nieuw/${encodeURIComponent(r.patient_id)}/${r.planning_hash}`))
      .catch((e: unknown) => {
        setBezig(null);
        setFout(e instanceof ApiFout ? e.message : "Er ging iets mis.");
      });
  };

  return (
    <Kader breed>
      <h1 className="text-2xl font-semibold tracking-tight text-primary">Kies een patiënt</h1>
      <p className="mt-2 max-w-2xl text-sm text-muted">
        Dit is een demo met fictieve patiënten. Kies er één en registreer de ingreep zoals een arts dat doet: tarificatie, detailformulier en brief.
        Wat je bewaart is enkel voor jou zichtbaar en wordt na een dag gewist.
      </p>
      {fout && <p role="alert" className="mt-4 rounded-lg bg-white p-4 text-sm text-primary ring-1 ring-line">{fout}</p>}
      {!patienten && !fout && <p className="py-20 text-center text-sm text-muted">Patiënten laden…</p>}
      <ul className="mt-6 divide-y divide-line overflow-hidden rounded-xl bg-white shadow-sm ring-1 ring-line">
        {patienten?.map((p) => (
          <li key={p.nr}>
            <button type="button" disabled={bezig !== null} onClick={() => kies(p.nr)}
              className={`flex w-full items-center gap-4 px-4 py-3 text-left hover:bg-surface disabled:opacity-60 ${FOCUS}`}>
              <Silhouet geslacht={p.geslacht} leeftijd={p.leeftijd} />
              <span className="flex w-16 shrink-0 flex-col text-sm leading-tight text-muted">
                <span>{p.geslacht}</span>
                <span>{p.leeftijd} jaar</span>
              </span>
              <span className="min-w-0 flex-1 text-base font-semibold text-primary">
                {bezig === p.nr ? "Openen…" : p.planning}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </Kader>
  );
}
