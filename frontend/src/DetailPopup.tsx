import { useEffect, useState } from "react";
import { ApiFout, haalDetailformulierVoor, haalGeneriekFormulierVoor } from "./api";
import { DetailFormulierInhoud } from "./Detailformulier";
import { GeneriekFormulier } from "./GeneriekFormulier";
import { FORMULIEREN } from "./formulieren";
import { GENERIEK } from "./formulieren/generiek";
import { vandaag } from "./formulieren/hulp";
import type { Antwoord } from "./formulieren/types";
import type { GenAntwoord } from "./formulieren/generiek";
import type { Details } from "./zijden";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";


type Toestand = { soort: "laden" } | { soort: "fout"; bericht: string } | { soort: "vast"; data: Antwoord } | { soort: "generiek"; data: GenAntwoord };

// Het detailformulier van één gekozen procedure (aan één zijde) in een popup. De ingreep bestaat nog niet: "Klaar" geeft de ingevulde
// waarden terug aan de tarificatiepagina (voorlopig enkel in het geheugen, nog niet in de database).
export function DetailPopup({ titel, procedureKey, procedureNaam, formulier, revisie, begin, gedeeld, onKlaar, onSluit }: {
  titel: string; procedureKey: string; procedureNaam: string | null; formulier: string; revisie: boolean;
  begin: Details | undefined;
  gedeeld?: Record<string, string | string[]>; // voorstellen uit de andere formulieren van deze ingreep
  onKlaar: (details: Details) => void; onSluit: () => void;
}) {
  const [toestand, setToestand] = useState<Toestand>({ soort: "laden" });
  const [poging, setPoging] = useState(0);

  useEffect(() => {
    let geannuleerd = false;
    setToestand({ soort: "laden" });
    const klaar = (t: Toestand) => !geannuleerd && setToestand(t);
    const fout = (e: unknown) => klaar({ soort: "fout", bericht: e instanceof ApiFout ? e.message : "Er ging iets mis." });
    if (formulier === GENERIEK) {
      haalGeneriekFormulierVoor(procedureKey).then((data) => klaar({ soort: "generiek", data: { ...data, details: begin ?? {} } })).catch(fout);
    } else {
      haalDetailformulierVoor(formulier, procedureKey)
        .then((data) => klaar({
          soort: "vast",
          data: {
            ...data,
            ingreep: { ingreep_id: 0, patient_id: "", datum: vandaag(), arts: null, revisie },
            procedures: [{ procedure_key: procedureKey, naam: procedureNaam }],
            details: begin ?? {},
          },
        }))
        .catch(fout);
    }
    return () => { geannuleerd = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [formulier, procedureKey, poging]);

  useEffect(() => {
    const toets = (e: KeyboardEvent) => e.key === "Escape" && onSluit();
    document.addEventListener("keydown", toets);
    return () => document.removeEventListener("keydown", toets);
  }, [onSluit]);

  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/40 p-3 sm:p-6" onMouseDown={(e) => e.target === e.currentTarget && onSluit()}>
      <div role="dialog" aria-modal="true" aria-labelledby="details-titel" className="flex h-[88vh] w-full max-w-5xl flex-col overflow-hidden rounded-xl bg-white shadow-2xl ring-1 ring-black/5">
        <div className="flex flex-none items-start justify-between gap-4 border-b border-line px-4 py-4 sm:px-6">
          <div>
            <h2 id="details-titel" className="text-lg font-semibold text-primary">Details: {titel}</h2>
            <p className="mt-0.5 text-xs text-muted">Dit is een tussenstap: de ingreep is pas opgeslagen na "Ingreep opslaan" onderaan de tarificatie. Je kan dit formulier ook overslaan.</p>
          </div>
          <button type="button" onClick={onSluit} aria-label="Sluiten" className={`rounded-md px-2 text-2xl leading-none text-muted hover:text-primary ${FOCUS}`}>×</button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-4 pt-4 sm:px-6">
          {toestand.soort === "laden" && <p className="py-16 text-center text-sm text-muted">Detailformulier laden…</p>}
          {toestand.soort === "fout" && (
            <div className="py-10 text-center">
              <p className="text-sm text-muted">{toestand.bericht}</p>
              <button type="button" onClick={() => setPoging((p) => p + 1)} className={`mt-4 rounded-lg px-4 py-2 text-sm font-medium text-primary ring-1 ring-line hover:bg-surface ${FOCUS}`}>Opnieuw proberen</button>
            </div>
          )}
          {toestand.soort === "vast" && FORMULIEREN[formulier] && <DetailFormulierInhoud config={FORMULIEREN[formulier]} data={toestand.data} popup={{ onKlaar, gedeeld }} />}
          {toestand.soort === "generiek" && <GeneriekFormulier data={toestand.data} popup={{ onKlaar, gedeeld }} />}
        </div>
      </div>
    </div>
  );
}
