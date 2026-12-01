import { useEffect, useState, type ReactNode } from "react";
import { ApiFout, haalDagoverzicht } from "./api";
import { Kader } from "./Kader";
import { DATUM_INPUT } from "./velden";
import type { DagGeregistreerd, DagGeregistreerdSectie, DagOverzicht, DagPlanning } from "./types";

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

const RIJ = "relative grid grid-cols-[4rem_1fr] gap-x-3 gap-y-0.5 px-4 py-2 text-sm sm:items-baseline";

// Sectie 1: enkel de planning (nog geen ingreep).
function Planningsrij({ i }: { i: DagPlanning }) {
  return (
    <li className={`${RIJ} sm:grid-cols-[3rem_7rem_9rem_1fr]`}>
      <span className="tabular-nums text-muted">{i.tijd}</span>
      <span className="font-medium text-primary">{i.domein ?? "–"}</span>
      <span className="text-muted">{i.lateraliteit ?? "–"}</span>
      <span className="col-span-2 min-w-0 text-primary sm:col-span-1">{i.beschrijving || "Geen omschrijving"}</span>
    </li>
  );
}

// Secties 3 en 4: enkel wat geregistreerd is in de tarificatie.
function Ingreeprij({ i }: { i: DagGeregistreerd }) {
  return (
    <li className={`${RIJ} hover:bg-surface sm:grid-cols-[4rem_7rem_6rem_1fr_3.5rem_5rem_4.5rem_4rem_12rem]`}>
      <span className="tabular-nums">
        {/* De hele rij is klikbaar (::after over de rij); de link zelf toont het ingreepnummer. */}
        <a href={`/tarificatie/ingreep/${i.ingreep_id}`} title="Open de tarificatie van deze ingreep" className={`font-medium text-primary underline underline-offset-2 after:absolute after:inset-0 ${FOCUS}`}>#{i.ingreep_id}</a>
      </span>
      <span className="font-medium text-primary">{i.domein ?? "–"}</span>
      <span className="text-muted">{i.lateraliteit ?? "–"}</span>
      <span className="col-span-2 min-w-0 text-primary sm:col-span-1">{i.procedures.length ? i.procedures.join(", ") : "Geen procedures"}</span>
      <span className="col-span-2 text-muted sm:col-span-1" title="Geregistreerd met de nieuwe versie (v3) of met Retool">{i.in_v3 ? "v3" : "Retool"}</span>
      <span className="col-span-2 sm:col-span-1"><Vink aan={i.heeft_details} label="Details" titel="Detailformulier ingevuld" /></span>
      <span className="col-span-2 sm:col-span-1"><Vink aan={i.heeft_notitie} label="Notitie" titel="Snelle notitie" /></span>
      <span className="col-span-2 sm:col-span-1"><Vink aan={i.heeft_brief} label="Brief" titel="Brief bewaard" /></span>
      <span className="col-span-2 truncate text-xs text-muted sm:col-span-1" title="Opgeslagen door (user_retool)">{i.getarificeerd_door ?? ""}</span>
    </li>
  );
}

// De vier secties, in volgorde; `id` is het anker van de snelle links bovenaan.
const SECTIES = [
  { id: "open", titel: "Geplande ingrepen, nog niet geregistreerd", uitleg: "Volgens de planning: campus, operatiezaal en arts." },
  { id: "geannuleerd", titel: "Geannuleerde ingrepen", uitleg: "Bij een annulatie wordt de planning zelf niet bewaard: enkel de reden, wie annuleerde en wanneer." },
  { id: "gepland", titel: "Geplande ingrepen, reeds geregistreerd", uitleg: "Zoals geregistreerd in de tarificatie (campus, arts, regio, lateraliteit, procedures)." },
  { id: "ongepland", titel: "Ongeplande ingrepen, reeds geregistreerd", uitleg: "Gestart via Zoek patiënt, zonder planning uit het ziekenhuis. Zoals geregistreerd in de tarificatie." },
] as const;
type SectieId = (typeof SECTIES)[number]["id"];
const sectie = (id: SectieId) => SECTIES.find((s) => s.id === id)!;

function SnelleLinks({ data }: { data: DagOverzicht }) {
  return (
    <nav aria-label="Secties" className="flex flex-wrap gap-2">
      {SECTIES.map((s) => (
        <a key={s.id} href={`#${s.id}`} className={`rounded-full bg-surface px-3 py-1 text-sm text-primary ring-1 ring-line hover:bg-white ${FOCUS}`}>
          {s.titel} <span className="text-muted">· {data[s.id].aantal}</span>
        </a>
      ))}
    </nav>
  );
}

