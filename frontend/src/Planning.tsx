import { useEffect, useState } from "react";
import { ApiFout, haalJaaroverzicht, haalPlanning } from "./api";
import { Kader } from "./Kader";
import { Laden } from "./Spinner";
import { SELECT } from "./velden";
import { OntbrekendeRapportages } from "./OntbrekendeRapportages";
import { OntslagMelding } from "./OntslagMelding";
import { Annulatie } from "./Annulatie";
import { Jaarkalender, JaarkalenderSkeleton } from "./Jaarkalender";
import { OntbrekendLink, Weekring } from "./Weekring";
import type { Jaaroverzicht, PlanningAntwoord, PlanningDag } from "./types";

const DAGEN = ["Maandag", "Dinsdag", "Woensdag", "Donderdag", "Vrijdag", "Zaterdag", "Zondag"];
const MAANDEN = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september", "oktober", "november", "december"];
const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";

// Datums blijven ISO-tekst (YYYY-MM-DD); rekenen op UTC om zomertijd te vermijden.
const naarDatum = (iso: string) => new Date(`${iso}T00:00:00Z`);
const plusDagen = (iso: string, n: number) => new Date(naarDatum(iso).getTime() + n * 86400000).toISOString().slice(0, 10);

function weeklabel(maandag: string): string {
  const a = naarDatum(maandag), z = naarDatum(plusDagen(maandag, 6));
  const deel = (d: Date, jaar = false, maand = true) => `${d.getUTCDate()}${maand ? ` ${MAANDEN[d.getUTCMonth()]}` : ""}${jaar ? ` ${d.getUTCFullYear()}` : ""}`;
  if (a.getUTCFullYear() !== z.getUTCFullYear()) return `${deel(a, true)} – ${deel(z, true)}`;
  if (a.getUTCMonth() !== z.getUTCMonth()) return `${deel(a)} – ${deel(z, true)}`;
  return `${deel(a, false, false)} – ${deel(z, true)}`;
}

// De laatst gekozen arts blijft onthouden in deze browser (voor assistenten en admins, die de hele dag bij dezelfde arts werken).
// De server gebruikt ze enkel als de aangemelde gebruiker zelf geen arts is: een arts start altijd op de eigen planning.
const ARTS_SLEUTEL = "reporth_planning_arts";
const onthoudenArts = (): string => {
  try { return localStorage.getItem(ARTS_SLEUTEL) ?? ""; } catch { return ""; }
};
const bewaarArts = (email: string) => {
  try { localStorage.setItem(ARTS_SLEUTEL, email); } catch { /* opslag geblokkeerd: dan blijft het bij de URL */ }
};

