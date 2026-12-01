import { useEffect, useState } from "react";
import { haalProcedures } from "./api";
import type { Procedure, ProcedureAntwoord } from "./types";
import { foutmelding, heeftDetails, heeftInhoud, nieuweKeuzes, type Gekozen, type Inhoud, type Zijde } from "./zijden";
import { Uitklapknop } from "./velden";
import { Straalkeuze, Zijdeselect } from "./Zijdekeuze";
import { IcoonFormulier, IcoonNotitie, IcoonVolgende, KNOP_ACCENT } from "./Icoon";
import { NotitiePopup } from "./NotitiePopup";
import { useCatalogus } from "./catalogus";
import { BevestigPopup } from "./BevestigPopup";
import { DetailPopup } from "./DetailPopup";
import { naarVolgendeStap } from "./volgendeStap";
import { heeftFormulier } from "./formulieren";
import { gedeeldeWaarden, samenvoegGedeeld } from "./formulieren/gedeeld";
import { GENERIEK } from "./formulieren/generiek";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";

// Het verblijf bepaalt welke RIZIV-nomenclatuurcode (en omschrijving) geldt: A = ambulant, H = gehospitaliseerd.
function Rizivregel({ p, verblijf }: { p: Procedure; verblijf: string }) {
  const h = verblijf === "Gehospitaliseerd";
  const nummer = h ? p.nc_main_h : p.nc_main_a;
  const label = h ? p.label_H : p.label_A;
  const n = h ? p.n_waarde_H : p.n_waarde_A;
  if (!nummer) return <span className="text-xs text-muted">Geen RIZIV-code {h ? "gehospitaliseerd" : "ambulant"}</span>;
  return (
    // Eén regel; wat niet past wordt afgekapt, de volledige omschrijving staat in de tooltip.
    <span className="block truncate text-xs text-muted" title={[nummer, n, label].filter(Boolean).join(" · ")}>
      <span className="font-mono">{h ? "H" : "A"}: {nummer}</span>
      {n && <> · {n}</>}
      {label && <> · {label}</>}
    </span>
  );
}

