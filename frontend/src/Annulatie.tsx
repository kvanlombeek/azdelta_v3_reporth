import { useEffect, useState } from "react";
import { annuleerPlanning, ApiFout } from "./api";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";
export type AnnulatieReden = "niet_opgedaagd" | "geannuleerd" | "andere";
const REDENEN: { code: AnnulatieReden; tekst: string }[] = [
  { code: "niet_opgedaagd", tekst: "Patiënt niet opgedaagd" },
  { code: "geannuleerd", tekst: "Ingreep geannuleerd" },
  { code: "andere", tekst: "Andere reden" },
];

type Props = { patientId: string; planningHash: string; beschrijving: string | null; onKlaar: () => void };

// Knop "Annulatie" bij een geplande ingreep, met een bevestigingspopup (de arts geeft eerst een reden).
// De server leegt de planning en archiveert ze met reden en gebruiker; daarna laadt de planning opnieuw.
export function Annulatie({ patientId, planningHash, beschrijving, onKlaar }: Props) {
  const [open, setOpen] = useState(false);
  const [reden, setReden] = useState<AnnulatieReden | "">("");
  const [bezig, setBezig] = useState(false);
  const [fout, setFout] = useState<string | null>(null);

  const sluit = () => { setOpen(false); setReden(""); setFout(null); };
  const bevestig = () => {
    if (!reden || bezig) return;
    setBezig(true);
    setFout(null);
    annuleerPlanning(patientId, planningHash, reden)
      .then(onKlaar)
      .catch((e: unknown) => {
        setBezig(false);
        setFout(e instanceof ApiFout && e.status === 404 ? "Deze planning werd niet gevonden." : e instanceof ApiFout ? e.message : "Er ging iets mis.");
      });
  };

  // Escape sluit de popup (niet tijdens het opslaan).
  useEffect(() => {
    if (!open) return;
    const op = (e: KeyboardEvent) => { if (e.key === "Escape" && !bezig) sluit(); };
    window.addEventListener("keydown", op);
    return () => window.removeEventListener("keydown", op);
  }, [open, bezig]);

  return (
    <>
      <button
        onClick={() => setOpen((o) => !o)} aria-expanded={open}
        className={`flex-none rounded-md border border-primary px-2.5 py-1 text-sm font-medium text-primary hover:bg-primary hover:text-white ${FOCUS}`}
      >
        Annulatie
      </button>
      {open && (
        <div className="fixed inset-0 z-30 flex items-center justify-center bg-black/40 p-4" onClick={() => !bezig && sluit()}>
          <div
            role="dialog" aria-modal="true" aria-labelledby="annulatie-titel" onClick={(e) => e.stopPropagation()}
            className="max-h-full w-full max-w-md overflow-y-auto rounded-xl bg-white p-6 shadow-2xl ring-1 ring-black/5"
          >
            <h2 id="annulatie-titel" className="text-lg font-semibold text-primary">Planning annuleren?</h2>
            <p className="mt-2 text-sm">
              <span className="font-medium">{beschrijving || "Geen omschrijving"}</span>
              <span className="block text-muted">Patiënt {patientId}</span>
            </p>
            <p className="mt-2 text-sm text-muted">De ingreep verdwijnt uit de planning en uit de ontbrekende ingrepen.</p>
            <fieldset className="mt-4">
              <legend className="text-sm font-medium text-primary">Reden</legend>
              <div className="mt-2 flex flex-col gap-2">
                {REDENEN.map((r) => (
                  <label key={r.code} className="flex items-center gap-2 text-sm">
                    <input type="radio" name={`reden-${patientId}-${planningHash}`} checked={reden === r.code} onChange={() => setReden(r.code)} className="accent-primary" />
                    {r.tekst}
                  </label>
                ))}
              </div>
            </fieldset>
            {fout && <p role="alert" className="mt-3 text-sm text-red-700">{fout}</p>}
            <div className="mt-6 flex justify-end gap-3">
              <button type="button" onClick={sluit} disabled={bezig} className={`rounded-lg px-4 py-2 text-sm font-medium text-primary ring-1 ring-line hover:bg-surface disabled:opacity-40 ${FOCUS}`}>
                Terug
              </button>
              <button type="button" onClick={bevestig} disabled={!reden || bezig} className={`rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white hover:opacity-90 disabled:opacity-40 ${FOCUS}`}>
                {bezig ? "Bezig…" : "Annulatie bevestigen"}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
