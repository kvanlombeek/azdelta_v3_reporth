import { useEffect, useRef, useState } from "react";
import { zoekRiziv } from "./api";
import { IcoonZoeken } from "./Icoon";
import type { RizivResultaat } from "./types";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";
const MIN_TEKENS = 2;

/** Popup om zelf een RIZIV-nummer op te zoeken (nummer of tekst). Het verblijf volgt uit de ingreep; de arts kiest het niet. */
export function RizivZoeken({ verblijf, aanwezig, onKies, onSluit }: {
  verblijf: string; // "ambulant" | "gehospitaliseerd"
  aanwezig: (code: string) => boolean; // staat de code al in de tarificatie?
  onKies: (r: RizivResultaat) => void;
  onSluit: () => void;
}) {
  const [q, setQ] = useState("");
  const [resultaten, setResultaten] = useState<RizivResultaat[] | null>(null);
  const [bezig, setBezig] = useState(false);
  const [fout, setFout] = useState(false);
  const [poging, setPoging] = useState(0);
  const terugNaar = useRef<Element | null>(null);
  const sluit = useRef(onSluit); // de nieuwste onSluit, zonder dat het effect hieronder opnieuw loopt
  sluit.current = onSluit;

  // Esc sluit; bij het sluiten gaat de focus terug naar de knop die de popup opende.
  useEffect(() => {
    terugNaar.current = document.activeElement;
    const op = (e: KeyboardEvent) => e.key === "Escape" && sluit.current();
    window.addEventListener("keydown", op);
    return () => {
      window.removeEventListener("keydown", op);
      if (terugNaar.current instanceof HTMLElement) terugNaar.current.focus();
    };
  }, []);

  // Zoeken na een korte pauze in het typen; een oudere vraag wordt afgebroken.
  useEffect(() => {
    const tekst = q.trim();
    setFout(false);
    if (tekst.length < MIN_TEKENS) { setResultaten(null); setBezig(false); return; }
    setBezig(true);
    const stop = new AbortController();
    const timer = setTimeout(() => {
      zoekRiziv(tekst, verblijf, stop.signal)
        .then((a) => { setResultaten(a.resultaten); setBezig(false); })
        .catch((e: unknown) => { if (!stop.signal.aborted) { console.warn(e); setFout(true); setBezig(false); } });
    }, 250);
    return () => { clearTimeout(timer); stop.abort(); };
  }, [q, verblijf, poging]);

  return (
    <div className="fixed inset-0 z-30 flex items-start justify-center bg-black/40 p-4 sm:items-center" onClick={onSluit}>
      <div role="dialog" aria-modal="true" aria-labelledby="riziv-titel"
        className="flex max-h-full w-full max-w-2xl flex-col rounded-xl bg-white shadow-2xl ring-1 ring-black/5" onClick={(e) => e.stopPropagation()}>
        <div className="p-5 pb-3 sm:px-6">
          <div className="flex items-start justify-between gap-4">
            <h2 id="riziv-titel" className="text-lg font-semibold text-primary">Manueel RIZIV-nummer toevoegen</h2>
            <button type="button" onClick={onSluit} aria-label="Sluiten" className={`rounded-md px-2 text-xl leading-none text-muted hover:text-primary ${FOCUS}`}>×</button>
          </div>
          <label htmlFor="riziv-zoek" className="mt-3 block text-sm font-semibold">Nummer of omschrijving</label>
          <div className="relative mt-1">
            <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted"><IcoonZoeken /></span>
            <input id="riziv-zoek" type="search" autoFocus autoComplete="off" spellCheck={false} value={q} onChange={(e) => setQ(e.target.value)}
              placeholder="bv. 469114 of radioscopie beeldversterker"
              className={`block w-full rounded-lg border border-line bg-white py-2 pl-10 pr-3 text-sm ${FOCUS}`} />
          </div>
          <p className="mt-1 text-xs text-muted">Resultaten voor {verblijf}. Een klik voegt de code toe aan de tarificatie.</p>
        </div>

        <div className="min-h-24 flex-1 overflow-y-auto border-t border-line" aria-live="polite">
          {fout && (
            <p role="alert" className="p-5 text-sm text-red-700">
              Zoeken is mislukt.{" "}
              <button type="button" onClick={() => setPoging((p) => p + 1)} className={`rounded font-medium text-primary underline ${FOCUS}`}>Opnieuw proberen</button>
            </p>
          )}
          {!fout && resultaten === null && <p className="p-5 text-sm text-muted">Typ minstens {MIN_TEKENS} tekens.</p>}
          {!fout && resultaten !== null && resultaten.length === 0 && !bezig && <p className="p-5 text-sm text-muted">Geen RIZIV-nummers gevonden.</p>}
          {!fout && resultaten !== null && resultaten.length > 0 && (
            <ul className={`divide-y divide-line ${bezig ? "opacity-60" : ""}`}>
              {resultaten.map((r) => {
                const erin = aanwezig(r.code);
                return (
                  <li key={r.code}>
                    <button type="button" disabled={erin} onClick={() => onKies(r)}
                      className={`flex w-full items-start gap-3 px-5 py-3 text-left text-sm hover:bg-surface disabled:cursor-default disabled:opacity-60 disabled:hover:bg-transparent sm:px-6 ${FOCUS}`}>
                      <span className="w-16 flex-none font-mono text-xs leading-5">{r.code}</span>
                      <span className="min-w-0 flex-1">
                        {r.label}
                        <span className="block text-xs text-muted">{[r.n_waarde, r.groep].filter(Boolean).join(" · ")}</span>
                      </span>
                      {erin && <span className="flex-none text-xs font-medium text-muted">✓ Toegevoegd</span>}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
