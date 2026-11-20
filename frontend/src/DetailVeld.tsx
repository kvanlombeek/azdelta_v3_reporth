import type { ReactNode } from "react";
import { isLeeg } from "./formulieren/hulp";
import type { Keuze, Soort, VeldStatus, Waarde } from "./formulieren/types";
import { INPUT, SELECT, Keuzerondjes, randOpties, sorteerOpties } from "./velden";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";

export function DetailVeld({ code, soort, rijen, vast, label, waarde, status, opties, aangeraakt, voorgesteld, onChange }: {
  code: string; soort: Soort; rijen?: number; vast?: boolean; /* behoud de volgorde van `opties` */ label: string; waarde: Waarde | undefined; status?: VeldStatus;
  opties: Keuze[]; aangeraakt: boolean; voorgesteld?: "arts" | "groep"; onChange: (w: Waarde) => void;
}) {
  const uit = status?.disabled ?? false;
  const verplicht = status?.verplicht ?? false;
  const fout = status?.fout ?? (verplicht && aangeraakt && isLeeg(waarde) ? "Verplicht." : undefined);
  const lijst = opties.filter((o): o is { label: string | null; waarde: string } => o.waarde != null).map((o) => ({ waarde: o.waarde, label: o.label ?? o.waarde }));
  const tekst = typeof waarde === "string" ? waarde : "";
  const gekozen = Array.isArray(waarde) ? waarde : [];
  const id = `veld-${code}`;

  let veld: ReactNode;
  if (soort === "radio") {
    veld = <Keuzerondjes legende={label} verplicht={verplicht} naam={id} rustig vast={vast} opties={lijst} waarde={tekst || null} onChange={onChange} fout={fout} />;
  } else if (soort === "check") {
    veld = (
      <fieldset>
        <legend className="text-sm font-medium">{label}{verplicht && <span className="text-red-600" aria-hidden> *</span>}</legend>
        <div className="mt-1 grid">
          {(vast ? lijst : randOpties(lijst)).map((o) => (
            <label key={o.waarde} className="flex cursor-pointer items-center gap-2 py-0.5 text-[13px] text-muted">
              <input type="checkbox" checked={gekozen.includes(o.waarde)} className={`h-4 w-4 accent-[var(--color-primary)] ${FOCUS}`}
                onChange={(e) => onChange(e.target.checked ? [...gekozen, o.waarde] : gekozen.filter((v) => v !== o.waarde))} />
              {o.label}
            </label>
          ))}
        </div>
        {fout && <p role="alert" className="mt-1 text-xs text-red-600">{fout}</p>}
      </fieldset>
    );
  } else {
    const label_ = <label htmlFor={id} className="block text-sm font-medium">{label}{verplicht && <span className="text-red-600" aria-hidden> *</span>}</label>;
    veld = (
      <div>
        {label_}
        {soort === "select" ? (
          <select id={id} value={tekst} onChange={(e) => onChange(e.target.value)} aria-invalid={!!fout} className={`mt-1 ${SELECT}`}>
            <option value="">–</option>
            {tekst && !lijst.some((o) => o.waarde === tekst) && <option value={tekst}>{tekst}</option>}
            {(vast ? lijst : sorteerOpties(lijst)).map((o) => <option key={o.waarde} value={o.waarde}>{o.label}</option>)}
          </select>
        ) : soort === "vrij" ? (
          <textarea id={id} autoComplete="off" rows={rijen ?? 2} value={tekst} onChange={(e) => onChange(e.target.value)} className={`mt-1 ${INPUT}`} />
        ) : (
          <input id={id} autoComplete="off" type={soort === "datum" ? "date" : soort === "getal" ? "number" : "text"} value={soort === "datum" ? tekst.slice(0, 10) : tekst} onChange={(e) => onChange(e.target.value)} aria-invalid={!!fout} className={`mt-1 ${INPUT}`} />
        )}
        {fout && <p role="alert" className="mt-1 text-xs text-red-600">{fout}</p>}
      </div>
    );
  }
  return (
    <fieldset disabled={uit} className={`min-w-0 border-0 p-0 ${uit ? "opacity-50" : ""}`}>
      {veld}
      {voorgesteld && !uit && <p className="mt-1 text-xs text-muted">Voorgesteld op basis van {voorgesteld === "arts" ? "je eerdere ingrepen" : "de groep"}.</p>}
    </fieldset>
  );
}
