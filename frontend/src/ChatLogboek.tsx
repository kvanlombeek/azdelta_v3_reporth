import { useEffect, useState } from "react";
import { ApiFout, haalChatIndex, haalChatLogboek, indexeerBrieven } from "./api";
import { Kader } from "./Kader";
import { Markdown } from "./Markdown";
import { INPUT, SELECT } from "./velden";
import type { ChatIndex, ChatLogboekAntwoord, ChatLogRij } from "./types";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";
const KNOP = `rounded-lg px-3 py-1.5 text-xs font-medium text-primary ring-1 ring-line hover:bg-surface disabled:opacity-40 ${FOCUS}`;
const getal = (n: number) => n.toLocaleString("nl-BE");
const tijd = (iso: string) => new Date(iso).toLocaleString("nl-BE", { dateStyle: "short", timeStyle: "short", timeZone: "Europe/Brussels" });

function Rij({ rij, naam }: { rij: ChatLogRij; naam: string }) {
  return (
    <details className="group rounded-xl border border-line bg-white">
      <summary className={`grid cursor-pointer list-none grid-cols-[1.25rem_1fr_auto] items-center gap-x-3 rounded-xl px-4 py-3 hover:bg-surface sm:grid-cols-[1.25rem_8rem_10rem_1fr_auto] ${FOCUS}`}>
        <span aria-hidden="true" className="text-xs text-muted transition-transform group-open:rotate-90">▶</span>
        <span className="hidden text-xs tabular-nums text-muted sm:block">{tijd(rij.tijdstip)}</span>
        <span className="hidden truncate text-sm text-muted sm:block">{naam}</span>
        <span className="min-w-0 truncate text-sm font-medium text-primary">{rij.vraag}</span>
        <span className="flex gap-1.5 justify-self-end text-xs">
          {rij.fout && <span className="rounded-full bg-red-50 px-2 py-0.5 text-red-700">fout</span>}
          {rij.beoordeling === 1 && <span aria-label="Duim omhoog">👍</span>}
          {rij.beoordeling === -1 && <span aria-label="Duim omlaag">👎</span>}
          <span className="rounded-full bg-surface px-2 py-0.5 text-muted">{rij.gereedschappen?.length ?? 0} bronnen</span>
        </span>
      </summary>
      <div className="space-y-3 border-t border-line px-4 py-4">
        <p className="text-xs text-muted">
          {tijd(rij.tijdstip)} · {naam} ({rij.gebruiker_email}) · {rij.model ?? "–"} · {rij.duur_ms != null ? `${(rij.duur_ms / 1000).toFixed(1)} s` : "–"} · tokens {rij.tokens_in ?? "–"} in / {rij.tokens_uit ?? "–"} uit
          {rij.fout && <> · <span className="text-red-700">fout: {rij.fout}</span></>}
        </p>
        <div><p className="text-xs font-semibold text-muted">Vraag</p><p className="whitespace-pre-wrap text-sm text-primary">{rij.vraag}</p></div>
        <div><p className="text-xs font-semibold text-muted">Antwoord</p>{rij.antwoord ? <Markdown tekst={rij.antwoord} /> : <p className="text-sm text-muted">Geen antwoord.</p>}</div>
        {!!rij.gereedschappen?.length && (
          <div>
            <p className="text-xs font-semibold text-muted">Gebruikte gereedschappen</p>
            <ul className="mt-1 space-y-1 text-xs text-primary">{rij.gereedschappen.map((g, i) => (
              <li key={i}><strong>{g.naam}</strong>{g.aantal != null && <> · {g.aantal} ingrepen</>}{g.regels.length > 0 && <span className="text-muted"> · {g.regels.join(" · ")}</span>}</li>
            ))}</ul>
          </div>
        )}
      </div>
    </details>
  );
}

// Brieven doorzoekbaar maken (embeddings): in stappen van 200 tot er niets meer te doen is.
function Indexering() {
  const [index, setIndex] = useState<ChatIndex | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [bezig, setBezig] = useState(false);
  useEffect(() => { haalChatIndex().then(setIndex).catch((e) => setFout(e instanceof ApiFout ? e.message : "Status niet beschikbaar.")); }, []);
  const start = async () => {
    setBezig(true);
    setFout(null);
    try {
      for (;;) {
        const r = await indexeerBrieven();
        setIndex(r);
        if (r.te_doen === 0 || r.verwerkt === 0) { if (r.mislukt) setFout(`${r.mislukt} brieven mislukten; probeer opnieuw.`); break; }
      }
    } catch (e) { setFout(e instanceof ApiFout ? e.message : "Indexeren mislukt."); }
    setBezig(false);
  };
  return (
    <div className="rounded-xl border border-line bg-white p-4 text-sm">
      <p className="font-semibold text-primary">Brieven doorzoekbaar maken</p>
      {index ? <p className="mt-1 text-muted">{getal(index.geindexeerd)} van {getal(index.brieven)} brieven zijn doorzoekbaar op betekenis{index.te_doen > 0 && ` (${getal(index.te_doen)} te doen)`}. Model: {index.model}.</p> : !fout && <p className="mt-1 text-muted">Laden…</p>}
      {fout && <p role="alert" className="mt-1 text-red-700">{fout}</p>}
      {index && index.te_doen > 0 && <button type="button" onClick={start} disabled={bezig} className={`${KNOP} mt-2`}>{bezig ? "Bezig met indexeren…" : "Indexeer nu"}</button>}
    </div>
  );
}

