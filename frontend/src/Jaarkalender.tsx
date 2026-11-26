import { useEffect, useRef, useState } from "react";
import { haalJaarDag } from "./api";
import { IcoonVolgende } from "./Icoon";
import type { JaarDagIngreep, Jaaroverzicht } from "./types";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/60";
const DAGEN = ["ma", "di", "wo", "do", "vr", "za", "zo"];
const MAANDEN = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"];
const DAG_MS = 86400000;
const BALLON_BREEDTE = 360;

// Datums blijven ISO-tekst; rekenen op UTC om zomertijd te vermijden.
const ms = (iso: string) => new Date(`${iso}T00:00:00Z`).getTime();
const iso = (t: number) => new Date(t).toISOString().slice(0, 10);
const weekdag = (t: number) => (new Date(t).getUTCDay() + 6) % 7; // 0 = maandag

// Kleurtrap per aantal ingrepen: 0, 1-2, 3-4, 5 of meer.
const TRAPPEN = [
  "var(--color-border)",
  "color-mix(in srgb, var(--color-primary) 28%, white)",
  "color-mix(in srgb, var(--color-primary) 58%, white)",
  "var(--color-primary)",
];
const trap = (n: number) => (n <= 0 ? 0 : n <= 2 ? 1 : n <= 4 ? 2 : 3);

const lang = (isoDatum: string) => {
  const t = ms(isoDatum);
  return `${DAGEN[weekdag(t)]} ${new Date(t).getUTCDate()} ${MAANDEN[new Date(t).getUTCMonth()]}`;
};

