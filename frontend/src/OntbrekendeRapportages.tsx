import { useEffect, useState } from "react";
import { Annulatie } from "./Annulatie";
import { IcoonKopieer, IcoonVink } from "./Icoon";
import type { OntbrekendeIngreep } from "./types";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";
const MAANDEN = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"];

const kort = (iso: string) => `${Number(iso.slice(8, 10))} ${MAANDEN[Number(iso.slice(5, 7)) - 1]} ${iso.slice(0, 4)}`;

// Geplande ingrepen uit het verleden zonder rapportage: vergeten of geannuleerd. Popup, geopend via de link onder de weekplanning.
export function OntbrekendeRapportages({ rijen, onSluit, onKlaar }: { rijen: OntbrekendeIngreep[]; onSluit: () => void; onKlaar: () => void }) {
  const [gekopieerd, setGekopieerd] = useState<string | null>(null);

  useEffect(() => {
    const toets = (e: KeyboardEvent) => e.key === "Escape" && onSluit();
    document.addEventListener("keydown", toets);
    return () => document.removeEventListener("keydown", toets);
  }, [onSluit]);

  if (rijen.length === 0) return null;

  const kopieer = (id: string) =>
    navigator.clipboard.writeText(id).then(() => { setGekopieerd(id); setTimeout(() => setGekopieerd((g) => (g === id ? null : g)), 2000); }).catch(() => {});

  return (
    <div className="fixed inset-0 z-30 flex items-center justify-center bg-black/40 p-4" onMouseDown={(e) => e.target === e.currentTarget && onSluit()}>
      <div role="dialog" aria-modal="true" aria-labelledby="ontbrekend-titel" className="flex max-h-full w-full max-w-4xl flex-col rounded-xl bg-white shadow-2xl ring-1 ring-black/5">
        <div className="flex items-center gap-3 border-b border-line px-5 py-4">
          <h2 id="ontbrekend-titel" className="flex-1 text-lg font-semibold text-primary">
            Ontbrekende rapportages <span className="ml-1 rounded-full bg-accent px-2 py-0.5 text-xs font-semibold tabular-nums text-accent-ink">{rijen.length}</span>
          </h2>
          <button onClick={onSluit} aria-label="Sluiten" className={`rounded-md px-2 py-1 text-xl leading-none text-muted hover:bg-surface hover:text-primary ${FOCUS}`}>×</button>
        </div>
        <div className="overflow-y-auto">
          <p className="px-5 py-3 text-sm text-muted">
            Geplande ingrepen die nog niet zijn gerapporteerd; vermoedelijk vergeten of geannuleerd. Kopieer het patiënt-ID om de patiënt eerst in Hix op te zoeken en rapporteer daarna zoals gewoonlijk.
          </p>
          <ul className="divide-y divide-line border-t border-line">
            {rijen.map((r) => (
              <li key={`${r.patient_id}-${r.planning_hash}`} className="flex flex-col gap-1 px-4 py-3 sm:flex-row sm:flex-wrap sm:items-center sm:gap-4">
                <span className="w-28 flex-none text-sm tabular-nums text-muted">{kort(r.datum)}</span>
                <a
                  href={`/tarificatie/nieuw/${encodeURIComponent(r.patient_id)}/${r.planning_hash}`}
                  className={`min-w-0 flex-1 rounded-sm text-primary hover:underline ${FOCUS}`}
                >
                  {r.beschrijving || "Geen omschrijving"}
                </a>
                <span className="text-sm tabular-nums text-muted">{[r.geslacht, r.geboortedatum].filter(Boolean).join(" · ")}</span>
                <button
                  onClick={() => kopieer(r.patient_id)} title="Kopieer patiënt-ID" aria-label={`Kopieer patiënt-ID ${r.patient_id}`}
                  className={`inline-flex flex-none items-center gap-1.5 rounded-md px-1.5 py-1 text-sm tabular-nums text-muted hover:bg-surface hover:text-primary ${FOCUS}`}
                >
                  {gekopieerd === r.patient_id ? <IcoonVink /> : <IcoonKopieer />}
                  {r.patient_id}
                </button>
                <Annulatie patientId={r.patient_id} planningHash={r.planning_hash} beschrijving={r.beschrijving} onKlaar={onKlaar} />
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
