import { useEffect, useState, type ReactNode } from "react";
import type { Opties, PatientGegevens } from "./types";

const FOCUS = "focus:outline-none focus-visible:ring-4 focus-visible:ring-primary/30";
// SNOMED-codes in de keuzelijst CD_COMORB (zelfde als app/patienten.py).
export const GEEN = "260413007";
export const ANDERE = "74964007";

export type Comorbiditeit = PatientGegevens["comorbiditeit"];

export function datumNl(iso: string | null): string {
  return iso ? iso.split("-").reverse().join("/") : "";
}

/** De comorbiditeiten als tekst, bv. "hartlijden, andere: Roker". */
export function comorbTekst(c: Comorbiditeit, opties: Opties["comorbiditeiten"]): string {
  return c.codes
    .map((code) => {
      const label = opties.find((o) => o.code === code)?.label ?? code;
      return code === ANDERE && c.andere ? `${label}: ${c.andere}` : label;
    })
    .join(", ");
}

/** De patiëntgegevens als lijst: labels links in een vaste kolom, de waarde ernaast. `extra` is een laatste rij met eigen inhoud. */
export function PatientRijen({ patientId, patient, extra, zonderNummer }: { patientId: string; patient: PatientGegevens; extra?: { label: ReactNode; inhoud: ReactNode }; zonderNummer?: boolean }) {
  const rijen: [string, string][] = [
    ...(zonderNummer ? [] : [["Patiëntnummer", patientId] as [string, string]]),
    ["Geslacht", patient.geslacht ?? ""],
    ["Geboortedatum", datumNl(patient.geboortedatum)],
    ["Lengte", patient.lengte != null && patient.lengte !== "" ? `${patient.lengte} cm` : ""],
    ["Gewicht", patient.gewicht != null && patient.gewicht !== "" ? `${patient.gewicht} kg` : ""],
    ["BMI", patient.bmi != null ? String(patient.bmi) : ""],
    ["ASA-klasse", patient.asa_klasse ?? ""],
  ];
  return (
    <dl className="grid grid-cols-[8.5rem_1fr] gap-x-4 text-sm leading-5">
      {rijen.map(([naam, waarde]) => (
        <Rij key={naam} label={naam}>{waarde || "–"}</Rij>
      ))}
      {extra && <Rij label={extra.label}>{extra.inhoud}</Rij>}
    </dl>
  );
}

function Rij({ label, children }: { label: ReactNode; children: ReactNode }) {
  return (
    <>
      <dt className="py-1 font-medium text-primary">{label}</dt>
      <dd className="py-1 text-ink">{children}</dd>
    </>
  );
}

/** Patiëntnummer als link; een klik toont de patiëntgegevens in een popup. Wijzigen kan in de kaart "Patiëntgegevens". */
export function PatientLink({ patientId, patient, comorb, opties }: { patientId: string; patient: PatientGegevens; comorb: Comorbiditeit; opties: Opties["comorbiditeiten"] }) {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!open) return;
    const op = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", op);
    return () => window.removeEventListener("keydown", op);
  }, [open]);

  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className={`underline underline-offset-2 hover:text-primary ${FOCUS}`}>
        {patientId}
      </button>
      {open && (
        <div className="fixed inset-0 z-30 flex items-center justify-center bg-black/40 p-4" onClick={() => setOpen(false)}>
          <div role="dialog" aria-modal="true" aria-labelledby="patient-titel" className="max-h-full w-full max-w-md overflow-y-auto rounded-xl bg-white p-6 shadow-2xl ring-1 ring-black/5" onClick={(e) => e.stopPropagation()}>
            <h2 id="patient-titel" className="text-lg font-semibold text-primary">Patiëntgegevens</h2>
            <div className="mt-4">
              <PatientRijen patientId={patientId} patient={patient} extra={{ label: "Comorbiditeiten", inhoud: comorbTekst(comorb, opties) || "Nog niet ingevuld" }} />
            </div>
            <div className="mt-6 flex justify-end">
              <button type="button" autoFocus onClick={() => setOpen(false)} className={`rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white hover:opacity-90 ${FOCUS}`}>
                Sluiten
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
