import { useEffect, useState } from "react";
import { ApiFout, haalOntslagen } from "./api";
import { datum } from "./Ingrepen";
import { Kader } from "./Kader";
import { SELECT } from "./velden";
import type { OntslagenAntwoord } from "./types";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";
// Smalle kolommen krijgen enkel de breedte van hun inhoud (w-px + nowrap); de rest van de breedte gaat naar de kolom Ingrepen.
const KOP = "w-px whitespace-nowrap px-3 py-2 font-medium";

// Rapport: rugopnames (gehospitaliseerd) die nog een ontslagformulier nodig hebben, zoals de Retool-tabel "Open dossiers (spine)".
// Met "Ook afgewerkte tonen" ook de opnames met een bewaard ontslag, om het achteraf te corrigeren.
export function Ontslagen() {
  // Vanuit de melding op de planning: ?arts=<e-mail> of ?arts=alle.
  const [arts, setArts] = useState(() => new URLSearchParams(window.location.search).get("arts") ?? "");
  const [afgewerkt, setAfgewerkt] = useState(false);
  const [data, setData] = useState<OntslagenAntwoord | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [poging, setPoging] = useState(0);

  useEffect(() => {
    setFout(null);
    setData(null);
    haalOntslagen(arts, afgewerkt)
      .then(setData)
      .catch((e) => setFout(e instanceof ApiFout ? e.message : "Er ging iets mis. Probeer het opnieuw."));
  }, [arts, afgewerkt, poging]);

  return (
    <Kader breed>
      <h1 className="text-2xl font-semibold tracking-tight text-primary">Ontslag rug</h1>
      <p className="mt-2 text-sm text-muted">Gehospitaliseerde rugingrepen sinds 1 maart 2026 zonder ontslagformulier, per opname. Nieuwste eerst.</p>

      <div className="mt-6 flex flex-wrap items-end gap-6">
        <div className="w-64">
          <label htmlFor="o-arts" className="text-sm font-medium text-primary">Arts</label>
          <select id="o-arts" value={arts || data?.eigen_arts || "alle"} onChange={(e) => setArts(e.target.value)} className={`mt-1 ${SELECT}`}>
            <option value="alle">Alle artsen</option>
            {data?.artsen.map((a) => <option key={a.email} value={a.email}>{a.naam}</option>)}
          </select>
        </div>
        <label className="flex cursor-pointer items-center gap-2 pb-2 text-sm">
          <input type="checkbox" checked={afgewerkt} onChange={(e) => setAfgewerkt(e.target.checked)} className={`h-4 w-4 accent-[var(--color-primary)] ${FOCUS}`} />
          Ook afgewerkte tonen
        </label>
      </div>

      <div className="mt-6" aria-live="polite">
        {fout ? (
          <p role="alert" className="text-sm text-red-700">{fout}{" "}
            <button type="button" onClick={() => setPoging((p) => p + 1)} className={`underline ${FOCUS}`}>Opnieuw proberen</button>
          </p>
        ) : !data ? (
          <p className="text-sm text-muted">Laden…</p>
        ) : data.opnames.length === 0 ? (
          <p className="text-sm text-muted">{afgewerkt ? "Geen rugopnames gevonden." : "Geen open dossiers: alle ontslagen zijn ingevuld."}</p>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-line bg-white">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th className={KOP}>Opname</th>
                  <th className={KOP}>Patiënt</th>
                  <th className={KOP}>1ste ingreep</th>
                  <th className={KOP}>Arts</th>
                  <th className="px-3 py-2 font-medium">Ingrepen</th>
                  <th className="w-px px-3 py-2"><span className="sr-only">Openen</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.opnames.map((o) => (
                  <tr key={o.opname_id} className="align-top">
                    <td className="whitespace-nowrap px-3 py-2.5 tabular-nums text-muted">{o.opname_id}</td>
                    <td className="px-3 py-2.5 tabular-nums">
                      {/* Elk op een eigen regel: zo breekt de geboortedatum nooit middenin af. Geslacht mag afbreken ("onbepaald geslacht"). */}
                      <span className="block whitespace-nowrap text-ink">{o.patient_id}</span>
                      {o.geboortedatum && <span className="block whitespace-nowrap text-muted">{datum(o.geboortedatum)}</span>}
                      {o.geslacht && <span className="block text-muted">{o.geslacht}</span>}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2.5 tabular-nums">{datum(o.eerste_ingreep)}</td>
                    <td className="whitespace-nowrap px-3 py-2.5">
                      {/* Assistent zachter onder de arts, zoals geslacht en geboortedatum onder het patiëntnummer. */}
                      <span className="block text-ink">{o.arts}</span>
                      {o.assistent && <span className="block text-muted">{o.assistent}</span>}
                    </td>
                    <td className="min-w-64 px-3 py-2.5">
                      {o.ingrepen.map((i) => (
                        <div key={i.ingreep_id}>
                          <span className="tabular-nums text-muted">{datum(i.datum)}</span>{" "}
                          {i.procedures.length ? i.procedures.join(", ") : <span className="text-muted">–</span>}
                        </div>
                      ))}
                    </td>
                    <td className="px-3 py-2.5 text-right">
                      {/* Open: knop "Ontslag". Afgewerkt: de ontslagdatum zelf is de knop om het ontslag aan te passen. */}
                      <a href={`/ontslag/${encodeURIComponent(o.opname_id)}`}
                        aria-label={o.ontslag_datum ? `Ontslag van ${datum(o.ontslag_datum)} aanpassen` : undefined}
                        className={`inline-block whitespace-nowrap rounded-lg px-3 py-1.5 text-sm font-medium ${o.ontslag_datum ? "text-primary ring-1 ring-line hover:bg-surface" : "bg-primary text-white hover:opacity-90"} ${FOCUS}`}>
                        {o.ontslag_datum ? (
                          <span className="inline-flex items-center gap-1.5 tabular-nums">
                            <svg viewBox="0 0 16 16" aria-hidden className="h-4 w-4 text-green-600" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                              <path d="M3 8.5l3.2 3L13 4.5" />
                            </svg>
                            Ontslag {datum(o.ontslag_datum)}
                          </span>
                        ) : "Ontslag"}
                      </a>
                    </td>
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