function Sectie({ id, aantal, children }: { id: SectieId; aantal: number; children: ReactNode }) {
  const { titel, uitleg } = sectie(id);
  return (
    <section id={id} aria-label={titel} className="scroll-mt-6 space-y-4">
      <div>
        <h2 className="text-xl font-semibold text-primary">{titel} <span className="text-sm font-normal text-muted">· {aantal}</span></h2>
        <p className="mt-1 text-sm text-muted">{uitleg}</p>
      </div>
      {aantal === 0 ? <p className="text-sm text-muted">Geen.</p> : children}
    </section>
  );
}

function Campus({ naam, aantal, children }: { naam: string; aantal: number; children: ReactNode }) {
  return (
    <div>
      <h3 className="text-base font-semibold text-primary">{naam} <span className="text-sm font-normal text-muted">· {aantal}</span></h3>
      <div className="mt-2 space-y-3">{children}</div>
    </div>
  );
}

function Geregistreerd({ sectie }: { sectie: DagGeregistreerdSectie }) {
  return (
    <>
      {sectie.campussen.map((c) => (
        <Campus key={c.campus} naam={c.campus} aantal={c.aantal}>
          <div className="rounded-xl border border-line bg-white">
            {c.artsen.map((a) => (
              <div key={a.arts} className="border-t border-line first:border-t-0">
                <h4 className="px-4 pt-3 text-sm font-medium text-primary">{a.arts}</h4>
                <ul className="divide-y divide-line pb-1">{a.ingrepen.map((i) => <Ingreeprij key={i.ingreep_id} i={i} />)}</ul>
              </div>
            ))}
          </div>
        </Campus>
      ))}
    </>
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
      <p className="mt-2 text-sm text-muted">Wat op deze dag gepland, geannuleerd en geregistreerd is.</p>

      <div className="mt-6 flex flex-wrap items-center gap-2">
        <button type="button" className={KNOP} disabled={!datum} onClick={() => ga(verschuif(datum, -1))} aria-label="Vorige dag">←</button>
        <input type="date" aria-label="Datum" className={`${DATUM_INPUT} w-auto`} value={datum} onChange={(e) => e.target.value && ga(e.target.value)} />
        <button type="button" className={KNOP} disabled={!datum} onClick={() => ga(verschuif(datum, 1))} aria-label="Volgende dag">→</button>
        {data && data.datum !== data.vandaag && <button type="button" className={KNOP} onClick={() => ga(data.vandaag)}>Vandaag</button>}
        {data && <span className="ml-2 text-sm text-muted">{lang(data.datum)}</span>}
      </div>

      <div className="mt-6 space-y-10" aria-live="polite">
        {fout ? (
          <p role="alert" className="text-sm text-red-700">{fout}{" "}
            <button type="button" onClick={() => setPoging((p) => p + 1)} className={`underline ${FOCUS}`}>Opnieuw proberen</button>
          </p>
        ) : !data ? (
          <p className="text-sm text-muted">Laden…</p>
        ) : (
          <>
            <SnelleLinks data={data} />
            <Sectie id="open" aantal={data.open.aantal}>
              {data.open.campussen.map((c) => (
                <Campus key={c.campus} naam={c.campus} aantal={c.aantal}>
                  {c.zalen.map((z) => (
                    <div key={z.zaal} className="rounded-xl border border-line bg-white">
                      <h4 className="rounded-t-xl bg-surface px-4 py-2 text-sm font-semibold text-primary">{z.zaal} <span className="font-normal text-muted">· {z.aantal}</span></h4>
                      {z.artsen.map((a) => (
                        <div key={a.arts} className="border-t border-line first:border-t-0">
                          <h5 className="px-4 pt-3 text-sm font-medium text-primary">{a.arts}</h5>
                          <ul className="divide-y divide-line pb-1">{a.ingrepen.map((i, n) => <Planningsrij key={n} i={i} />)}</ul>
                        </div>
                      ))}
                    </div>
                  ))}
                </Campus>
              ))}
            </Sectie>

            <Sectie id="geannuleerd" aantal={data.geannuleerd.aantal}>
              <ul className="divide-y divide-line rounded-xl border border-line bg-white">
                {data.geannuleerd.rijen.map((r, n) => (
                  <li key={n} className="grid grid-cols-[6rem_1fr] gap-x-3 px-4 py-2 text-sm sm:grid-cols-[6rem_14rem_1fr]">
                    <span className="tabular-nums text-muted">{r.tijdstip ?? "–"}</span>
                    <span className="text-primary">{r.reden ?? "Geen reden"}</span>
                    <span className="col-span-2 truncate text-xs text-muted sm:col-span-1">{r.door ?? ""}</span>
                  </li>
                ))}
              </ul>
            </Sectie>

            <Sectie id="gepland" aantal={data.gepland.aantal}>
              <Geregistreerd sectie={data.gepland} />
            </Sectie>

            <Sectie id="ongepland" aantal={data.ongepland.aantal}>
              <Geregistreerd sectie={data.ongepland} />
            </Sectie>
          </>
        )}
      </div>
    </Kader>
  );
}