export function Procedures({ startzoek, gematcht, regio, verblijf, lateraliteit, gekozen, setGekozen, inhoud, setInhoud, nieuweIngreep, open, klaar, onVolgende, onToggle }: {
  startzoek: string | null; gematcht: Procedure[]; regio: string; verblijf: string; lateraliteit: string; // lateraliteit: SNOMED-code uit de kop
  gekozen: Gekozen[]; setGekozen: (p: Gekozen[]) => void;
  inhoud: Inhoud; setInhoud: (i: Inhoud) => void; // details en snelle notitie per rij
  nieuweIngreep: boolean; // een nieuwe ingreep: het formulier van een Sciensano-procedure (en enkele andere) is verplicht
  open: boolean; klaar: boolean; onVolgende: () => void; onToggle: () => void; // klaar: de arts ging al door naar de tarificatie
}) {
  // De omschrijving uit de planning is het startpunt; de arts kan ze aanpassen of wissen.
  const [q, setQ] = useState(startzoek ?? "");
  const [antwoord, setAntwoord] = useState<ProcedureAntwoord | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  const [sorteer, setSorteer] = useState<"fit" | "populariteit">("fit");
  const [toonFouten, setToonFouten] = useState(false); // na een poging om verder te gaan
  // Details en notitie per gekozen rij (procedure + zijde); ze staan in de tarificatiepagina en gaan mee met "Ingreep opslaan".
  const catalogus = useCatalogus();
  const [popup, setPopup] = useState<Gekozen | null>(null);
  const [notitieVan, setNotitieVan] = useState<Gekozen | null>(null);
  const [teWissen, setTeWissen] = useState<{ rijen: Gekozen[]; wis: () => void } | null>(null); // bevestiging: details of notitie gaan verloren
  const formulierVan = (g: Gekozen) => {
    const f = catalogus?.procedures.find((p) => p.procedure_key === g.procedure.procedure_key)?.detail_formulier;
    return heeftFormulier(f) ? f : null;
  };
  // Verplicht = Sciensano (knie, heup, rug) of een ander verplicht formulier (schouder, duim CMC, pols- en knie-artroscopie) en de ingreep is nieuw. Een bestaande ingreep mag zonder.
  const verplichtFormulier = (g: Gekozen) => nieuweIngreep && !!catalogus?.procedures.find((p) => p.procedure_key === g.procedure.procedure_key)?.detail_verplicht;
  const ontbreekt = (g: Gekozen) => verplichtFormulier(g) && !heeftDetails(inhoud[g.id], formulierVan(g));
  // Voorstellen voor het formulier van een rij: de gedeelde velden (anesthesie, postoperatief, …) die bij de andere rijen al ingevuld zijn.
  // Enkel voor een generiek formulier: de verplichte (Sciensano-)formulieren krijgen nooit voorstellen uit een ander formulier en blijven zoals ze zijn.
  const isSciensano = (g: Gekozen) => !!catalogus?.procedures.find((p) => p.procedure_key === g.procedure.procedure_key)?.comorbiditeit_verplicht;
  const gedeeldVoor = (g: Gekozen) => (isSciensano(g) || formulierVan(g) !== GENERIEK ? {} : samenvoegGedeeld(
    gekozen.filter((x) => x.id !== g.id && heeftDetails(inhoud[x.id], formulierVan(x))).map((x) => gedeeldeWaarden(formulierVan(x)!, inhoud[x.id].details ?? {})),
  ));
  const zijdeTekst = (g: Gekozen) => (g.zijde === "Links" || g.zijde === "Rechts" ? ` (${g.zijde.toLowerCase()})` : "");

  // Geen regiofilter bij zoeken (de voorstellen en de ranking beslissen); enkel de lijst "populairste" zonder zoekvraag volgt de regio.
  const domein = q.trim() ? "" : regio;

  // Zolang de zoektekst nog die van de planning is, staan de voorgestelde procedures (uit het verleden) bovenaan,
  // gevolgd door de zoekresultaten. Typt de arts iets anders, dan telt enkel nog het zoeken.
  const metPlanning = gematcht.length > 0 && q === (startzoek ?? "");
  const lijst = antwoord
    ? metPlanning
      ? [...gematcht, ...antwoord.resultaten.filter((p) => !gematcht.some((m) => m.procedure_key === p.procedure_key))].slice(0, Math.max(antwoord.resultaten.length, gematcht.length))
      : antwoord.resultaten
    : [];

  useEffect(() => {
    const controller = new AbortController();
    // Wachten tot de arts stopt met typen; een lege zoekvraag toont meteen de populairste.
    const timer = setTimeout(() => {
      setFout(null);
      haalProcedures(q.trim(), domein, regio, sorteer, controller.signal)
        .then(setAntwoord)
        .catch((e: unknown) => {
          if (e instanceof DOMException && e.name === "AbortError") return;
          setFout("Zoeken is mislukt. Probeer het opnieuw.");
        });
    }, q ? 300 : 0);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [q, domein, regio, sorteer]);

  const isGekozen = (p: Procedure) => gekozen.some((g) => g.procedure.procedure_key === p.procedure_key);
  const voegToe = (p: Procedure) => !isGekozen(p) && setGekozen([...gekozen, ...nieuweKeuzes(p, lateraliteit)]);
  // Verwijderen: heeft een rij een ingevuld formulier of een notitie, dan eerst vragen (die gaat verloren).
  const wis = (rijen: Gekozen[]) => {
    const ids = new Set(rijen.map((r) => r.id));
    setGekozen(gekozen.filter((g) => !ids.has(g.id)));
    setInhoud(Object.fromEntries(Object.entries(inhoud).filter(([id]) => !ids.has(id))));
  };
  const verwijderRijen = (rijen: Gekozen[]) => (rijen.some((g) => heeftInhoud(inhoud[g.id], formulierVan(g))) ? setTeWissen({ rijen, wis: () => wis(rijen) }) : wis(rijen));
  const verwijder = (p: Procedure) => verwijderRijen(gekozen.filter((g) => g.procedure.procedure_key === p.procedure_key)); // alle rijen van de procedure
  const verwijderRij = (g: Gekozen) => verwijderRijen([g]);
  const wijzig = (nieuw: Gekozen) => setGekozen(gekozen.map((g) => (g.id === nieuw.id ? nieuw : g)));
  const rijenVan = (g: Gekozen) => gekozen.filter((x) => x.procedure.procedure_key === g.procedure.procedure_key);
  const bezetBij = (g: Gekozen): Zijde[] => rijenVan(g).filter((x) => x.id !== g.id && x.zijde).map((x) => x.zijde as Zijde);
  const verder = () => {
    if (gekozen.some((g) => foutmelding(g, lateraliteit) || ontbreekt(g))) {
      setToonFouten(true);
      return;
    }
    onVolgende();
  };

  return (
    <section className="rounded-xl border border-line bg-white" aria-labelledby="procedures-titel">
      <div className="flex items-start gap-3 p-5 sm:px-6">
        {klaar && !open && (
          <span aria-hidden className="mt-0.5 flex h-6 w-6 flex-none items-center justify-center rounded-full bg-accent text-accent-ink">✓</span>
        )}
        <div className="min-w-0 flex-1">
          <h2 id="procedures-titel" className="text-lg font-semibold tracking-tight">3. Procedures + detailformulier</h2>
          {open ? (
            <p className="mt-0.5 text-sm text-muted">Kies één of meer uitgevoerde procedures en vul per procedure het detailformulier in.</p>
          ) : (
            // Ingeklapt: per rij de procedure en of het detailformulier ingevuld is, zodat de arts het makkelijk terugvindt.
            <ul className="mt-1 space-y-0.5 text-sm text-muted">
              {gekozen.map((g) => {
                const formulier = formulierVan(g);
                const ingevuld = !!formulier && heeftDetails(inhoud[g.id], formulier);
                return (
                  <li key={g.id} className="flex flex-wrap items-baseline gap-x-2">
                    <span>{g.procedure.procedure_name}{zijdeTekst(g)}</span>
                    {formulier && (
                      <button type="button" onClick={() => { onToggle(); setPopup(g); }}
                        className={`rounded text-xs font-medium underline ${ingevuld ? "text-primary" : ontbreekt(g) ? "text-red-600" : "text-primary"} ${FOCUS}`}>
                        {ingevuld ? "✓ Detailformulier openen" : "Detailformulier invullen"}
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
        {klaar && <Uitklapknop open={open} onClick={onToggle} label="procedures" />}
      </div>

      <div className={`space-y-5 border-t border-line p-5 sm:p-6 ${open ? "" : "hidden"}`}>
        <div>
          <label htmlFor="zoek" className="block text-sm font-semibold">Procedure zoeken</label>
          <input
            id="zoek" type="search" autoComplete="off" spellCheck={false} value={q} onChange={(e) => setQ(e.target.value)}
            placeholder="bv. voorste kruisband, carpale tunnel, 285250"
            className={`mt-1 block w-full rounded-lg border border-line bg-white px-3 py-2 text-sm ${FOCUS}`}
          />
          {startzoek && q === startzoek ? (
            <p className="mt-1 text-xs text-muted">
              Ingevuld vanuit de planning. Pas aan of{" "}
              <button type="button" onClick={() => setQ("")} className={`rounded font-medium text-primary underline ${FOCUS}`}>wis</button>{" "}
              om de populairste procedures te zien.
            </p>
          ) : (
            <p className="mt-1 text-xs text-muted">Zoek op omschrijving of RIZIV-code. Geen patiëntgegevens invoeren.</p>
          )}
        </div>

        <div aria-live="polite">
          {fout && <p role="alert" className="text-sm text-red-600">{fout}</p>}
          {antwoord?.waarschuwingen.map((w) => <p key={w} className="text-xs text-muted">{w}</p>)}
          {antwoord && !fout && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-medium uppercase tracking-wide text-muted">
                  {q.trim() ? `${lijst.length} van ${antwoord.totaal} resultaten` : `Populairste procedures${domein ? ` · ${domein}` : ""}`}
                </h3>
                {q.trim() && (
                  <div className="flex items-center gap-1 text-xs text-muted" role="group" aria-label="Sorteren">
                    Sorteer op:
                    {([["fit", "Beste match", "Hoe goed de procedure past bij je zoektekst"], ["populariteit", "Populariteit", "Hoe vaak de procedure al werd uitgevoerd"]] as const).map(([w, label, uitleg]) => (
                      <button
                        key={w} type="button" title={uitleg} aria-pressed={sorteer === w} onClick={() => setSorteer(w)}
                        className={`rounded-md px-2 py-0.5 hover:text-primary ${sorteer === w ? "bg-surface font-semibold text-primary ring-1 ring-line" : ""} ${FOCUS}`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                )}
              </div>
              {lijst.length === 0 ? (
                <p className="mt-2 text-sm text-muted">Geen procedures gevonden.</p>
              ) : (
                <ul className="mt-2 divide-y divide-line rounded-lg border border-line">
                  {lijst.map((p) => (
                    <li key={p.procedure_key} className="flex items-center gap-3 px-3 py-2.5 text-sm">
                      {/* De hele naam is de knop: een klik voegt de procedure toe (of verwijdert ze weer). */}
                      <button
                        type="button" aria-pressed={isGekozen(p)} onClick={() => (isGekozen(p) ? verwijder(p) : voegToe(p))}
                        className={`group flex min-w-0 flex-1 items-center gap-3 rounded-md text-left ${FOCUS}`}
                      >
                        <span
                          aria-hidden
                          className={`flex h-6 w-6 flex-none items-center justify-center rounded-full ${
                            isGekozen(p) ? "bg-accent text-accent-ink" : "text-muted ring-1 ring-line group-hover:text-primary group-hover:ring-primary"
                          }`}
                        >
                          <svg viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                            {isGekozen(p) ? <path d="M3 8.5l3.2 3L13 4.5" /> : <path d="M8 3v10M3 8h10" />}
                          </svg>
                        </span>
                        <span className="min-w-0 flex-1">
                          {p.procedure_name}
                          {!domein && p.domein && <span className="ml-2 text-xs text-muted">{p.domein}</span>}
                          <Rizivregel p={p} verblijf={verblijf} />
                        </span>
                      </button>
                      <span className="hidden flex-none text-right text-xs text-muted sm:block">
                        <span className="block font-mono" title="procedure_key">{p.procedure_key}</span>
                        {p.frequentie ? `${p.frequentie}× uitgevoerd` : "nog niet uitgevoerd"}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </div>

        {gekozen.length > 0 && (
          <div>
            <h3 className="text-sm font-semibold">Geselecteerd ({gekozen.length})</h3>
            <ul className="mt-2 divide-y divide-line rounded-lg border border-line">
              {gekozen.map((g) => (
                <li key={g.id} className="flex items-center gap-3 px-3 py-2 text-sm">
                  <Zijdeselect g={g} kop={lateraliteit} bezet={bezetBij(g)} toonFout={toonFouten} onChange={wijzig} />
                  <Straalkeuze g={g} toonFout={toonFouten} onChange={wijzig} />
                  <span className="min-w-0 flex-1">
                    {g.procedure.procedure_name}
                    <Rizivregel p={g.procedure} verblijf={verblijf} />
                  </span>
                  {(() => {
                    // Gewicht van de knoppen: stil zodra er iets ingevuld is; anders is het detailformulier de hoofdactie
                    // (bij een verplicht formulier is de snelle notitie niet nodig en verdwijnt ze), en zonder verplichting wegen beide even zwaar.
                    const formulier = formulierVan(g);
                    const heeftD = !!formulier && heeftDetails(inhoud[g.id], formulier);
                    const notitie = inhoud[g.id]?.notitie ?? "";
                    const stil = "bg-white text-primary ring-1 ring-line hover:bg-surface font-medium";
                    const sterk = "bg-white text-primary ring-1 ring-primary hover:bg-surface font-semibold";
                    const verplicht = !!formulier && verplichtFormulier(g);
                    const detailsSterk = !!formulier && !heeftD && (verplicht || !notitie);
                    const notitieSterk = !notitie && !heeftD;
                    return (
                      <>
                        {!(verplicht && !heeftD && !notitie) && (
                          <button type="button" onClick={() => setNotitieVan(g)} title={notitie || "Snel een notitie toevoegen"}
                            className={`inline-flex w-40 flex-none items-center justify-center gap-2 rounded-lg px-3 py-1.5 text-sm ${FOCUS} ${notitieSterk ? sterk : stil}`}>
                            {notitie ? <span aria-hidden className="font-semibold">✓</span> : <IcoonNotitie />}{notitie ? "Notitie" : "Snelle notitie"}
                          </button>
                        )}
                        {formulier && (
                          <div className="flex flex-none flex-col items-end gap-1">
                            <button type="button" onClick={() => setPopup(g)} title="Het detailformulier van deze procedure invullen"
                              className={`inline-flex w-44 items-center justify-center gap-2 rounded-lg px-3.5 py-1.5 text-sm ${FOCUS} ${
                                toonFouten && ontbreekt(g) ? "bg-white text-primary ring-2 ring-red-500 hover:bg-surface font-semibold" : detailsSterk ? sterk : stil
                              }`}>
                              {heeftD ? <span aria-hidden className="font-semibold">✓</span> : <IcoonFormulier />}
                              Detailformulier
                              {verplicht && !heeftD && (
                                <span className="text-base leading-none text-red-600" title="Verplicht formulier" aria-label="verplicht">*</span>
                              )}
                            </button>
                            {toonFouten && ontbreekt(g) && <span role="alert" className="text-xs text-red-600">Verplicht: vul dit formulier in.</span>}
                          </div>
                        )}
                      </>
                    );
                  })()}
                  <button type="button" onClick={() => verwijderRij(g)} aria-label={`Verwijder ${g.procedure.procedure_name}`}
                    className={`rounded-md px-2 text-lg leading-none text-muted hover:text-primary ${FOCUS}`}>×</button>
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-4 border-t border-line pt-5">
          <button
            id="naar-tarificatie" type="button" disabled={gekozen.length === 0} onClick={verder}
            className={KNOP_ACCENT}
          >
            Volgende: tarificatie<IcoonVolgende />
          </button>
        </div>
      </div>
      {popup && formulierVan(popup) && (
        <DetailPopup
          titel={`${popup.procedure.procedure_name ?? popup.procedure.procedure_key}${zijdeTekst(popup)}`}
          procedureKey={popup.procedure.procedure_key} procedureNaam={popup.procedure.procedure_name}
          formulier={formulierVan(popup)!} revisie={!!catalogus?.procedures.find((p) => p.procedure_key === popup.procedure.procedure_key)?.revisie}
          begin={heeftDetails(inhoud[popup.id], formulierVan(popup)) ? inhoud[popup.id].details ?? undefined : undefined}
          gedeeld={gedeeldVoor(popup)}
          onKlaar={(d) => { setInhoud({ ...inhoud, [popup.id]: { notitie: inhoud[popup.id]?.notitie ?? "", formulier: formulierVan(popup), details: d } }); setPopup(null); naarVolgendeStap(); }}
          onSluit={() => setPopup(null)}
        />
      )}
      {notitieVan && (
        <NotitiePopup
          titel={`${notitieVan.procedure.procedure_name ?? notitieVan.procedure.procedure_key}${zijdeTekst(notitieVan)}`}
          begin={inhoud[notitieVan.id]?.notitie ?? ""}
          onBewaar={(t) => { setInhoud({ ...inhoud, [notitieVan.id]: { formulier: inhoud[notitieVan.id]?.formulier ?? null, details: inhoud[notitieVan.id]?.details ?? null, notitie: t } }); setNotitieVan(null); }}
          onSluit={() => setNotitieVan(null)}
        />
      )}
      {teWissen && (
        <BevestigPopup
          titel="Gegevens gaan verloren"
          tekst="Deze procedure heeft een ingevuld detailformulier of een notitie. Als je ze verwijdert, gaan die gegevens verloren."
          knop="Toch verwijderen"
          onBevestig={() => { teWissen.wis(); setTeWissen(null); }} onAnnuleer={() => setTeWissen(null)}
        />
      )}
    </section>
  );
}