export function Planning() {
  const params = new URLSearchParams(window.location.search);
  const [week, setWeek] = useState(params.get("week") ?? "");
  const [arts, setArts] = useState(params.get("arts") ?? "");
  const [data, setData] = useState<PlanningAntwoord | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [toonOntbrekend, setToonOntbrekend] = useState(false);
  const [dag, setDag] = useState<number | null>(null);
  const [poging, setPoging] = useState(0);
  const [bezig, setBezig] = useState(true);
  const [jaar, setJaar] = useState<Jaaroverzicht | null | undefined>(undefined); // undefined = laadt nog, null = niet beschikbaar

  useEffect(() => {
    let geannuleerd = false;
    setFout(null);
    setBezig(true);
    haalPlanning(week, arts, onthoudenArts())
      .then((d) => {
        if (geannuleerd) return;
        setData(d);
        setBezig(false);
        setDag((huidig) => huidig ?? d.dag_index);
      })
      .catch((e: unknown) => {
        if (geannuleerd) return;
        setBezig(false);
        setFout(e instanceof ApiFout ? e.message : "Er ging iets mis.");
      });
    return () => {
      geannuleerd = true;
    };
  }, [week, arts, poging]);

  // Year-to-date van de arts die de planning toont; apart geladen, zodat een trage query de planning niet ophoudt.
  // Een fout laat de kalender gewoon weg: het is een extraatje, geen reden voor een foutscherm.
  const artsEmail = data?.arts_email ?? "";
  const jaarToegestaan = !!data?.jaaroverzicht_toegestaan; // persoonlijk: de server weigert de rest ook
  useEffect(() => {
    if (!artsEmail || !jaarToegestaan) { setJaar(null); return; }
    let geannuleerd = false;
    setJaar(undefined);
    haalJaaroverzicht(artsEmail).then((a) => { if (!geannuleerd) setJaar(a.overzicht); }).catch(() => { if (!geannuleerd) setJaar(null); });
    return () => { geannuleerd = true; };
  }, [artsEmail, jaarToegestaan]);

  // Houd week en arts in de URL, zodat de pagina herlaadbaar en deelbaar is.
  useEffect(() => {
    const q = new URLSearchParams({ ...(week && { week }), ...(arts && { arts }) }).toString();
    window.history.replaceState(null, "", q ? `/?${q}` : "/");
  }, [week, arts]);

  const kiesWeek = (w: string) => { setWeek(w); setDag(null); setBezig(true); };
  // setBezig meteen: de dropdown toont zo direct de gekozen arts, nog vóór de effect-render.
  const kiesArts = (a: string) => { setArts(a); bewaarArts(a); setBezig(true); };

  if (fout) {
    return (
      <Kader breed>
        <div className="mx-auto max-w-md rounded-xl bg-white p-8 shadow-sm ring-1 ring-line">
          <h1 className="text-lg font-semibold text-primary">Planning niet beschikbaar</h1>
          <p className="mt-2 text-sm text-muted">{fout}</p>
          <button onClick={() => setPoging((p) => p + 1)} className={`mt-6 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white hover:opacity-90 ${FOCUS}`}>
            Opnieuw proberen
          </button>
        </div>
      </Kader>
    );
  }
  if (!data) return <PlanningSkeleton />;

  const huidigeDag = dag ?? data.dag_index;
  const artsNaam = data.artsen.find((a) => a.email === data.arts_email)?.naam;
  const dezeWeek = data.maandag <= data.vandaag && data.vandaag < plusDagen(data.maandag, 7);
  const eerder = data.ontbrekend.length; // zoveel rijen staan in de popup
  // Een lege weekenddag (niet de gekozen) wordt smal en kort getoond, zodat de werkdagen ruimte krijgen.
  const smalle = (i: number) => i >= 5 && data.overzicht!.dagen[i].aantal_open === 0 && i !== huidigeDag;
  const kolommen = (data.overzicht?.dagen ?? []).map((_, i) => (smalle(i) ? "0.55fr" : "1fr")).join(" ");
  const vernieuw = () => setPoging((p) => p + 1); // na een annulatie: planning opnieuw laden
  const pijl = `rounded-md p-1 text-muted hover:text-primary ${FOCUS}`;

  return (
    <Kader breed>
      <div className="flex justify-end">
        <div className="w-full sm:w-64">
          <label htmlFor="arts" className="sr-only">Arts</label>
          <select id="arts" value={(bezig && arts) || data.arts_email || ""} onChange={(e) => kiesArts(e.target.value)} className={SELECT}>
            {!data.arts_email && <option value="" disabled>Kies een arts…</option>}
            {data.artsen.map((a) => <option key={a.email} value={a.email}>{a.naam}</option>)}
          </select>
        </div>
      </div>

      <div className="relative">
      {bezig && <div className="absolute inset-x-0 top-24 z-10 flex justify-center"><Laden tekst="Planning laden…" /></div>}
      <div aria-busy={bezig} className={bezig ? "pointer-events-none opacity-40 transition-opacity" : "transition-opacity"}>
      {!data.overzicht ? (
        <>
          <h1 className="mt-4 text-2xl font-semibold tracking-tight text-primary">Weekoverzicht</h1>
          <p className="mt-1 text-sm text-muted">Je account is niet gekoppeld aan een arts. Kies rechtsboven een arts om de planning te zien.</p>
        </>
      ) : (
        <>
          <section className="mt-4 rounded-xl border border-line bg-white" aria-labelledby="weekplanning-titel">
            <div className="flex flex-wrap items-start justify-between gap-x-8 gap-y-4 px-5 pt-5">
              <div className="flex items-center gap-4">
                {data.overzicht.totaal > 0 && <Weekring gerapporteerd={data.overzicht.gerapporteerd} totaal={data.overzicht.totaal} />}
                <div>
                  <h1 id="weekplanning-titel" className="text-2xl font-semibold tracking-tight text-primary">Weekplanning {artsNaam}</h1>
                  <p className="mt-0.5 text-sm tabular-nums text-muted">
                    {data.overzicht.totaal === 0
                      ? "Geen geplande ingrepen in deze week"
                      : `${data.overzicht.gerapporteerd}/${data.overzicht.totaal} getarificeerd${data.overzicht.gerapporteerd >= data.overzicht.totaal && data.ontbrekend.length === 0 ? " · Alles bij" : ""}`}
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-1 text-sm text-muted">
                {!dezeWeek && (
                  <button onClick={() => kiesWeek("")} className={`mr-2 rounded-md font-medium text-primary hover:underline ${FOCUS}`}>Deze week</button>
                )}
                <button onClick={() => kiesWeek(plusDagen(data.maandag, -7))} className={pijl} aria-label="Vorige week">‹</button>
                <span className="tabular-nums">Week {data.weeknummer} · {weeklabel(data.maandag)}</span>
                <button onClick={() => kiesWeek(plusDagen(data.maandag, 7))} className={pijl} aria-label="Volgende week">›</button>
              </div>
            </div>

            <div role="tablist" aria-label="Openstaande ingrepen per dag" className="mx-5 mt-5 grid border-b border-line" style={{ gridTemplateColumns: kolommen }}>
            {data.overzicht.dagen.map((d, i) => {
              const vandaag = d.datum === data.vandaag;
              const smal = smalle(i);
              return (
                <button
                  key={d.datum} role="tab" aria-selected={i === huidigeDag} onClick={() => setDag(i)}
                  aria-label={`${DAGEN[i]} ${naarDatum(d.datum).getUTCDate()}${vandaag ? " (vandaag)" : ""}, ${d.aantal_open} open`}
                  className={`-mb-px flex flex-col items-center gap-0.5 border-b-2 border-transparent px-1 pb-2 text-muted hover:text-primary aria-selected:border-primary aria-selected:text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40`}
                >
                  <span className="text-sm">
                    {smal ? <span>{DAGEN[i].slice(0, 2)}</span> : <><span className="sm:hidden">{DAGEN[i].slice(0, 2)}</span><span className="hidden sm:inline">{DAGEN[i]}</span></>}{" "}
                    <span className={`font-medium tabular-nums ${vandaag ? "font-bold text-ink" : ""}`}>{naarDatum(d.datum).getUTCDate()}/{naarDatum(d.datum).getUTCMonth() + 1}</span>
                  </span>
                  <span className={`flex items-center gap-1 text-xs tabular-nums ${d.aantal_open ? "font-medium text-ink" : "opacity-40"}`}>
                    {d.aantal_open > 0 && <span className="inline-block h-1.5 w-1.5 rounded-full bg-accent ring-1 ring-primary/40" aria-hidden />}
                    {d.aantal_open} open
                  </span>
                </button>
              );
            })}
            </div>
            <Dagpaneel dag={data.overzicht.dagen[huidigeDag]} naam={DAGEN[huidigeDag]} arts={data.arts_email} onKlaar={vernieuw} />
            {eerder > 0 && (
              <div className="border-t border-line px-5 py-3"><OntbrekendLink aantal={eerder} onClick={() => setToonOntbrekend(true)} /></div>
            )}
          </section>
          {artsEmail && jaarToegestaan && jaar === undefined && <JaarkalenderSkeleton />}
          {jaar && <Jaarkalender data={jaar} artsEmail={artsEmail} />}
          {toonOntbrekend && <OntbrekendeRapportages rijen={data.ontbrekend} onSluit={() => setToonOntbrekend(false)} onKlaar={vernieuw} />}
        </>
      )}
      </div>
      </div>
    </Kader>
  );
}

