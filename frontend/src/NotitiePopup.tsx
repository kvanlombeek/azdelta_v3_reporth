import { useEffect, useRef, useState } from "react";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";

// Snelle notitie bij één gekozen procedure (aan één zijde): een klein tekstveld voor iets dat de arts snel kwijt wil, bv. voor de brief.
// Voorlopig enkel in het geheugen van de pagina; nog niet bewaard in de database.
export function NotitiePopup({ titel, begin, onBewaar, onSluit }: { titel: string; begin: string; onBewaar: (tekst: string) => void; onSluit: () => void }) {
  const [tekst, setTekst] = useState(begin);
  const veld = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    veld.current?.focus();
    const toets = (e: KeyboardEvent) => e.key === "Escape" && onSluit();
    document.addEventListener("keydown", toets);
    return () => document.removeEventListener("keydown", toets);
  }, [onSluit]);

  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/40 p-4" onMouseDown={(e) => e.target === e.currentTarget && onSluit()}>
      <div role="dialog" aria-modal="true" aria-labelledby="notitie-titel" className="w-full max-w-lg rounded-xl bg-white p-5 shadow-2xl ring-1 ring-black/5">
        <h2 id="notitie-titel" className="text-base font-semibold text-primary">Snelle notitie: {titel}</h2>
        <textarea
          ref={veld} value={tekst} onChange={(e) => setTekst(e.target.value)} rows={5} maxLength={2000}
          onKeyDown={(e) => (e.metaKey || e.ctrlKey) && e.key === "Enter" && onBewaar(tekst.trim())}
          placeholder="Typ hier snel iets, bv. een bijzonderheid tijdens de ingreep. Geen patiëntgegevens."
          className={`mt-3 block w-full rounded-lg border border-line bg-white px-3 py-2 text-sm ${FOCUS}`}
        />
        <div className="mt-4 flex flex-col gap-2 sm:flex-row-reverse">
          <button type="button" onClick={() => onBewaar(tekst.trim())} className={`rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white hover:opacity-90 ${FOCUS}`}>Bewaar notitie</button>
          <button type="button" onClick={onSluit} className={`rounded-lg px-4 py-2 text-sm font-medium text-primary ring-1 ring-line hover:bg-surface ${FOCUS}`}>Annuleren</button>
        </div>
      </div>
    </div>
  );
}
