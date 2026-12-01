import { useEffect, useState } from "react";
import { ApiFout, haalGemarkeerdeIngrepen } from "./api";
import { datum, Stappen } from "./Ingrepen";
import { Kader } from "./Kader";
import { SELECT } from "./velden";
import type { GemarkeerdeIngreep, GemarkeerdeIngrepenAntwoord } from "./types";

// De laatst gekozen arts blijft onthouden in deze browser (enkel admins kiezen). Gaat als `onthouden` mee, niet als `arts`:
// zo valt de server voor een gewone arts terug op diens eigen ingrepen in plaats van 403.
const ARTS_SLEUTEL = "reporth_gemarkeerd_arts";
const onthoudenArts = (): string => {
  try { return localStorage.getItem(ARTS_SLEUTEL) ?? ""; } catch { return ""; }
};
const onthoudArts = (email: string) => {
  try { localStorage.setItem(ARTS_SLEUTEL, email); } catch { /* opslag geblokkeerd: dan geldt de standaard */ }
};

// Sorteren gebeurt in de browser (hoogstens 500 rijen). Gelijke datum: op ingreepnummer, in dezelfde richting.
type Kolom = "ingreep_id" | "datum";
type Sortering = { kolom: Kolom; oplopend: boolean };
const vergelijk = (a: GemarkeerdeIngreep, b: GemarkeerdeIngreep, { kolom, oplopend }: Sortering) => {
  const v = kolom === "datum" ? (a.datum ?? "").localeCompare(b.datum ?? "") || a.ingreep_id - b.ingreep_id : a.ingreep_id - b.ingreep_id;
  return oplopend ? v : -v;
};

function SorteerKop({ kolom, label, sortering, onSorteer }: { kolom: Kolom; label: string; sortering: Sortering; onSorteer: (k: Kolom) => void }) {
  const actief = sortering.kolom === kolom;
  return (
    <th className="px-3 py-2 font-medium" aria-sort={actief ? (sortering.oplopend ? "ascending" : "descending") : "none"}>
      <button type="button" onClick={() => onSorteer(kolom)} className={`inline-flex items-center gap-1 uppercase tracking-wide hover:text-primary ${actief ? "text-primary" : ""} ${FOCUS}`}>
        {label}<span aria-hidden="true" className={actief ? "" : "opacity-30"}>{actief && sortering.oplopend ? "↑" : "↓"}</span>
      </button>
    </th>
  );
}

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";

// Rapport: de ingrepen met een algemene markering en memo. Persoonlijk: een arts ziet enkel de eigen ingrepen;
// een admin kiest een arts van de groep (de server geeft de lijst enkel aan admins).
export function GemarkeerdeIngrepen() {
  const [arts, setArts] = useState("");
  const [data, setData] = useState<GemarkeerdeIngrepenAntwoord | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [poging, setPoging] = useState(0);
  const [sortering, setSortering] = useState<Sortering>({ kolom: "datum", oplopend: false });
  // Een andere kolom start aflopend (nieuwste of hoogste eerst); dezelfde kolom keert de richting om.
  const sorteer = (kolom: Kolom) => setSortering((s) => (s.kolom === kolom ? { kolom, oplopend: !s.oplopend } : { kolom, oplopend: false }));

  useEffect(() => {
    setFout(null);
    setData(null);
    haalGemarkeerdeIngrepen(arts, onthoudenArts())
      .then(setData)
      .catch((e) => setFout(e instanceof ApiFout ? e.message : "Er ging iets mis. Probeer het opnieuw."));
  }, [arts, poging]);

  return (
    <Kader breed>
      <h1 className="text-2xl font-semibold tracking-tight text-primary">Gemarkeerde ingrepen</h1>
      <p className="mt-2 text-sm text-muted">Je ingrepen met een markering, nieuwste eerst. Open de tarificatie of de brief via de knoppen rechts.</p>

      {data && data.artsen.length > 0 && (
        <div className="mt-6 max-w-xs">
          <label htmlFor="g-arts" className="text-sm font-medium text-primary">Arts</label>
          <select id="g-arts" value={data.arts_email} onChange={(e) => { onthoudArts(e.target.value); setArts(e.target.value); }} className={`mt-1 ${SELECT}`}>
            {data.artsen.map((a) => <option key={a.email} value={a.email}>{a.naam}</option>)}
          </select>
        </div>
      )}

      <div className="mt-6" aria-live="polite">
        {fout ? (
          <p role="alert" className="text-sm text-red-700">{fout}{" "}
            <button type="button" onClick={() => setPoging((p) => p + 1)} className={`underline ${FOCUS}`}>Opnieuw proberen</button>
          </p>
        ) : !data ? (
          <p className="text-sm text-muted">Laden…</p>
        ) : data.ingrepen.length === 0 ? (
          <p className="text-sm text-muted">Geen gemarkeerde ingrepen.</p>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-line bg-white">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
                <tr>
                  <SorteerKop kolom="ingreep_id" label="Ingreep" sortering={sortering} onSorteer={sorteer} />
                  <SorteerKop kolom="datum" label="Datum" sortering={sortering} onSorteer={sorteer} />
                  <th className="px-3 py-2 font-medium">Patiënt</th>
                  <th className="px-3 py-2 font-medium">Procedures</th>
                  <th className="px-3 py-2 font-medium">Markering</th>
                  <th className="px-3 py-2"><span className="sr-only">Openen</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {[...data.ingrepen].sort((a, b) => vergelijk(a, b, sortering)).map((i) => (
                  <tr key={i.ingreep_id} className="align-top">
                    <td className="whitespace-nowrap px-3 py-2.5 tabular-nums text-muted">{i.ingreep_id}</td>
                    <td className="whitespace-nowrap px-3 py-2.5 tabular-nums">{datum(i.datum)}</td>
                    <td className="whitespace-nowrap px-3 py-2.5 tabular-nums">
                      {/* Zoals in de planning: patiëntnummer, daaronder geslacht · geboortedatum (ISO) */}
                      <span className="block text-ink">{i.patient_id}</span>
                      <span className="block text-muted">{[i.geslacht, i.geboortedatum].filter(Boolean).join(" · ")}</span>
                    </td>
                    <td className="min-w-56 px-3 py-2.5">
                      {i.procedures.length === 0 ? <span className="text-muted">–</span> : i.procedures.map((p) => <div key={p}>{p}</div>)}
                    </td>
                    <td className="min-w-64 whitespace-pre-line px-3 py-2.5 text-primary">{i.markering_tekst}</td>
                    {/* Zelfde knoppen als in Ingrepen; zonder bewaarde brief geen briefknop. */}
                    <td className="px-3 py-2.5"><Stappen ingreep={i} enkelBestaandeBrief /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Kader>
  );
}
