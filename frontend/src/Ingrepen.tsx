import { useEffect, useState } from "react";
import { ApiFout, haalIngrepen, verwijderIngreep } from "./api";
import { IcoonExtern } from "./Icoon";
import { Laden } from "./Spinner";
import { Kader } from "./Kader";
import { DATUM_INPUT, INPUT, SELECT } from "./velden";
import { formulierPad, heeftFormulier } from "./formulieren";
import type { HistorischeIngreep, IngrepenAntwoord, IngreepProcedure } from "./types";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";
const FILTERS = ["arts", "regio", "q", "van", "tot"] as const;

export const datum = (iso: string | null) => (iso ? iso.split("-").reverse().join("/") : "–");

export function procedureDetail(p: IngreepProcedure): string {
  const zijden = p.zijden.join(" + ");
  const stralen = p.stralen.length ? `straal ${p.stralen.join(", ")}` : "";
  return [zijden, stralen].filter(Boolean).join(" · ");
}

// Vervolgstappen van een ingreep: bewaarde onderdelen aanpassen; zonder bewaarde brief staat er "Brief maken". Voor een formulier dat v3 nog niet heeft, is de knop uitgeschakeld.
const KNOP = "rounded-md px-2 py-1 text-xs font-medium text-primary ring-1 ring-line";

// Alle knoppen onder elkaar, even breed, met een externe-link-icoon rechts.
export function Stappen({ ingreep }: { ingreep: HistorischeIngreep }) {
  const knop = `${KNOP} flex items-center justify-between gap-2`;
  const icoon = <IcoonExtern />;
  return (
    <div className="flex w-fit flex-col gap-1.5">
      <a href={`/tarificatie/ingreep/${ingreep.ingreep_id}`} className={`${knop} hover:bg-surface ${FOCUS}`}>Tarificatie{icoon}</a>
      {heeftFormulier(ingreep.detailformulier) ? (
        <a href={formulierPad(ingreep.detailformulier, ingreep.ingreep_id)} className={`${knop} hover:bg-surface ${FOCUS}`}>Detailformulier{icoon}</a>
      ) : (
        <button type="button" disabled title="Nog niet beschikbaar" aria-label={`Detailformulier van ingreep ${ingreep.ingreep_id}`}
          className={`${knop} disabled:cursor-not-allowed disabled:opacity-40`}>
          Detailformulier{icoon}
        </button>
      )}
      <a href={`/brief/${ingreep.ingreep_id}`} className={`${knop} hover:bg-surface ${FOCUS}`}>{ingreep.heeft_brief ? "Brief" : "Brief maken"}{icoon}</a>
    </div>
  );
}

// Bevestiging in de pagina zelf; de ingreep verdwijnt definitief, met procedures, tarificatie en brieven.
function Verwijderen({ ingreep, onKlaar, onAnnuleer }: { ingreep: HistorischeIngreep; onKlaar: () => void; onAnnuleer: () => void }) {
  const [bezig, setBezig] = useState(false);
  const [fout, setFout] = useState<string | null>(null);
  const bevestig = () => {
    setBezig(true);
    setFout(null);
    verwijderIngreep(ingreep.ingreep_id)
      .then(onKlaar)
      .catch((e: unknown) => {
        setFout(e instanceof Error ? e.message : "Verwijderen is mislukt.");
        setBezig(false);
      });
  };
  return (
    <div className="fixed inset-0 z-20 flex items-center justify-center bg-black/40 p-4">
      <div role="alertdialog" aria-modal="true" aria-labelledby="verwijder-titel" className="w-full max-w-md rounded-xl bg-white p-6 shadow-lg">
        <h2 id="verwijder-titel" className="text-lg font-semibold text-primary">Ingreep verwijderen?</h2>
        <p className="mt-2 text-sm">
          Ingreep {ingreep.ingreep_id} · {datum(ingreep.datum)} · patiënt {ingreep.patient_id}
          {ingreep.procedures.length > 0 && <span className="block text-muted">{ingreep.procedures.map((p) => p.naam ?? p.procedure_key).join(", ")}</span>}
        </p>
        <p className="mt-2 text-sm text-muted">Dit kan niet ongedaan gemaakt worden. Ook de tarificatie, het detailformulier en de brieven van deze ingreep verdwijnen.</p>
        {fout && <p role="alert" className="mt-3 text-sm text-red-700">{fout}</p>}
        <div className="mt-6 flex justify-end gap-3">
          <button type="button" onClick={onAnnuleer} disabled={bezig} className={`rounded-lg px-4 py-2 text-sm font-medium text-primary ring-1 ring-line hover:bg-surface disabled:opacity-40 ${FOCUS}`}>
            Annuleren
          </button>
          <button type="button" onClick={bevestig} disabled={bezig} className={`rounded-lg bg-red-700 px-4 py-2 text-sm font-medium text-white hover:opacity-90 disabled:opacity-40 ${FOCUS}`}>
            {bezig ? "Verwijderen…" : "Definitief verwijderen"}
          </button>
        </div>
      </div>
    </div>
  );
}

