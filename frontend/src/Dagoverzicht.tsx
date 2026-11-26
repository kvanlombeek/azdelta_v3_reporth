import { useEffect, useState } from "react";
import { ApiFout, haalDagoverzicht } from "./api";
import { Kader } from "./Kader";
import { DATUM_INPUT } from "./velden";
import type { DagIngreep, DagOverzicht } from "./types";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";
const KNOP = `rounded-lg px-3 py-2 text-sm font-medium text-primary ring-1 ring-line hover:bg-surface ${FOCUS}`;
const DAGEN = ["zondag", "maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag"];

const verschuif = (iso: string, dagen: number) => {
  const d = new Date(`${iso}T12:00:00`);
  d.setDate(d.getDate() + dagen);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
const lang = (iso: string) => `${DAGEN[new Date(`${iso}T12:00:00`).getDay()]} ${iso.split("-").reverse().join("/")}`;

function Vink({ aan, label, titel }: { aan: boolean; label: string; titel: string }) {
  return (
    <span title={`${titel}: ${aan ? "ja" : "nee"}`} className={`rounded-full px-2 py-0.5 text-xs ${aan ? "bg-accent text-accent-ink" : "bg-surface text-muted line-through"}`}>
      <span aria-hidden="true">{aan ? "✓ " : ""}</span>{label}<span className="sr-only">: {aan ? "ja" : "nee"}</span>
    </span>
  );
}

function Ingreep({ i }: { i: DagIngreep }) {
  return (
    <li className={`relative grid grid-cols-[3rem_1fr] gap-x-3 gap-y-0.5 px-4 py-2 text-sm sm:grid-cols-[3rem_4rem_7rem_9rem_1fr_1.5rem_3.5rem_5rem_4rem_12rem] sm:items-baseline ${i.ingreep_id ? "hover:bg-surface" : ""}`}>
      <span className="tabular-nums text-muted">{i.tijd}</span>
      <span className="col-span-2 tabular-nums sm:col-span-1">
        {i.ingreep_id ? (
          // De hele rij is klikbaar (::after over de rij); de link zelf toont het ingreepnummer.
          <a href={`/tarificatie/ingreep/${i.ingreep_id}`} title="Open de tarificatie van deze ingreep" className={`font-medium text-primary underline underline-offset-2 after:absolute after:inset-0 ${FOCUS}`}>#{i.ingreep_id}</a>
        ) : <span className="text-muted" title="Nog geen ingreep">–</span>}
      </span>
      <span className="font-medium text-primary">{i.domein ?? "–"}</span>
      <span className="text-muted">{i.lateraliteit ?? "–"}</span>
      <span className="col-span-2 min-w-0 text-primary sm:col-span-1">{i.beschrijving || "Geen omschrijving"}</span>
      <span className={`col-span-2 text-base font-bold sm:col-span-1 ${i.gerapporteerd ? "text-green-700" : "text-red-600"}`} title={i.gerapporteerd ? "Getarificeerd" : "Nog niet getarificeerd"}>
        <span aria-hidden="true">{i.gerapporteerd ? "✓" : "✗"}</span>
        <span className="sr-only">{i.gerapporteerd ? "Getarificeerd" : "Nog niet getarificeerd"}</span>
      </span>
      <span className="col-span-2 text-muted sm:col-span-1" title="Geregistreerd met de nieuwe versie (v3) of met Retool">
        {i.gerapporteerd ? (i.in_v3 ? "v3" : "Retool") : ""}
      </span>
      <span className="col-span-2 sm:col-span-1">{i.gerapporteerd && <Vink aan={i.heeft_details} label="Details" titel="Detailformulier ingevuld" />}</span>
      <span className="col-span-2 sm:col-span-1">{i.gerapporteerd && <Vink aan={i.heeft_brief} label="Brief" titel="Brief bewaard" />}</span>
      <span className="col-span-2 truncate text-xs text-muted sm:col-span-1" title="Opgeslagen door (user_retool)">{i.getarificeerd_door ?? ""}</span>
    </li>
  );
}

export function Dagoverzicht() {
  const [datum, setDatum] = useState(() => new URLSearchParams(window.location.search).get("datum") ?? "");
  const [data, setData] = useState<DagOverzicht | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [poging, setPoging] = useState(0);

  useEffect(() => {
    setFout(null);
    haalDagoverzicht(datum)
      .then((d) => { setData(d); if (!datum) setDatum(d.datum); })
      .catch((e) => setFout(e instanceof ApiFout ? e.message : "Er ging iets mis. Probeer het opnieuw."));
  }, [datum, poging]);

  const ga = (nieuw: string) => { setData(null); setDatum(nieuw); history.replaceState(null, "", `?datum=${nieuw}`); };

  return (
    <Kader breed>
      <h1 className="text-2xl font-semibold tracking-tight text-primary">Dagoverzicht</h1>
      <p className="mt-2 text-sm text-muted">Alle geplande ingrepen van de dag, per campus, operatiezaal en arts.</p>

      <div className="mt-6 flex flex-wrap items-center gap-2">
        <button type="button" className={KNOP} disabled={!datum} onClick={() => ga(verschuif(datum, -1))} aria-label="Vorige dag">←</button>
        <input type="date" aria-label="Datum" className={`${DATUM_INPUT} w-auto`} value={datum} onChange={(e) => e.target.value && ga(e.target.value)} />
        <button type="button" className={KNOP} disabled={!datum} onClick={() => ga(verschuif(datum, 1))} aria-label="Volgende dag">→</button>
        {data && data.datum !== data.vandaag && <button type="button" className={KNOP} onClick={() => ga(data.vandaag)}>Vandaag</button>}
        {data && <span className="ml-2 text-sm text-muted">{lang(data.datum)} · {data.totaal} {data.totaal === 1 ? "ingreep" : "ingrepen"}</span>}
      </div>

      <div className="mt-6 space-y-8" aria-live="polite">
        {fout ? (
          <p role="alert" className="text-sm text-red-700">{fout}{" "}
            <button type="button" onClick={() => setPoging((p) => p + 1)} className={`underline ${FOCUS}`}>Opnieuw proberen</button>
          </p>
        ) : !data ? (
          <p className="text-sm text-muted">Laden…</p>
        ) : data.totaal === 0 ? (
          <p className="text-sm text-muted">Geen geplande ingrepen op deze dag.</p>
        ) : (
          data.campussen.map((c) => (
            <section key={c.campus} aria-label={c.campus}>
              <h2 className="text-lg font-semibold text-primary">{c.campus} <span className="text-sm font-normal text-muted">· {c.aantal}</span></h2>
              <div className="mt-3 space-y-4">
                {c.zalen.map((z) => (
                  <div key={z.zaal} className="rounded-xl border border-line bg-white">
                    <h3 className="rounded-t-xl bg-surface px-4 py-2 text-sm font-semibold text-primary">{z.zaal} <span className="font-normal text-muted">· {z.aantal}</span></h3>
                    {z.artsen.map((a) => (
                      <div key={a.arts} className="border-t border-line first:border-t-0">
                        <h4 className="px-4 pt-3 text-sm font-medium text-primary">{a.arts}</h4>
                        <ul className="divide-y divide-line pb-1">{a.ingrepen.map((i, n) => <Ingreep key={n} i={i} />)}</ul>
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            </section>
          ))
        )}
      </div>
    </Kader>
  );
}