// Een vakje per dag van 1 januari tot vandaag (kolom = week, rij = ma t/m zo), donkerder bij meer ingrepen.
export function Jaarkalender({ data, artsEmail }: { data: Jaaroverzicht; artsEmail: string }) {
  const start = ms(data.van), einde = ms(data.tot);
  const eerste = start - weekdag(start) * DAG_MS; // maandag van de week met 1 januari
  const weken = Math.floor((einde - eerste) / (7 * DAG_MS)) + 1;
  const gemiddeld = data.totaal / ((einde - start) / DAG_MS + 1) * 7; // per kalenderweek, over de dagen sinds 1 januari
  const aantallen = new Map(data.dagen.map((d) => [d.datum, d.aantal]));

  // Tekstballon bij hover/focus op een dag met ingrepen: de ingrepen worden pas na een korte hover opgehaald en per dag onthouden.
  const [ballon, setBallon] = useState<{ dag: string; links: number; top: number } | null>(null);
  const [inhoud, setInhoud] = useState<Record<string, DagInhoud | "fout">>({});
  const open = useRef<ReturnType<typeof setTimeout>>();
  const dicht = useRef<ReturnType<typeof setTimeout>>();
  const ballonRef = useRef<HTMLDivElement>(null);
  const opgehaald = useRef(new Set<string>());
  const wis = () => { clearTimeout(open.current); clearTimeout(dicht.current); };
  const sluit = () => { clearTimeout(open.current); clearTimeout(dicht.current); dicht.current = setTimeout(() => setBallon(null), 150); };
  const toon = (dag: string, el: HTMLElement, vertraging: number) => {
    wis();
    open.current = setTimeout(() => {
      const r = el.getBoundingClientRect();
      // Naast het vakje (rechts, of links als daar geen plaats is), zodat de ballon de buurvakjes niet afdekt en de muis er horizontaal naartoe kan.
      const rechts = r.right + 6 + BALLON_BREEDTE + 8 <= window.innerWidth;
      const links = rechts ? r.right + 6 : Math.max(8, r.left - 6 - BALLON_BREEDTE);
      // Verticaal gecentreerd op het vakje (zodat de ballon naar boven en naar onder groeit); bij een vakje dicht bij de rand schuift het midden op.
      const top = Math.max(window.innerHeight / 4, Math.min(r.top + r.height / 2, (window.innerHeight * 3) / 4));
      setBallon({ dag, links, top });
      if (opgehaald.current.has(dag)) return;
      opgehaald.current.add(dag);
      haalJaarDag(dag, artsEmail).then((a) => setInhoud((x) => ({ ...x, [dag]: a }))).catch(() => { opgehaald.current.delete(dag); setInhoud((x) => ({ ...x, [dag]: "fout" })); });
    }, vertraging);
  };
  // Scrollen of Escape sluit de ballon meteen (hij staat vast op het scherm en zou anders naast het vakje hangen).
  useEffect(() => {
    if (!ballon) return;
    const weg = () => { wis(); setBallon(null); };
    const scroll = (e: Event) => { if (!(e.target instanceof Node && ballonRef.current?.contains(e.target))) weg(); }; // scrollen in de ballon zelf sluit hem niet
    const toets = (e: KeyboardEvent) => e.key === "Escape" && weg();
    window.addEventListener("scroll", scroll, true);
    window.addEventListener("keydown", toets);
    return () => { window.removeEventListener("scroll", scroll, true); window.removeEventListener("keydown", toets); };
  }, [ballon]);
  useEffect(() => wis, []);

  const cellen: React.ReactNode[] = [];
  const maanden: { kolom: number; naam: string }[] = [];
  for (let w = 0; w < weken; w++) {
    for (let d = 0; d < 7; d++) {
      const t = eerste + (w * 7 + d) * DAG_MS;
      const dag = iso(t);
      if (t < start || t > einde) { cellen.push(<div key={dag} />); continue; }
      const n = aantallen.get(dag) ?? 0;
      if (new Date(t).getUTCDate() === 1 || (w === 0 && t === start)) maanden.push({ kolom: w, naam: MAANDEN[new Date(t).getUTCMonth()] });
      const tekst = `${lang(dag)}: ${n === 0 ? "geen ingrepen" : n === 1 ? "1 ingreep" : `${n} ingrepen`}`;
      const klasse = `aspect-square rounded-[3px] ${t === einde ? "ring-2 ring-accent ring-offset-1" : ""}`;
      // Een dag met ingrepen opent die dag in de historiek (van de arts die de kalender toont).
      cellen.push(
        n > 0 ? (
          <a
            key={dag} href={`/ingrepen?${new URLSearchParams({ arts: artsEmail, van: dag, tot: dag })}`} aria-label={tekst}
            onMouseEnter={(e) => toon(dag, e.currentTarget, 250)} onMouseLeave={sluit}
            onFocus={(e) => toon(dag, e.currentTarget, 0)} onBlur={sluit}
            className={`${klasse} hover:ring-2 hover:ring-primary/50 ${FOCUS}`} style={{ backgroundColor: TRAPPEN[trap(n)] }}
          />
        ) : (
          <div key={dag} title={tekst} className={klasse} style={{ backgroundColor: TRAPPEN[0] }} />
        ),
      );
    }
  }
  const kolommen = { gridTemplateColumns: `repeat(${weken}, minmax(11px, 1fr))` };

  return (
    <section className="mt-10 rounded-xl border border-line bg-white px-5 py-4" aria-labelledby="jaar-titel">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-1">
        <div>
          <h2 id="jaar-titel" className="text-xs font-medium uppercase tracking-wide text-muted">Dit jaar tot nu</h2>
          <div className="text-2xl font-semibold tabular-nums tracking-tight text-primary">{data.totaal} {data.totaal === 1 ? "ingreep" : "ingrepen"}</div>
          <Regios regios={data.regios} totaal={data.totaal} />
        </div>
        <div className="text-sm tabular-nums text-muted">
          Gemiddeld aantal ingrepen per week: <span className="font-medium text-ink underline decoration-accent decoration-2 underline-offset-4">{Math.round(gemiddeld)}</span>
        </div>
      </div>

      <div className="mt-4 overflow-x-auto pb-1">
        <div className="flex gap-2" style={{ minWidth: weken * 15 + 24 }} aria-label={`${data.totaal} ingrepen dit jaar, per dag`}>
          <div className="grid w-4 flex-none grid-rows-[auto_repeat(7,1fr)] gap-[3px] text-[11px] leading-none text-muted" aria-hidden>
            <span className="h-3" />
            {DAGEN.map((d, i) => <span key={d} className="flex items-center">{i % 2 === 0 ? d : ""}</span>)}
          </div>
          <div className="min-w-0 flex-1">
            <div className="grid h-3 gap-[3px] text-[11px] leading-3 text-muted" style={kolommen} aria-hidden>
              {maanden.map((m) => <span key={m.kolom} className="whitespace-nowrap" style={{ gridColumn: m.kolom + 1 }}>{m.naam}</span>)}
            </div>
            <div className="mt-1 grid grid-flow-col grid-rows-7 gap-[3px]" style={kolommen}>{cellen}</div>
          </div>
        </div>
      </div>

      <div className="mt-3 flex items-center gap-1.5 text-xs text-muted" aria-hidden>
        minder {TRAPPEN.map((c) => <span key={c} className="inline-block h-3 w-3 rounded-[3px]" style={{ backgroundColor: c }} />)} meer
      </div>
      {ballon && (
        <DagBallon
          dag={ballon.dag} aantal={aantallen.get(ballon.dag) ?? 0} ingrepen={inhoud[ballon.dag]} links={ballon.links} top={ballon.top}
          onMouseEnter={wis} onMouseLeave={sluit} refEl={ballonRef}
        />
      )}
    </section>
  );
}

