import { useState } from "react";
import { IcoonVolgende, KNOP_ACCENT } from "./Icoon";
import { ANDERE, comorbTekst, datumNl, GEEN, PatientRijen, type Comorbiditeit } from "./PatientPopup";
import { INPUT, Uitklapknop } from "./velden";
import type { Opties, PatientGegevens } from "./types";

export function Waarschuwing() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className="mr-1.5 inline-block h-4 w-4 -translate-y-px align-middle" strokeLinejoin="round" strokeLinecap="round">
      <path d="M12 3.5 2.5 20h19L12 3.5Z" fill="#facc15" stroke="#a16207" strokeWidth="1.5" />
      <path d="M12 10v4.5M12 17.2v.1" stroke="#713f12" strokeWidth="2" fill="none" />
    </svg>
  );
}

type Props = {
  patientId: string;
  patient: PatientGegevens;
  opties: Opties["comorbiditeiten"];
  comorb: Comorbiditeit; // de bewaarde stand (op de patiënt)
  setComorb: (c: Comorbiditeit) => void;
  open: boolean;
  setOpen: (open: boolean) => void;
  verplicht: boolean; // gehospitaliseerd of Sciensano-procedure: eerst invullen
  sciensano: boolean; // de reden van `verplicht` is een Sciensano-procedure (voor de tekst)
  fout: boolean; // toon de melding "verplicht" in het rood
  volgende: string | null; // tekst van de knop; null = geen knop
  onVolgende: () => void;
};

/** Eerste kaart van de tarificatie: de patiëntgegevens ter controle en de comorbiditeiten (de enige wijzigbare gegevens).
 *  De keuze gaat naar het formulier bij "Volgende" en bij het dichtklappen en wordt bewaard met de ingreep. */
export function PatientKaart({ patientId, patient, opties, comorb, setComorb, open, setOpen, verplicht, sciensano, fout, volgende, onVolgende }: Props) {
  const [codes, setCodes] = useState<string[]>(comorb.codes);
  const [andere, setAndere] = useState(comorb.andere ?? "");
  const [melding, setMelding] = useState("");

  const ingevuld = comorb.codes.length > 0;
  const gewijzigd = codes.join("|") !== comorb.codes.join("|") || (codes.includes(ANDERE) && andere.trim() !== (comorb.andere ?? ""));

  const zet = (code: string, aan: boolean) => {
    setMelding("");
    const nieuw = !aan ? codes.filter((c) => c !== code) : code === GEEN ? [GEEN] : [...codes.filter((c) => c !== GEEN), code];
    setCodes(nieuw);
    // Zonder "Volgende"-stap (de kaart staat open omdat de comorbiditeit ontbreekt) gaat de keuze meteen naar het formulier.
    if (volgende === null && !nieuw.includes(ANDERE)) setComorb({ codes: nieuw, andere: null });
  };

  // true = in orde (overgenomen in het formulier of niets te doen); false = melding getoond, kaart blijft open.
  const neemOver = (): boolean => {
    if (codes.length === 0) {
      if (!gewijzigd && !verplicht) return true;
      setMelding("Kies minstens één optie.");
      return false;
    }
    if (codes.includes(ANDERE) && !andere.trim()) {
      setMelding("Vul de andere comorbiditeit in.");
      return false;
    }
    if (gewijzigd) setComorb({ codes, andere: codes.includes(ANDERE) ? andere.trim() : null });
    return true;
  };

  const toggle = () => {
    if (!open || neemOver()) setOpen(!open);
  };
  const ga = () => {
    if (neemOver()) onVolgende();
  };

  const tekst = comorbTekst(comorb, opties);
  // "Geen" bovenaan, "andere" onderaan, de rest in de volgorde van de lijst.
  const rang = (code: string) => (code === GEEN ? 0 : code === ANDERE ? 2 : 1);
  const gesorteerd = [...opties].sort((x, y) => rang(x.code) - rang(y.code));
  const toonFout = fout && !ingevuld;
  const waarschuwing = verplicht && !ingevuld; // enkel bij een gehospitaliseerde patiënt is het een waarschuwing
  const kort = [datumNl(patient.geboortedatum), patient.lengte ? `${patient.lengte} cm` : "", patient.gewicht ? `${patient.gewicht} kg` : "", patient.bmi != null ? `BMI ${patient.bmi}` : ""]
    .filter(Boolean).join(" · ");

  return (
    <section aria-labelledby="patient-kaart-titel" className="rounded-xl border border-line bg-white">
      <div className="flex items-start gap-3 p-5 sm:px-6">
        {!open && !waarschuwing && <span aria-hidden className="mt-0.5 flex h-6 w-6 flex-none items-center justify-center rounded-full bg-accent text-accent-ink">✓</span>}
        <div className="min-w-0 flex-1">
          <h2 id="patient-kaart-titel" className="text-lg font-semibold tracking-tight">1. Patiëntgegevens</h2>
          <p className={`mt-0.5 text-sm ${toonFout ? "font-medium text-red-600" : "text-muted"}`}>
            {waarschuwing && <Waarschuwing />}
            {open
              ? verplicht
                ? sciensano
                  ? "Deze ingreep gaat naar Sciensano: vul eerst de comorbiditeiten in."
                  : "Bij een gehospitaliseerde patiënt vul je eerst de comorbiditeiten in."
                : "Controleer de gegevens en vul de comorbiditeiten in."
              : ingevuld ? `Comorbiditeiten: ${tekst}` : waarschuwing ? "Comorbiditeiten nog niet ingevuld." : kort}
          </p>
        </div>
        <Uitklapknop open={open} onClick={toggle} label="patiëntgegevens" />
      </div>

      {open && (
        <div className="space-y-5 border-t border-line p-5 sm:p-6">
          <div className="grid gap-x-10 gap-y-6 sm:grid-cols-2">
            <PatientRijen patientId={patientId} patient={patient} />

            <fieldset aria-describedby={melding || toonFout ? "comorb-melding" : undefined} className="text-sm leading-5">
              <legend className="py-1 font-medium text-primary">
                Comorbiditeiten{verplicht && <span className="ml-1 text-red-600" aria-hidden>*</span>}
              </legend>
              <div className="text-ink">
                {gesorteerd.map((o) => (
                  <label key={o.code} className="flex items-center gap-2 py-1">
                    <input type="checkbox" checked={codes.includes(o.code)} onChange={(e) => zet(o.code, e.target.checked)} className="h-4 w-4 accent-primary" />
                    {o.label}
                  </label>
                ))}
              </div>
              {codes.includes(ANDERE) && (
                <input
                  type="text" value={andere} maxLength={200} aria-label="Andere comorbiditeit" placeholder="Welke andere comorbiditeit?"
                  onChange={(e) => { setAndere(e.target.value); setMelding(""); }}
                  className={`${INPUT} mt-3 max-w-sm`}
                />
              )}
              {(melding || toonFout) && (
                <p id="comorb-melding" role="alert" className="mt-2 text-red-600">
                  {melding || (sciensano ? "De comorbiditeit is verplicht bij een ingreep die naar Sciensano gaat." : "De comorbiditeit is verplicht bij een gehospitaliseerde patiënt.")}
                </p>
              )}
            </fieldset>
          </div>

          {open && (
            <div className="flex flex-wrap items-center gap-4">
              <button type="button" onClick={ga} className={KNOP_ACCENT}>
                {volgende ?? "Verder: algemene gegevens"}<IcoonVolgende />
              </button>
              <a href="/" className="text-sm text-muted hover:text-primary">Annuleren</a>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