// De laatst gekozen arts blijft in deze browsersessie bewaard (tab): terugkeren naar Ingrepen toont dezelfde arts.
// Bij het inloggen is er niets bewaard, dus geldt de standaard (eigen ingrepen voor een arts, alle artsen voor de rest).
const ARTS_SLEUTEL = "ingrepen_arts";
const leesArts = () => { try { return sessionStorage.getItem(ARTS_SLEUTEL) ?? ""; } catch { return ""; } };
const bewaarArts = (arts: string) => { try { if (arts) sessionStorage.setItem(ARTS_SLEUTEL, arts); else sessionStorage.removeItem(ARTS_SLEUTEL); } catch { /* geen opslag: dan blijft het bij de standaard */ } };

export function Ingrepen() {
  const url = new URLSearchParams(window.location.search);
  const [filters, setFilters] = useState<Record<(typeof FILTERS)[number], string>>(
    Object.fromEntries(FILTERS.map((f) => [f, url.get(f) ?? (f === "arts" ? leesArts() : "")])) as Record<(typeof FILTERS)[number], string>,
  );
  useEffect(() => bewaarArts(filters.arts), [filters.arts]);
  const [zoek, setZoek] = useState(filters.q); // wat getypt wordt; pas na even wachten een filter
  const [pagina, setPagina] = useState(Number(url.get("pagina")) || 1);
  const [data, setData] = useState<IngrepenAntwoord | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [poging, setPoging] = useState(0);
  const [bezig, setBezig] = useState(true); // een aanvraag loopt
  const [teVerwijderen, setTeVerwijderen] = useState<HistorischeIngreep | null>(null);

  useEffect(() => {
    const t = setTimeout(() => {
      if (zoek.trim() === filters.q) return; // niets gewijzigd (ook bij het openen): pagina en filters blijven
      setFilters((f) => ({ ...f, q: zoek.trim() }));
      setPagina(1);
    }, 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [zoek]);

  useEffect(() => {
    const stop = new AbortController();
    setFout(null);
    setBezig(true);
    haalIngrepen({ ...filters, pagina: pagina > 1 ? String(pagina) : "" }, stop.signal)
      .then((d) => { setData(d); setBezig(false); })
      .catch((e: unknown) => {
        if (stop.signal.aborted) return;
        setFout(e instanceof ApiFout ? e.message : "Er ging iets mis.");
        setBezig(false);
      });
    // Filters en pagina blijven in de URL: herlaadbaar en deelbaar.
    const q = new URLSearchParams(Object.entries({ ...filters, pagina: pagina > 1 ? String(pagina) : "" }).filter(([, w]) => w)).toString();
    window.history.replaceState(null, "", q ? `/ingrepen?${q}` : "/ingrepen");
    return () => stop.abort();
  }, [filters, pagina, poging]);

  const zet = (k: (typeof FILTERS)[number], w: string) => { setFilters((f) => ({ ...f, [k]: w })); setPagina(1); };
  const filtersActief = FILTERS.some((f) => filters[f]); // arts: leeg = de standaard (de ingelogde arts)
  const wis = () => { setZoek(""); setFilters({ arts: "", regio: "", q: "", van: "", tot: "" }); setPagina(1); };

  if (fout) {
    return (
      <Kader breed>
        <div className="mx-auto max-w-md rounded-xl bg-white p-8 shadow-sm ring-1 ring-line">
          <h1 className="text-lg font-semibold text-primary">Ingrepen niet beschikbaar</h1>
          <p className="mt-2 text-sm text-muted">{fout}</p>
          <button onClick={() => setPoging((p) => p + 1)} className={`mt-6 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white hover:opacity-90 ${FOCUS}`}>
            Opnieuw proberen
          </button>
        </div>
      </Kader>
    );
  }

  const eerste = data ? (data.pagina - 1) * data.per_pagina + 1 : 0;
  const laatste = data ? eerste + data.ingrepen.length - 1 : 0;
  const veld = "block text-xs font-medium text-muted";

  return (
    <Kader breed>
      <h1 className="text-2xl font-semibold tracking-tight text-primary">Ingrepen</h1>
      <p className="mt-1 text-sm text-muted">Je chirurgisch logboek: alle geregistreerde ingrepen, nieuwste eerst.</p>

      <form onSubmit={(e) => e.preventDefault()} className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-5" role="search">
        <div className="sm:col-span-2 lg:col-span-5">
          <label htmlFor="f-q" className={veld}>Zoeken</label>
          <input id="f-q" type="search" autoComplete="off" value={zoek} onChange={(e) => setZoek(e.target.value)}
            placeholder="Plak of typ een patiënt-id, ingreep-id, opnamenummer of procedure" className={`mt-1 ${INPUT} py-2.5 text-base`} />
        </div>
        <div className="lg:col-span-2">
          <label htmlFor="f-arts" className={veld}>Arts</label>
          <select id="f-arts" value={filters.arts || data?.eigen_arts || "alle"} onChange={(e) => zet("arts", e.target.value)} className={`mt-1 ${SELECT}`}>
            <option value="alle">Alle artsen</option>
            {(data?.artsen ?? []).map((a) => <option key={a.email} value={a.email}>{a.naam}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="f-regio" className={veld}>Lichaamsregio</label>
          <select id="f-regio" value={filters.regio} onChange={(e) => zet("regio", e.target.value)} className={`mt-1 ${SELECT}`}>
            <option value="">Alle regio's</option>
            {(data?.regios ?? []).map((r) => <option key={r} value={r}>{r}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="f-van" className={veld}>Van</label>
          <input id="f-van" type="date" value={filters.van} max={filters.tot || undefined} onChange={(e) => zet("van", e.target.value)} className={`mt-1 ${DATUM_INPUT}`} />
        </div>
        <div>
          <label htmlFor="f-tot" className={veld}>Tot en met</label>
          <input id="f-tot" type="date" value={filters.tot} min={filters.van || undefined} onChange={(e) => zet("tot", e.target.value)} className={`mt-1 ${DATUM_INPUT}`} />
        </div>
      </form>

      <div className="mt-6 flex min-h-5 items-center justify-between text-sm text-muted" aria-live="polite">
        <span>
          {!data ? "" : data.totaal === 0 ? "Geen ingrepen gevonden." : `${eerste}–${laatste} van ${data.totaal} ingrepen`}
        </span>
        {filtersActief && (
          <button type="button" onClick={wis} className={`rounded-md font-medium text-primary hover:underline ${FOCUS}`}>Filters wissen</button>
        )}
      </div>

      {!data && <Laden tekst="Ingrepen laden…" className="py-20" />}
      {data && data.ingrepen.length > 0 && (
        <div className="relative mt-2">
        {bezig && <div className="absolute inset-x-0 top-24 z-10 flex justify-center"><Laden tekst="Ingrepen laden…" /></div>}
        <div aria-busy={bezig} className={`overflow-x-auto rounded-xl border border-line bg-white transition-opacity ${bezig ? "pointer-events-none opacity-40" : ""}`}>
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="px-3 py-2 font-medium">Nr.</th>
                <th className="px-3 py-2 font-medium">Datum</th>
                <th className="px-3 py-2 font-medium">Patiënt</th>
                <th className="px-3 py-2 font-medium">Procedures</th>
                <th className="px-3 py-2 font-medium">Arts</th>
                <th className="px-3 py-2 font-medium">Regio</th>
                <th className="px-3 py-2"><span className="sr-only">Openen</span></th>
                <th className="w-8 py-2 pr-3"><span className="sr-only">Verwijderen</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data.ingrepen.map((i) => (
                <tr key={i.ingreep_id} className="align-top">
                  <td className="whitespace-nowrap px-3 py-2.5 tabular-nums text-muted">{i.ingreep_id}</td>
                  <td className="whitespace-nowrap px-3 py-2.5 tabular-nums">{datum(i.datum)}</td>
                  <td className="whitespace-nowrap px-3 py-2.5">
                    {i.patient_id}
                    <span className="block text-xs text-muted">
                      {[i.geslacht, i.geboortedatum && datum(i.geboortedatum)].filter(Boolean).join(" · ")}
                    </span>
                  </td>
                  <td className="min-w-64 px-3 py-2.5">
                    {i.procedures.length === 0 && <span className="text-muted">–</span>}
                    {i.procedures.map((p) => (
                      <div key={p.procedure_key} className="pb-1 last:pb-0">
                        {p.naam ?? p.procedure_key}
                        <span className="block text-xs text-muted">
                          <span className="font-mono">{p.procedure_key}</span>
                          {procedureDetail(p) && ` · ${procedureDetail(p)}`}
                        </span>
                      </div>
                    ))}
                    {i.procedures.length === 0 && i.lateraliteit && <span className="text-xs text-muted">{i.lateraliteit}</span>}
                  </td>
                  <td className="px-3 py-2.5">{i.arts ?? "–"}</td>
                  <td className="whitespace-nowrap px-3 py-2.5">{i.regio ?? "–"}</td>
                  <td className="px-3 py-2.5"><Stappen ingreep={i} /></td>
                  <td className="py-2 pr-3 text-right">
                    <button type="button" onClick={() => setTeVerwijderen(i)} aria-label={`Verwijder ingreep ${i.ingreep_id}`} title="Verwijderen"
                      className={`rounded-md p-1 text-muted hover:bg-red-50 hover:text-red-700 ${FOCUS}`}>
                      <svg aria-hidden viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
                        <path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3" />
                      </svg>
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        </div>
      )}

      {data && data.totaal > data.per_pagina && (
        <nav className="mt-4 flex items-center justify-between text-sm" aria-label="Pagina's">
          <button type="button" disabled={pagina <= 1} onClick={() => setPagina(pagina - 1)}
            className={`rounded-md px-3 py-1.5 font-medium text-primary ring-1 ring-line disabled:opacity-40 ${FOCUS}`}>‹ Vorige</button>
          <span className="tabular-nums text-muted">Pagina {data.pagina} van {Math.ceil(data.totaal / data.per_pagina)}</span>
          <button type="button" disabled={laatste >= data.totaal} onClick={() => setPagina(pagina + 1)}
            className={`rounded-md px-3 py-1.5 font-medium text-primary ring-1 ring-line disabled:opacity-40 ${FOCUS}`}>Volgende ›</button>
        </nav>
      )}
      {teVerwijderen && (
        <Verwijderen ingreep={teVerwijderen} onAnnuleer={() => setTeVerwijderen(null)}
          onKlaar={() => { setTeVerwijderen(null); setPoging((p) => p + 1); }} />
      )}
    </Kader>
  );
}
