import type { ReactNode } from "react";
import { Waarschuwing } from "./PatientKaart";
import { INPUT, Uitklapknop } from "./velden";
import type { Markers, Opties } from "./types";

export const GEEN_MARKERS: Markers = { revisie: false, infectie: false, infectie_types: [], infectie_tekst: "", amyloidose: false, markering: false, markering_tekst: "" };

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";
const CHECKBOX = `mt-0.5 h-4 w-4 flex-none accent-[var(--color-primary)] ${FOCUS}`;

/** Is er iets gekozen (of "Geen van bovenstaande"), en is wat gekozen is volledig? `null` = in orde. */
export function markersFout(m: Markers, geen: boolean): string | null {
  if (!geen && !m.revisie && !m.infectie && !m.amyloidose && !m.markering) return "Kies minstens één optie of 'Geen van bovenstaande'.";
  if (m.infectie && m.infectie_types.length === 0) return "Kies het type infectie.";
  return null;
}

export function markersTekst(m: Markers, geen: boolean): string {
  const lijst = [m.revisie && "Revisie", m.infectie && `Infectie (${m.infectie_types.join(", ")})`, m.amyloidose && "Amyloidose biopsie verricht", m.markering && "Algemene markering"].filter(Boolean);
  return lijst.length ? lijst.join(" · ") : geen ? "Geen van bovenstaande" : "";
}

function Keuze({ label, aan, onChange, disabled, children }: { label: string; aan: boolean; onChange: (aan: boolean) => void; disabled?: boolean; children?: ReactNode }) {
  return (
    <label className={`flex items-start gap-2 py-1 text-sm ${disabled ? "text-muted" : "cursor-pointer"}`}>
      <input type="checkbox" checked={aan} disabled={disabled} onChange={(e) => onChange(e.target.checked)} className={CHECKBOX} />
      <span>{label}{children}</span>
    </label>
  );
}

/** Stap 6 van de tarificatie: kwalitatieve markers. Een niet-actief veld heeft nooit een waarde: infectie uit wist de types en de toelichting, markering uit wist het memo. */
export function KwalitatieveMarkers({ markers, setMarkers, geen, setGeen, infectieTypes, open, setOpen, fout }: {
  markers: Markers; setMarkers: (m: Markers) => void; geen: boolean; setGeen: (g: boolean) => void;
  infectieTypes: Opties["infectie_types"]; open: boolean; setOpen: (open: boolean) => void;
  fout: string | null; // melding na een mislukte poging om op te slaan
}) {
  const zet = (wijziging: Partial<Markers>) => { setMarkers({ ...markers, ...wijziging }); setGeen(false); };
  const iets = markers.revisie || markers.infectie || markers.amyloidose || markers.markering;
  const types = markers.infectie_types;
  const wisselType = (waarde: string, aan: boolean) => zet({ infectie_types: aan ? [...types, waarde] : types.filter((t) => t !== waarde) });
  const kinderen = (ouder: string) => infectieTypes.filter((t) => t.ouder === ouder);
  const huidigeFout = fout ?? (markers.infectie && types.length === 0 ? "Kies het type infectie." : null);
  const klaar = !markersFout(markers, geen);

  const typeKeuze = (t: Opties["infectie_types"][number]) => (
    <div key={t.waarde}>
      <Keuze label={t.waarde} aan={types.includes(t.waarde)} onChange={(aan) => wisselType(t.waarde, aan)} />
      {kinderen(t.waarde).length > 0 && <div className="ml-6">{kinderen(t.waarde).map(typeKeuze)}</div>}
    </div>
  );

  return (
    <section aria-labelledby="markers-titel" className="rounded-xl border border-line bg-white">
      <div className="flex items-start gap-3 p-5 sm:px-6">
        {!open && klaar && <span aria-hidden className="mt-0.5 flex h-6 w-6 flex-none items-center justify-center rounded-full bg-accent text-accent-ink">✓</span>}
        <div className="min-w-0 flex-1">
          <h2 id="markers-titel" className="text-lg font-semibold tracking-tight">6. Kwalitatieve markers</h2>
          <p className={`mt-0.5 text-sm ${fout ? "font-medium text-red-600" : "text-muted"}`}>
            {open ? <><Waarschuwing /><em>Zijn er aanvullende aandachtspunten?</em></> : klaar ? markersTekst(markers, geen) : <><Waarschuwing />Nog niet ingevuld.</>}
          </p>
        </div>
        <Uitklapknop open={open} onClick={() => setOpen(!open)} label="kwalitatieve markers" />
      </div>

      {open && (
        <div className="grid gap-x-10 gap-y-4 border-t border-line p-5 sm:grid-cols-2 sm:p-6">
          <fieldset>
            <legend className="sr-only">Aandachtspunten</legend>
            <Keuze label="Infectie" aan={markers.infectie} onChange={(aan) => zet(aan ? { infectie: true } : { infectie: false, infectie_types: [], infectie_tekst: "" })} />
            <Keuze label="Revisie" aan={markers.revisie} onChange={(aan) => zet({ revisie: aan })} />
            <Keuze label="Amyloidose biopsie verricht" aan={markers.amyloidose} onChange={(aan) => zet({ amyloidose: aan })} />
            <Keuze label="Algemene markering" aan={markers.markering} onChange={(aan) => zet(aan ? { markering: true } : { markering: false, markering_tekst: "" })} />
            {markers.markering && (
              <textarea
                value={markers.markering_tekst} maxLength={1000} rows={2} aria-label="Memo algemene markering" placeholder="Memo algemene markering"
                onChange={(e) => zet({ markering_tekst: e.target.value })} className={`${INPUT} mt-2`}
              />
            )}
            <div className="mt-4">
              <Keuze label="Geen van bovenstaande" aan={geen && !iets} disabled={iets} onChange={(aan) => setGeen(aan)} />
            </div>
          </fieldset>

          {markers.infectie && (
            <fieldset>
              <legend className="text-sm font-semibold">Type infectie <span className="text-red-600" aria-hidden>*</span></legend>
              <div className="mt-1">{infectieTypes.filter((t) => !t.ouder).map(typeKeuze)}</div>
              <label htmlFor="infectie-tekst" className="mt-3 block text-sm font-semibold">Extra informatie infectie</label>
              <input id="infectie-tekst" type="text" value={markers.infectie_tekst} maxLength={500} onChange={(e) => zet({ infectie_tekst: e.target.value })} className={`${INPUT} mt-1`} />
            </fieldset>
          )}

          {huidigeFout && <p role="alert" className="text-sm text-red-600 sm:col-span-2">{huidigeFout}</p>}
        </div>
      )}
    </section>
  );
}
