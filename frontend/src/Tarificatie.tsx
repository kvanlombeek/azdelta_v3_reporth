import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { berekenTarificatie } from "./api";
import { useCatalogus } from "./catalogus";
import type { Opgeslagen, RizivResultaat, Rij, Voorstel } from "./types";
import { procedureSelecties, type Gekozen } from "./zijden";
import { IcoonOpslaan, KNOP_ACCENT } from "./Icoon";
import { RizivZoeken } from "./RizivZoeken";
import { Uitklapknop } from "./velden";

const INFILTRATIE = { nc_main: "1021", label: "Infiltratie" }; // spiegel van procedures.INFILTRATIE_CODE/LABEL
const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";

export function Tarificatie({ gekozen, verblijf, regio, kop, opgeslagen, onOpslaan, markersKaart }: {
  gekozen: Gekozen[]; verblijf: string; regio: string; kop: string; // kop: lateraliteit bovenaan (SNOMED-code)
  opgeslagen?: Opgeslagen; // bestaande ingreep: zolang de procedures niet wijzigen, tonen we de opgeslagen codes
  onOpslaan: (rijen: Rij[]) => Promise<number>; // bewaart de ingreep en geeft het ingreep_id terug
  markersKaart: ReactNode; // stap 6, na de tarificatietabel en vóór de knop Ingreep opslaan (die ook de markers bewaart)
}) {
  const catalogus = useCatalogus();
  const [voorstel, setVoorstel] = useState<Voorstel | null>(null);
  const [fout, setFout] = useState(false);
  const [poging, setPoging] = useState(0);
  const [uit, setUit] = useState<Set<string>>(new Set()); // ids van voorgestelde regels die de arts verwijderde
  // Door de arts toegevoegd: code -> soort (en omschrijving en N-waarde als de code niet in de catalogus zit, bv. via "RIZIV-nummer zoeken").
  const [aan, setAan] = useState<Map<string, { soort: string; label?: string | null; n_waarde?: string | null }>>(new Map());
  const [zoekOpen, setZoekOpen] = useState(false);
  const [nieuweCode, setNieuweCode] = useState<string | null>(null); // kort gemarkeerde rij na toevoegen
  const [meerGips, setMeerGips] = useState(false);
  const [extraOpen, setExtraOpen] = useState(false); // gips/radioscopie: standaard ingeklapt, de voorinvulling is meestal in orde
  const [bezig, setBezig] = useState(false);
  const [opslagFout, setOpslagFout] = useState<string | null>(null);
  const v = verblijf.toLowerCase(); // "ambulant" | "gehospitaliseerd"

  // De server rekent het voorstel uit; hier blijven enkel de afwijkingen van de arts (uit/aan) bewaard.
  const verzoek = useMemo(() => JSON.stringify({
    ambulant_gehospitaliseerd: verblijf,
    procedures: procedureSelecties(gekozen, kop),
  }), [gekozen, verblijf, kop]);

  const beginVerzoek = useRef(verzoek);

  useEffect(() => {
    const stop = new AbortController();
    setFout(false);
    if (opgeslagen && verzoek === beginVerzoek.current) {
      // Niets gewijzigd: de opgeslagen codes zoals ze zijn, niet opnieuw berekend.
      setVoorstel({ rijen: opgeslagen.rijen, aangepast: [], weggelaten: [], ingreep_procedure_key: opgeslagen.procedure_key });
      return;
    }
    if (gekozen.length === 0) { setVoorstel({ rijen: [], aangepast: [], weggelaten: [], ingreep_procedure_key: null }); return; }
    berekenTarificatie(JSON.parse(verzoek), stop.signal)
      .then(setVoorstel)
      .catch((e: unknown) => { if (!stop.signal.aborted) { console.warn(e); setFout(true); } });
    return () => stop.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [verzoek, poging]);

  // Andere variant (A/H) betekent andere codes: aanpassingen van de arts gelden dan niet meer.
  useEffect(() => { setUit(new Set()); setAan(new Map()); }, [verblijf]);
  // Een nieuw voorstel (andere procedures of variant) klapt de container weer in.
  useEffect(() => { setExtraOpen(false); }, [verzoek]);

  if (fout) {
    return (
      <section className="rounded-xl border border-line bg-white p-6 text-sm" role="alert">
        <p className="text-muted">De codes konden niet berekend worden.</p>
        <button type="button" onClick={() => setPoging((p) => p + 1)} className={`mt-3 rounded-md font-medium text-primary underline ${FOCUS}`}>Opnieuw proberen</button>
      </section>
    );
  }
  if (!catalogus || !voorstel) {
    return <p className="rounded-xl border border-line bg-white p-6 text-sm text-muted">Codes berekenen…</p>;
  }

  const rijen: Rij[] = voorstel.rijen.filter((r) => !uit.has(r.id));
  for (const [code, a] of aan) {
    if (rijen.some((r) => r.code === code)) continue;
    const info = catalogus.nomenclatuur[code];
    const label = a.soort === "Infiltratie" ? (catalogus.infiltratie ?? INFILTRATIE).label : info?.label ?? a.label ?? null;
    rijen.push({ id: code, code, soort: a.soort, label, n_waarde: info?.n_waarde ?? a.n_waarde ?? null, procedure: null, zijde: null, straal: null });
  }
  const aanwezig = (code: string) => rijen.some((r) => r.code === code);

  const wissel = (code: string, soort: string) => {
    if (aanwezig(code)) {
      setUit(new Set(uit).add(code));
      const a = new Map(aan); a.delete(code); setAan(a);
    } else {
      const u = new Set(uit); u.delete(code); setUit(u);
      if (!voorstel.rijen.some((r) => r.code === code)) setAan(new Map(aan).set(code, { soort }));
    }
  };

  // Een zelf opgezochte code: erbij in de tabel (of weer terug als ze eerder verwijderd was) en kort markeren.
  const kies = (r: RizivResultaat) => {
    if (aanwezig(r.code)) return;
    const u = new Set(uit); u.delete(r.code); setUit(u);
    if (!voorstel.rijen.some((v2) => v2.code === r.code)) setAan(new Map(aan).set(r.code, { soort: "Extra", label: r.label, n_waarde: r.n_waarde }));
    setZoekOpen(false);
    setNieuweCode(r.code);
    setTimeout(() => setNieuweCode((c) => (c === r.code ? null : c)), 3000);
  };

  // Na het opslaan direct naar de AI-brief: de detailformulieren zijn al in de popups bij de procedures ingevuld.
  const bewaar = () => {
    setBezig(true);
    setOpslagFout(null);
    onOpslaan(rijen)
      .then((id) => window.location.assign(`/brief/${id}`))
      .catch((e: unknown) => {
        console.warn(e);
        setOpslagFout(e instanceof Error ? e.message : "Opslaan is mislukt.");
        setBezig(false);
      });
  };

  // De browser bewaart de catalogus een uur: een oud antwoord heeft dit veld nog niet. Dan dezelfde vaste waarden als de server (procedures.py).
  const infiltratie = catalogus.infiltratie ?? INFILTRATIE;
  const radioscopie = catalogus.radioscopie.filter((r) => r.verblijf === v);
  const gipsen = catalogus.gips.filter((g) => g.verblijf === v && g.domeinen.includes(regio));
  const zichtbareGips = meerGips ? gipsen : gipsen.filter((g) => !g.zeldzaam);
  const nogMeer = gipsen.filter((g) => g.zeldzaam).length;
  // Samenvatting uit alle aangevinkte codes, ook zeldzame gipsen die achter "Meer gipsen" zitten.
  const gekozenExtra = [
    ...radioscopie.filter((r) => aanwezig(r.nc_main)).map((r) => `${r.nc_main} ${r.label}`),
    ...gipsen.filter((g) => aanwezig(g.nc_main)).map((g) => `${g.nc_main} ${g.beschrijving}`),
    ...(aanwezig(infiltratie.nc_main) ? [infiltratie.label] : []),
  ];

  return (
    <>
      <section className="rounded-xl border border-line bg-white" aria-labelledby="extra-titel">
        <div className="flex items-start gap-3 p-5 sm:px-6">
          {!extraOpen && (
            <span aria-hidden className="mt-0.5 flex h-6 w-6 flex-none items-center justify-center rounded-full bg-accent text-accent-ink">✓</span>
          )}
          <div className="min-w-0 flex-1">
            <h2 id="extra-titel" className="text-lg font-semibold tracking-tight">4. Gips / radioscopie / infiltratie</h2>
            <p className="mt-0.5 text-sm text-muted">
              {extraOpen ? "Vink aan wat van toepassing is. De keuze komt in de tarificatie hieronder."
                : gekozenExtra.length ? gekozenExtra.join(" · ") : "Geen gips / radioscopie / infiltratie"}
            </p>
          </div>
          <Uitklapknop open={extraOpen} onClick={() => setExtraOpen(!extraOpen)} label="gips, radioscopie en infiltratie" />
        </div>
        <div className={`border-t border-line p-5 sm:p-6 ${extraOpen ? "" : "hidden"}`}>
          <div className="grid gap-6 sm:grid-cols-2">
            <fieldset>
              <legend className="text-sm font-semibold">Radioscopie</legend>
              <div className="mt-1">
                {radioscopie.map((r) => (
                  <label key={r.nc_main} className="flex cursor-pointer items-start gap-2 py-0.5 text-sm">
                    <input type="checkbox" checked={aanwezig(r.nc_main)} onChange={() => wissel(r.nc_main, "Radioscopie")}
                      className={`mt-0.5 h-4 w-4 flex-none accent-[var(--color-primary)] ${FOCUS}`} />
                    <span><span className="font-mono text-xs">{r.nc_main}</span> {r.label}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            <fieldset>
              <legend className="text-sm font-semibold">Gips {regio && <span className="font-normal text-muted">· {regio}</span>}</legend>
              <div className="mt-1">
                {zichtbareGips.map((g) => (
                  <label key={g.nc_main} className="flex cursor-pointer items-start gap-2 py-0.5 text-sm">
                    <input type="checkbox" checked={aanwezig(g.nc_main)} onChange={() => wissel(g.nc_main, "Gips")}
                      className={`mt-0.5 h-4 w-4 flex-none accent-[var(--color-primary)] ${FOCUS}`} />
                    <span><span className="font-mono text-xs">{g.nc_main}</span> {g.beschrijving}</span>
                  </label>
                ))}
                {zichtbareGips.length === 0 && <p className="text-sm text-muted">Geen gips voor deze regio.</p>}
                {nogMeer > 0 && (
                  <button type="button" onClick={() => setMeerGips(!meerGips)} className={`mt-1 rounded text-xs font-medium text-primary underline ${FOCUS}`}>
                    {meerGips ? "Minder tonen" : `Meer gipsen (${nogMeer})`}
                  </button>
                )}
              </div>
            </fieldset>
          </div>
          <fieldset className="mt-6">
            <legend className="text-sm font-semibold">Infiltratie</legend>
            <label className="mt-1 flex cursor-pointer items-start gap-2 py-0.5 text-sm">
              <input type="checkbox" checked={aanwezig(infiltratie.nc_main)} onChange={() => wissel(infiltratie.nc_main, "Infiltratie")}
                className={`mt-0.5 h-4 w-4 flex-none accent-[var(--color-primary)] ${FOCUS}`} />
              <span>{infiltratie.label} <span className="text-muted">(geen RIZIV-nummer, regel van het ziekenhuis)</span></span>
            </label>
          </fieldset>
        </div>
      </section>

      <section className="rounded-xl border border-line bg-white" aria-labelledby="tarificatie-titel">
        <div className="p-5 sm:px-6">
          <h2 id="tarificatie-titel" className="text-lg font-semibold tracking-tight">5. Tarificatie</h2>
          <p className="mt-0.5 text-sm text-muted">RIZIV-nummers {v}. Verwijder wat niet van toepassing is of voeg toe via de keuzes hierboven.</p>
        </div>

        <div className="space-y-6 border-t border-line p-5 sm:p-6">
          <div className="overflow-x-auto rounded-lg border border-line">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-3 py-2 font-medium">Nomenclatuur</th>
                  <th className="px-3 py-2 font-medium">N</th>
                  <th className="px-3 py-2 font-medium">Omschrijving</th>
                  <th className="px-3 py-2 font-medium">Lateraliteit</th>
                  <th className="w-10 px-3 py-2"><span className="sr-only">Verwijderen</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rijen.map((r) => (
                  <tr key={r.id} className={`align-top transition-colors duration-700 ${r.code === nieuweCode ? "bg-accent/20" : ""}`}>
                    <td className="px-3 py-2 font-mono text-xs">{r.code}</td>
                    <td className="whitespace-nowrap px-3 py-2 text-xs text-muted">{r.n_waarde ?? "—"}</td>
                    <td className="px-3 py-2">
                      {r.label ?? <span className="text-muted">Omschrijving niet gevonden</span>}
                      <span className="block text-xs text-muted">{r.procedure ?? r.soort}</span>
                    </td>
                    <td className="whitespace-nowrap px-3 py-2">{[r.zijde, r.straal && `straal ${r.straal}`].filter(Boolean).join(" · ")}</td>
                    <td className="px-3 py-2 text-right">
                      <button type="button" onClick={() => (r.procedure ? setUit(new Set(uit).add(r.id)) : wissel(r.code, r.soort))}
                        aria-label={`Verwijder ${r.code}`} className={`rounded-md px-2 text-lg leading-none text-muted hover:text-primary ${FOCUS}`}>×</button>
                    </td>
                  </tr>
                ))}
                {rijen.length === 0 && (
                  <tr><td colSpan={5} className="px-3 py-6 text-center text-muted">Geen codes. Kies een procedure, vink hierboven iets aan of voeg manueel een nummer toe.</td></tr>
                )}
                <tr>
                  <td colSpan={5} className="px-3 py-1.5 text-right">
                    <button type="button" onClick={() => setZoekOpen(true)}
                      className={`inline-flex items-center gap-1 rounded px-1.5 py-1 text-xs text-muted hover:text-primary ${FOCUS}`}>
                      <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden>
                        <path d="M6 1.5v9M1.5 6h9" />
                      </svg>
                      Voeg manueel een RIZIV-nummer toe
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          {(voorstel.aangepast.length > 0 || voorstel.weggelaten.length > 0) && (
            <div className="space-y-1 text-xs text-muted">
              {voorstel.aangepast.length > 0 && <p>Aangepast aan {v}: {voorstel.aangepast.join(", ")}.</p>}
              {voorstel.weggelaten.map((w) => <p key={w}>Weggelaten: {w}.</p>)}
            </div>
          )}
        </div>
      </section>

      {markersKaart}

      <div className="flex flex-wrap items-center gap-4">
        <button id="ingreep-opslaan" type="button" disabled={rijen.length === 0 || bezig} onClick={bewaar} className={KNOP_ACCENT}>
          <IcoonOpslaan />{bezig ? "Opslaan…" : "Ingreep opslaan"}
        </button>
        {opslagFout && <p role="alert" className="text-sm text-red-700">{opslagFout}</p>}
      </div>
      {zoekOpen && <RizivZoeken verblijf={v} aanwezig={aanwezig} onKies={kies} onSluit={() => setZoekOpen(false)} />}
    </>
  );
}
