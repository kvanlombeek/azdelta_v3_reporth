import { useEffect, useState } from "react";
import { ApiFout, haalBrievenOverzicht } from "./api";
import { Kader } from "./Kader";
import { INPUT, SELECT } from "./velden";
import type { BrievenOverzichtAntwoord, DiffSegment, OverzichtBrief } from "./types";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";

// De wijzigingen van de arts: toegevoegd = vet en rood, verwijderd = rood en doorgestreept. Gewone tekst, geen HTML.
function Wijzigingen({ segmenten, vet }: { segmenten: DiffSegment[]; vet: boolean }) {
  return (
    <div className="whitespace-pre-wrap text-sm leading-relaxed text-primary">
      {segmenten.map((s, i) =>
        s.soort === "gelijk" ? <span key={i}>{s.tekst}</span>
        : s.soort === "toegevoegd" ? <span key={i} className={`text-red-600 ${vet ? "text-base font-bold" : ""}`}>{s.tekst}</span>
        : <span key={i} className="text-red-600 line-through">{s.tekst}</span>
      )}
    </div>
  );
}

const SCHAKEL = `rounded-md px-2 py-1 text-xs font-medium text-primary ring-1 ring-line hover:bg-surface ${FOCUS}`;

// Ingeklapt: één rij met het belangrijkste. Uitgeklapt: de bijzaken, de links en de brief met de correcties.
function Rij({ brief, vet }: { brief: OverzichtBrief; vet: boolean }) {
  const id = brief.ingreep_id;
  const n = brief.aantal_correcties;
  return (
    <details className="group rounded-xl border border-line bg-white">
      <summary className={`grid cursor-pointer list-none grid-cols-[1.25rem_1fr_auto] items-center gap-x-4 gap-y-1 rounded-xl px-4 py-3 hover:bg-surface sm:grid-cols-[1.25rem_5rem_1fr_6rem_11rem_8rem] ${FOCUS}`}>
        <span aria-hidden="true" className="text-xs text-muted transition-transform group-open:rotate-90">▶</span>
        <span className="hidden font-medium tabular-nums text-primary sm:block">#{id}</span>
        <span className="min-w-0 truncate font-medium text-primary"><span className="sm:hidden">#{id} · </span>{brief.procedure_naam ?? brief.procedure_key ?? "–"}</span>
        <span className="hidden text-sm tabular-nums text-muted sm:block">{brief.datum ? brief.datum.split("-").reverse().join("/") : "–"}</span>
        <span className="hidden truncate text-sm text-muted sm:block">{brief.arts ?? brief.arts_email ?? "–"}</span>
        <span className={`justify-self-end rounded-full px-2.5 py-0.5 text-xs font-medium tabular-nums ${n ? "bg-red-50 text-red-700" : "bg-surface text-muted"}`}>
          {n === 0 ? "Geen correcties" : n === 1 ? "1 correctie" : `${n} correcties`}
        </span>
      </summary>
      <div className="border-t border-line px-4 py-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-muted">
            Patiënt {brief.patient_id ?? "–"} · Procedure key {brief.procedure_key ?? "–"} · {brief.domein ?? "–"} · User {brief.user ?? "–"} · {brief.type_ai_brief ?? "–"}
          </p>
          <div className="flex flex-wrap gap-1.5">
            <a href={`/tarificatie/ingreep/${id}`} className={SCHAKEL}>Tarificatie</a>
            {brief.detailformulier === "_3KnieTKP" && <a href={`/detailformulier/knie-tkp/${id}`} className={SCHAKEL}>Detailformulier</a>}
            <a href={`/brief/${id}`} className={SCHAKEL}>Brief</a>
          </div>
        </div>
        <div className="mt-4"><Wijzigingen segmenten={brief.diff} vet={vet} /></div>
      </div>
    </details>
  );
}

