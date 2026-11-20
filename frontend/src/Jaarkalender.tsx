import type { Jaaroverzicht } from "./types";

const DAGEN = ["ma", "di", "wo", "do", "vr", "za", "zo"];
const MAANDEN = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"];
const DAG_MS = 86400000;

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
export function Jaarkalender({ data }: { data: Jaaroverzicht }) {
  const start = ms(data.van), einde = ms(data.tot);
  const eerste = start - weekdag(start) * DAG_MS; // maandag van de week met 1 januari
  const weken = Math.floor((einde - eerste) / (7 * DAG_MS)) + 1;
  const gemiddeld = data.totaal / ((einde - start) / DAG_MS + 1) * 7; // per kalenderweek, over de dagen sinds 1 januari
  const aantallen = new Map(data.dagen.map((d) => [d.datum, d.aantal]));

  const cellen: React.ReactNode[] = [];
  const maanden: { kolom: number; naam: string }[] = [];
  for (let w = 0; w < weken; w++) {
    for (let d = 0; d < 7; d++) {
      const t = eerste + (w * 7 + d) * DAG_MS;
      const dag = iso(t);
      if (t < start || t > einde) { cellen.push(<div key={dag} />); continue; }
      const n = aantallen.get(dag) ?? 0;
      if (new Date(t).getUTCDate() === 1 || (w === 0 && t === start)) maanden.push({ kolom: w, naam: MAANDEN[new Date(t).getUTCMonth()] });
      cellen.push(
        <div
          key={dag} title={`${lang(dag)}: ${n === 0 ? "geen ingrepen" : n === 1 ? "1 ingreep" : `${n} ingrepen`}`}
          className={`aspect-square rounded-[3px] ${t === einde ? "ring-2 ring-accent ring-offset-1" : ""}`}
          style={{ backgroundColor: TRAPPEN[trap(n)] }}
        />,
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
        </div>
        <div className="text-sm tabular-nums text-muted">
          Gemiddeld aantal ingrepen per week: <span className="font-medium text-ink underline decoration-accent decoration-2 underline-offset-4">{Math.round(gemiddeld)}</span>
        </div>
      </div>

      <div className="mt-4 overflow-x-auto pb-1">
        <div className="flex gap-2" style={{ minWidth: weken * 15 + 24 }} role="img" aria-label={`${data.totaal} ingrepen dit jaar, per dag`}>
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
    </section>
  );
}