// Plaatshouder met de vorm van de kaart, zodat de pagina bij het laden niet verspringt.
function PlanningSkeleton() {
  const blok = "rounded bg-line";
  return (
    <Kader breed>
      <div role="status" aria-label="Planning laden" className="animate-pulse motion-reduce:animate-none">
        <div className="mt-4 rounded-xl border border-line bg-white p-5">
          <div className="flex items-center gap-4">
            <div className="h-16 w-16 flex-none rounded-full bg-line" />
            <div className="flex-1 space-y-2"><div className={`h-6 w-72 max-w-full ${blok}`} /><div className={`h-4 w-32 ${blok}`} /></div>
          </div>
          <div className="mt-6 grid grid-cols-5 gap-4 border-b border-line pb-3">
            {[0, 1, 2, 3, 4].map((i) => <div key={i} className={`mx-auto h-4 w-20 ${blok}`} />)}
          </div>
          <div className="mt-4 space-y-4 pb-2">
            {[0, 1, 2].map((i) => <div key={i} className="flex gap-4"><div className={`h-4 w-12 ${blok}`} /><div className={`h-4 flex-1 max-w-md ${blok}`} /></div>)}
          </div>
        </div>
      </div>
    </Kader>
  );
}

function Dagpaneel({ dag, naam, arts, onKlaar }: { dag: PlanningDag; naam: string; arts: string | null; onKlaar: () => void }) {
  return (
    <section role="tabpanel" aria-label={naam} className="pb-2">
      {dag.zalen.length === 0 && <p className="px-5 py-10 text-center text-sm text-muted">Geen openstaande ingrepen op deze dag.</p>}
      {dag.zalen.map((z) => (
        // Patiënten van één zaal horen bij elkaar (geen lijn ertussen); een lijn scheidt enkel de zalen.
        <div key={z.zaal ?? "onbekend"} className="border-t border-line pb-2 first:border-t-0">
          <h3 className="px-5 pt-4 pb-1 text-xs font-medium uppercase tracking-wide text-muted"><span className="font-bold">Operatiezaal:</span> {z.zaal || "onbekend"}</h3>
          <ul>
            {z.ingrepen.map((r) => (
              <li key={`${r.patient_id}-${r.planning_hash}`} className="flex flex-wrap items-center gap-x-3 gap-y-2 px-5 py-1.5">
                <a
                  href={`/tarificatie/nieuw/${encodeURIComponent(r.patient_id)}/${r.planning_hash}`}
                  className={`-mx-2 flex min-w-0 flex-1 flex-col gap-0.5 rounded-md px-2 py-1.5 hover:bg-surface sm:flex-row sm:items-center sm:gap-4 ${FOCUS}`}
                >
                  <span className="w-12 flex-none text-sm tabular-nums text-muted">{r.tijd}</span>
                  <span className="flex flex-none flex-col text-sm tabular-nums sm:w-44">
                    <span className="text-ink">{r.patient_id}</span>
                    <span className="text-muted">{[r.geslacht, r.geboortedatum].filter(Boolean).join(" · ")}</span>
                  </span>
                  <span className="min-w-0 flex-1"><span className="underline decoration-accent decoration-2 underline-offset-4">{r.beschrijving || "Geen omschrijving"}</span></span>
                </a>
                <Annulatie patientId={r.patient_id} planningHash={r.planning_hash} beschrijving={r.beschrijving} onKlaar={onKlaar} />
              </li>
            ))}
          </ul>
        </div>
      ))}
      {/* Op elke dag: de arts kan zoeken of een patiënt een andere dag gepland staat, of een spoedpatiënt toevoegen. */}
      {/* Daaronder, enkel als er iets open staat: de link naar de ontslagformulieren rug van deze arts. */}
      <div className={`space-y-2 px-5 pb-1 ${dag.zalen.length > 0 ? "border-t border-line pt-3" : ""}`}>
        <div>
          <a href="/patienten" className={`rounded-sm text-sm font-medium text-primary underline decoration-accent decoration-2 underline-offset-4 ${FOCUS}`}>
            + Spoedpatiënt zoeken
          </a>
        </div>
        <OntslagMelding arts={arts} />
      </div>
    </section>
  );
}