export function ChatLogboek() {
  const [filters, setFilters] = useState({ gebruiker: "", van: "", tot: "", fouten: "", beoordeling: "", q: "", pagina: "1" });
  const [zoek, setZoek] = useState("");
  const [data, setData] = useState<ChatLogboekAntwoord | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [poging, setPoging] = useState(0);

  useEffect(() => {
    const t = setTimeout(() => setFilters((f) => (f.q === zoek.trim() ? f : { ...f, q: zoek.trim(), pagina: "1" })), 300);
    return () => clearTimeout(t);
  }, [zoek]);

  useEffect(() => {
    const ac = new AbortController();
    setFout(null);
    haalChatLogboek(filters, ac.signal).then(setData).catch((e: unknown) => { if (!ac.signal.aborted) setFout(e instanceof ApiFout ? e.message : "Er ging iets mis."); });
    return () => ac.abort();
  }, [filters, poging]);

  const wijzig = (w: Partial<typeof filters>) => setFilters((f) => ({ ...f, pagina: "1", ...w }));
  const s = data?.samenvatting;
  const pagina = Number(filters.pagina);
  const naamVan = (email: string) => data?.namen[email.toLowerCase()] ?? email;

  return (
    <Kader breed>
      <h1 className="text-2xl font-semibold tracking-tight text-primary">Chat-logboek</h1>
      <p className="mt-2 text-sm text-muted">Alle vragen aan de chat van de gekozen groep, met antwoord, gebruikte bronnen, duur en tokens. Enkel zichtbaar voor beheerders; bewaard 12 maanden.</p>

      <div className="mt-6"><Indexering /></div>

      <div className="mt-6 grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
        <label className="text-sm font-medium text-primary lg:col-span-2">Gebruiker
          <select className={`${SELECT} mt-1`} value={filters.gebruiker} onChange={(e) => wijzig({ gebruiker: e.target.value })}>
            <option value="">Alle gebruikers</option>
            {data?.gebruikers.map((g) => <option key={g.email} value={g.email}>{g.naam ?? g.email}</option>)}
          </select>
        </label>
        <label className="text-sm font-medium text-primary">Van<input type="date" className={`${INPUT} mt-1`} value={filters.van} onChange={(e) => wijzig({ van: e.target.value })} /></label>
        <label className="text-sm font-medium text-primary">Tot<input type="date" className={`${INPUT} mt-1`} value={filters.tot} onChange={(e) => wijzig({ tot: e.target.value })} /></label>
        <label className="text-sm font-medium text-primary">Beoordeling
          <select className={`${SELECT} mt-1`} value={filters.beoordeling} onChange={(e) => wijzig({ beoordeling: e.target.value })}>
            <option value="">Alle</option><option value="-1">👎 Slecht</option><option value="1">👍 Goed</option>
          </select>
        </label>
        <label className="flex items-end gap-2 pb-2 text-sm text-primary"><input type="checkbox" checked={filters.fouten === "true"} onChange={(e) => wijzig({ fouten: e.target.checked ? "true" : "" })} /> Enkel fouten</label>
        <label className="text-sm font-medium text-primary sm:col-span-3 lg:col-span-6">Zoek in vraag of antwoord
          <input className={`${INPUT} mt-1`} value={zoek} onChange={(e) => setZoek(e.target.value)} maxLength={100} />
        </label>
      </div>

      {s && (
        <dl className="mt-6 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4 lg:grid-cols-7">
          {([["Vragen", getal(s.vragen)], ["Gebruikers", getal(s.gebruikers)], ["Fouten", getal(s.fouten)], ["👍 / 👎", `${s.positief} / ${s.negatief}`],
            ["Tokens in", getal(s.tokens_in)], ["Tokens uit", getal(s.tokens_uit)], ["Gem. duur", `${(s.gemiddelde_duur_ms / 1000).toFixed(1)} s`]] as const).map(([k, v]) => (
            <div key={k} className="rounded-lg border border-line bg-white px-3 py-2"><dt className="text-xs text-muted">{k}</dt><dd className="font-semibold tabular-nums text-primary">{v}</dd></div>
          ))}
        </dl>
      )}

      <div className="mt-6 space-y-2" aria-live="polite">
        {fout ? (
          <p role="alert" className="text-sm text-red-700">{fout}{" "}<button type="button" onClick={() => setPoging((p) => p + 1)} className={`underline ${FOCUS}`}>Opnieuw proberen</button></p>
        ) : !data ? <p className="text-sm text-muted">Laden…</p>
        : data.rijen.length === 0 ? <p className="text-sm text-muted">Geen vragen gevonden.</p>
        : data.rijen.map((r) => <Rij key={r.id} rij={r} naam={naamVan(r.gebruiker_email)} />)}
      </div>

      {data && (pagina > 1 || data.rijen.length >= data.per_pagina) && (
        <div className="mt-4 flex items-center gap-3 text-sm">
          <button type="button" className={KNOP} disabled={pagina <= 1} onClick={() => setFilters({ ...filters, pagina: String(pagina - 1) })}>Vorige</button>
          <span className="text-muted">Pagina {pagina}</span>
          <button type="button" className={KNOP} disabled={data.rijen.length < data.per_pagina} onClick={() => setFilters({ ...filters, pagina: String(pagina + 1) })}>Volgende</button>
        </div>
      )}
    </Kader>
  );
}
