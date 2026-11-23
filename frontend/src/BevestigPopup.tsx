import { useEffect } from "react";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";

// Een kleine bevestiging voor iets dat niet terug te draaien is (bv. gegevens die verloren gaan).
export function BevestigPopup({ titel, tekst, knop, onBevestig, onAnnuleer }: { titel: string; tekst: string; knop: string; onBevestig: () => void; onAnnuleer: () => void }) {
  useEffect(() => {
    const toets = (e: KeyboardEvent) => e.key === "Escape" && onAnnuleer();
    document.addEventListener("keydown", toets);
    return () => document.removeEventListener("keydown", toets);
  }, [onAnnuleer]);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onMouseDown={(e) => e.target === e.currentTarget && onAnnuleer()}>
      <div role="alertdialog" aria-modal="true" aria-labelledby="bevestig-titel" aria-describedby="bevestig-tekst" className="w-full max-w-md rounded-xl bg-white p-6 shadow-2xl ring-1 ring-black/5">
        <h2 id="bevestig-titel" className="text-lg font-semibold text-primary">{titel}</h2>
        <p id="bevestig-tekst" className="mt-3 text-sm text-primary">{tekst}</p>
        <div className="mt-6 flex flex-col gap-2 sm:flex-row-reverse">
          <button type="button" onClick={onBevestig} className={`rounded-lg bg-red-700 px-4 py-2 text-sm font-medium text-white hover:opacity-90 ${FOCUS}`}>{knop}</button>
          <button type="button" autoFocus onClick={onAnnuleer} className={`rounded-lg px-4 py-2 text-sm font-medium text-primary ring-1 ring-line hover:bg-surface ${FOCUS}`}>Annuleren</button>
        </div>
      </div>
    </div>
  );
}