export function BrievenOverzicht() {
  const [filters, setFilters] = useState({ arts: "", procedure_key: "", domein: "" });
  const [sleutel, setSleutel] = useState(""); // procedure key pas na een korte pauze zoeken
  const [vet, setVet] = useState(true);
  const [data, setData] = useState<BrievenOverzichtAntwoord | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [poging, setPoging] = useState(0);
  const [gekopieerd, setGekopieerd] = useState(false);

  useEffect(() => {
    const t = setTimeout(() => setFilters((f) => ({ ...f, procedure_key: sleutel.trim() })), 300);
    return () => clearTimeout(t);
  }, [sleutel]);

  useEffect(() => {
    const ac = new AbortController();
    setFout(null);
    haalBrievenOverzicht(filters, ac.signal)
      .then(setData)
      .catch((e: unknown) => {
        if (!ac.signal.aborted) setFout(e instanceof ApiFout ? e.message : "Er ging iets mis.");
      });
    return () => ac.abort();
  }, [filters, poging]);

  const kopieer = () => {
    const tekst = (data?.brieven ?? []).map((b) => `Ingreep ${b.ingreep_id}\n\n${b.bewaarde_brief}`).join("\n\n----------\n\n");
    navigator.clipboard.writeText(tekst).then(() => {
      setGekopieerd(true);
      setTimeout(() => setGekopieerd(false), 2000);
    }).catch(() => {});
  };

  return (
    <Kader breed>
      <h1 className="text-2xl font-semibold tracking-tight text-primary">Overzicht alle recente AI-brieven</h1>
      <p className="mt-2 text-sm text-muted">
        Dit overzicht is louter informatief. Het toont welke aanpassingen de artsen aan de AI-brieven maakten, om deze te kunnen verbeteren.
        Toegevoegd: <span className="font-bold text-red-600">vet en rood</span>. Verwijderd: <span className="text-red-600 line-through">rood en doorgestreept</span>.
      </p>

      <div className="mt-6 grid gap-4 sm:grid-cols-3">
        <label className="text-sm font-medium text-primary">Filter op arts
          <select className={`${SELECT} mt-1`} value={filters.arts} onChange={(e) => setFilters({ ...filters, arts: e.target.value })}>
            <option value="">Alle artsen</option>
            {data?.artsen.map((a) => <option key={a.email} value={a.email}>{a.naam}</option>)}
          </select>
        </label>
        <label className="text-sm font-medium text-primary">Filter op procedure key
          <input className={`${INPUT} mt-1`} value={sleutel} onChange={(e) => setSleutel(e.target.value)} maxLength={40} inputMode="numeric" />
        </label>
        <label className="text-sm font-medium text-primary">Filter op domein
          <select className={`${SELECT} mt-1`} value={filters.domein} onChange={(e) => setFilters({ ...filters, domein: e.target.value })}>
            <option value="">Alle domeinen</option>
            {data?.domeinen.map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
        </label>
      </div>

      <div className="mt-4 flex flex-col items-end gap-2">
        <label className="flex items-center gap-2 text-sm text-primary">
          <input type="checkbox" checked={vet} onChange={(e) => setVet(e.target.checked)} /> Aanpassingen in het vet
        </label>
        <button type="button" onClick={kopieer} disabled={!data?.brieven.length}
          className={`rounded-lg px-4 py-2 text-sm font-medium text-primary ring-1 ring-line hover:bg-surface disabled:opacity-40 ${FOCUS}`}>
          {gekopieerd ? "Gekopieerd" : "Kopieer alle brieven"}
        </button>
      </div>

      <div className="mt-6 space-y-2" aria-live="polite">
        {fout ? (
          <p role="alert" className="text-sm text-red-700">{fout}{" "}
            <button type="button" onClick={() => setPoging((p) => p + 1)} className={`underline ${FOCUS}`}>Opnieuw proberen</button>
          </p>
        ) : !data ? (
          <p className="text-sm text-muted">Laden…</p>
        ) : data.brieven.length === 0 ? (
          <p className="text-sm text-muted">Geen brieven gevonden.</p>
        ) : (
          data.brieven.map((b) => <Rij key={b.ingreep_id} brief={b} vet={vet} />)
        )}
      </div>
      {data && data.brieven.length >= 50 && <p className="mt-4 text-xs text-muted">Enkel de 50 recentste brieven worden getoond.</p>}
    </Kader>
  );
}