type DagInhoud = { ingrepen: JaarDagIngreep[]; verborgen: number };

const GESLACHT: Record<string, string> = { man: "man", vrouw: "vrouw" };

// Summiere tekstballon bij een dag: per ingreep de procedure, geslacht en leeftijd, met een link naar de tarificatie.
function DagBallon({ dag, aantal, ingrepen, links, top, onMouseEnter, onMouseLeave, refEl }: {
  dag: string; aantal: number; ingrepen: DagInhoud | "fout" | undefined; links: number; top: number;
  onMouseEnter: () => void; onMouseLeave: () => void; refEl: React.RefObject<HTMLDivElement>;
}) {
  const stijl = { left: links, top, width: BALLON_BREEDTE, maxHeight: 2 * Math.min(top - 8, window.innerHeight - top - 8), transform: "translateY(-50%)" };
  return (
    <div
      ref={refEl} role="tooltip" style={stijl} onMouseEnter={onMouseEnter} onMouseLeave={onMouseLeave}
      className="fixed z-20 overflow-y-auto rounded-lg border border-line bg-white p-3 text-sm shadow-lg ring-1 ring-black/5"
    >
      <div className="text-xs font-medium text-muted">{lang(dag)} · {aantal} {aantal === 1 ? "ingreep" : "ingrepen"}</div>
      {ingrepen === undefined && <p className="mt-2 text-muted">Laden…</p>}
      {ingrepen === "fout" && <p className="mt-2 text-red-700">Kon de ingrepen niet laden.</p>}
      {ingrepen !== undefined && ingrepen !== "fout" && (
        <ul className="mt-2 flex flex-col gap-2">
          {ingrepen.ingrepen.map((i) => (
            <li key={i.ingreep_id} className="flex items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <a
                  href={`/tarificatie/ingreep/${i.ingreep_id}`} title={i.naam}
                  className={`group flex items-start gap-1.5 rounded-sm text-primary ${FOCUS}`}
                >
                  <span className="group-hover:underline">{i.naam || "Geen procedure"}</span>
                  <span className="mt-0.5 flex-none text-muted group-hover:text-primary" aria-hidden><IcoonVolgende /></span>
                </a>
                <div className="text-xs text-muted">{[GESLACHT[i.geslacht] ?? i.geslacht, i.leeftijd !== null ? `${i.leeftijd} j` : ""].filter(Boolean).join(" · ")}</div>
              </div>
            </li>
          ))}
          {ingrepen.verborgen > 0 && <li className="text-xs text-muted">+ {ingrepen.verborgen} {ingrepen.verborgen === 1 ? "infiltratie" : "infiltraties"} niet getoond</li>}
        </ul>
      )}
    </div>
  );
}

// Verdeling over de lichaamsregio's als één regel onder het totaal: de grootste vijf met minstens 2%, de rest (en ingrepen zonder regio) als "Overig".
function Regios({ regios, totaal }: { regios: Jaaroverzicht["regios"]; totaal: number }) {
  if (totaal === 0 || regios.length === 0) return null;
  const top = regios.filter((r) => r.regio !== "Overig" && r.aantal / totaal >= 0.02).slice(0, 5);
  const rest = totaal - top.reduce((som, r) => som + r.aantal, 0);
  const delen = [...top, ...(rest > 0 ? [{ regio: "Overig", aantal: rest }] : [])];
  const pct = (n: number) => (n / totaal < 0.01 ? "<1" : String(Math.round((n / totaal) * 100)));
  return (
    <ul className="mt-1 flex flex-wrap gap-x-4 gap-y-0.5 text-sm text-muted" aria-label="Verdeling per regio">
      {delen.map((d) => (
        <li key={d.regio} className="tabular-nums" title={`${d.aantal} ${d.aantal === 1 ? "ingreep" : "ingrepen"}`}>
          {d.regio} <span className="text-ink">{pct(d.aantal)}%</span>
        </li>
      ))}
    </ul>
  );
}

// Plaatshouder terwijl de kalender laadt, zodat de pagina niet verspringt.
export function JaarkalenderSkeleton() {
  return (
    <section className="mt-10 animate-pulse rounded-xl border border-line bg-white px-5 py-4 motion-reduce:animate-none" aria-busy="true" aria-label="Jaaroverzicht laden">
      <div className="h-3 w-28 rounded bg-line" />
      <div className="mt-2 h-7 w-44 rounded bg-line" />
      <div className="mt-5 h-[130px] rounded-lg bg-surface" />
    </section>
  );
}
