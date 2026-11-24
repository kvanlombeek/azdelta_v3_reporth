import { Fragment, useEffect, useMemo, useState } from "react";
import { ApiFout, bewaarDetailformulier, haalDetailformulier } from "./api";
import { Kader } from "./Kader";
import { codesPerSectie, metGeldigeKeuzes, opslagSleutel, metVoorstellen, sectieZichtbaar, soortVan, naarDetails, sectiesOk, snelInvullen, uitDetails, velden as bereken, wijzigHandmatig } from "./formulieren/engine";
import { isLeeg, vandaag } from "./formulieren/hulp";
import { FORMULIEREN } from "./formulieren";
import { KOP } from "./formulieren/types";
import type { Antwoord, FormulierConfig, Keuze, Waarde, Waarden } from "./formulieren/types";
import { DetailVeld } from "./DetailVeld";
import { GENERIEK } from "./formulieren/generiek";
import { GeneriekFormulierPagina } from "./GeneriekFormulier";
import { Uitklapknop } from "./velden";
import { IcoonOpslaan, KNOP_ACCENT, Vinkje } from "./Icoon";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";
const datum = (iso: string) => iso.split("-").reverse().join("/");

const KOLOMMEN = ["", "", "md:grid-cols-2", "md:grid-cols-3", "md:grid-cols-4"];

type Toestand = { soort: "laden" } | { soort: "fout"; bericht: string } | { soort: "klaar"; data: Antwoord };

export function DetailformulierPagina({ naam, id }: { naam: string; id: number }) {
  // Het generieke formulier heeft geen vaste configuratie: de velden komen per procedure uit de database.
  if (naam === GENERIEK) return <GeneriekFormulierPagina id={id} />;
  return <VasteDetailformulierPagina naam={naam} id={id} />;
}

function VasteDetailformulierPagina({ naam, id }: { naam: string; id: number }) {
  const [toestand, setToestand] = useState<Toestand>({ soort: "laden" });
  const [poging, setPoging] = useState(0);

  useEffect(() => {
    let geannuleerd = false;
    setToestand({ soort: "laden" });
    haalDetailformulier(naam, id)
      .then((data) => !geannuleerd && setToestand({ soort: "klaar", data }))
      .catch((e: unknown) => !geannuleerd && setToestand({ soort: "fout", bericht: e instanceof ApiFout ? e.message : "Er ging iets mis." }));
    return () => { geannuleerd = true; };
  }, [naam, id, poging]);

  return (
    <Kader>
      {toestand.soort === "laden" && <p className="py-20 text-center text-sm text-muted">Detailformulier laden…</p>}
      {toestand.soort === "fout" && (
        <div className="mx-auto max-w-md rounded-xl bg-white p-8 shadow-sm ring-1 ring-line">
          <h1 className="text-lg font-semibold text-primary">Detailformulier niet beschikbaar</h1>
          <p className="mt-2 text-sm text-muted">{toestand.bericht}</p>
          <div className="mt-6 flex gap-3">
            <a href="/ingrepen" className={`rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white hover:opacity-90 ${FOCUS}`}>Naar ingrepen</a>
            <button onClick={() => setPoging((p) => p + 1)} className={`rounded-lg px-4 py-2 text-sm font-medium text-primary ring-1 ring-line hover:bg-surface ${FOCUS}`}>Opnieuw proberen</button>
          </div>
        </div>
      )}
      {toestand.soort === "klaar" && FORMULIEREN[naam] && <DetailFormulier config={FORMULIEREN[naam]} data={toestand.data} />}
    </Kader>
  );
}

// Demo: bij een nog leeg formulier eerst vragen of de voorstellen (prefills) gebruikt worden of dat de arts blanco start.
function DetailFormulier({ config, data }: { config: FormulierConfig; data: Antwoord }) {
  const leeg = Object.keys(uitDetails(config, data.details)).length === 0;
  const [keuze, setKeuze] = useState<"vragen" | "gebruiken" | "blanco">(data.prefills_vraag && leeg ? "vragen" : "gebruiken");
  if (keuze === "vragen") return <PrefillKeuze aantal={Object.keys(data.prefills).length} kies={(gebruik) => setKeuze(gebruik ? "gebruiken" : "blanco")} />;
  return <DetailFormulierInhoud config={config} data={keuze === "blanco" ? { ...data, prefills: {} } : data} />;
}

function PrefillKeuze({ aantal, kies }: { aantal: number; kies: (gebruik: boolean) => void }) {
  return (
    <div className="fixed inset-0 z-30 flex items-center justify-center bg-black/40 p-4">
      <div role="dialog" aria-modal="true" aria-labelledby="prefill-titel" className="w-full max-w-md rounded-xl bg-white p-6 shadow-2xl ring-1 ring-black/5">
        <h2 id="prefill-titel" className="text-lg font-semibold text-primary">Formulier vooraf invullen?</h2>
        <p className="mt-3 text-sm text-primary">
          Prefills zijn voorstellen voor de velden van dit formulier, gebaseerd op wat de artsen van AZ Delta het vaakst kozen bij deze procedure.
          Voor dit formulier zijn er {aantal} voorstellen. Je kan ze nog aanpassen en je controleert alles voor je bewaart.
        </p>
        <div className="mt-6 flex flex-col gap-2 sm:flex-row-reverse">
          <button type="button" autoFocus onClick={() => kies(true)} className={`rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white hover:opacity-90 ${FOCUS}`}>
            Prefills gebruiken
          </button>
          <button type="button" onClick={() => kies(false)} className={`rounded-lg px-4 py-2 text-sm font-medium text-primary ring-1 ring-line hover:bg-surface ${FOCUS}`}>
            Blanco formulier
          </button>
        </div>
      </div>
    </div>
  );
}

// In de popup van de tarificatie (nog geen ingreep): "Klaar" geeft de ingevulde details terug in plaats van ze te bewaren.
export type PopupProps = {
  onKlaar: (details: Record<string, string | string[]>) => void;
  gedeeld?: Record<string, string | string[]>; // voorstellen uit het formulier van een andere procedure van dezelfde ingreep (zie formulieren/gedeeld.ts)
};

export function DetailFormulierInhoud({ config, data, popup }: { config: FormulierConfig; data: Antwoord; popup?: PopupProps }) {
  const { secties } = config;
  const sectieCodes = useMemo(() => codesPerSectie(config), [config]);
  const bron = (c: string) => config.optiesVan?.[c] ?? c;
  const opties = (c: string, w: Waarden = {}): Keuze[] => {
    const lijst = config.opties?.(c, data, w) ?? data.algemeen[bron(c)] ?? data.velden[bron(c)]?.opties ?? [];
    const volgorde = config.volgorde?.[c];
    if (!volgorde) return lijst;
    const plaats = (k: Keuze) => { const i = volgorde.indexOf(k.waarde ?? ""); return i < 0 ? volgorde.length : i; };
    return [...lijst].sort((a, b) => plaats(a) - plaats(b)); // stabiel: de rest behoudt de bronvolgorde
  };
  // Een nog leeg formulier start met de voorstellen uit eerdere ingrepen (en de ontslagdatum op vandaag); al bewaarde details blijven
  // ongemoeid, op waarden na die geen keuze meer zijn van hun veld.
  const [start] = useState(() => {
    const bewaard = uitDetails(config, data.details);
    if (Object.keys(bewaard).length > 0) return { waarden: metGeldigeKeuzes(bewaard, opties), voorgesteld: {} as Record<string, "arts" | "groep"> };
    // Wat de arts bij een andere procedure van deze ingreep al invulde (anesthesie, postoperatief, …) gaat voor de voorstellen uit eerdere ingrepen.
    const gedeeld = Object.fromEntries(Object.entries(popup?.gedeeld ?? {}).map(([code, waarde]) => [opslagSleutel(config, code), { waarde, bron: "arts" as const }]));
    const nieuw = metVoorstellen(config, { ...(data.prefills ?? {}), ...gedeeld }, config.beginwaarden?.(data), opties);
    if (sectieCodes.flat().includes("DT_DISCHARGE") && isLeeg(nieuw.waarden.DT_DISCHARGE)) nieuw.waarden = { ...nieuw.waarden, DT_DISCHARGE: vandaag() };
    return nieuw;
  });
  const [waarden, setWaarden] = useState<Waarden>(start.waarden);
  const [voorgesteld, setVoorgesteld] = useState(start.voorgesteld);
  const [open, setOpen] = useState<boolean[]>(secties.map(() => true));
  const [aangeraakt, setAangeraakt] = useState<Set<string>>(new Set());
  const [bezig, setBezig] = useState(false);
  const [opslagFout, setOpslagFout] = useState<string | null>(null);
  const status = useMemo(() => bereken(config, waarden), [config, waarden]);
  const ok = useMemo(() => sectiesOk(config, waarden, status), [config, waarden, status]);

  const label = (c: string) => config.labels[c] ?? data.velden[bron(c)]?.label ?? data.algemene_labels?.[bron(c)] ?? c;
  const verplicht = config.verplichteSecties;
  // Met `verbergUit` vallen niet-actieve velden weg, en ook een groepskop waar geen veld meer onder staat.
  const getoond = (codes: string[]) => {
    const over = codes.filter((c) => c.startsWith(KOP) || !(config.verbergUit && status[c]?.disabled));
    return over.filter((c, i) => !c.startsWith(KOP) || (i + 1 < over.length && !over[i + 1].startsWith(KOP)));
  };
  const zichtbaar = (i: number) => sectieZichtbaar(config, i, waarden) && (i === 0 || i >= verplicht || ok[i - 1]); // een verplichte sectie verschijnt pas als de vorige in orde is
  const naarSectie = (i: number) => {
    setOpen((o) => o.map((v, j) => (j === i ? true : v)));
    setTimeout(() => document.getElementById(`sectie-${i}`)?.scrollIntoView({ behavior: "smooth", block: "start" }), 0);
  };
  const samenvatting = (i: number) => {
    return sectieCodes[i]
      .filter((c) => !status[c]?.disabled && !isLeeg(waarden[c]))
      .map((c) => {
        const w = waarden[c];
        const tekst = (Array.isArray(w) ? w : [w]).map((v) => opties(c, waarden).find((o) => o.waarde === v)?.label ?? v).join(", ");
        return `${label(c)}: ${tekst}`;
      })
      .join(" · ");
  };
  const kanOpslaan = ok.slice(0, verplicht).every(Boolean);
  const bewaar = () => {
    if (popup) return popup.onKlaar(naarDetails(config, waarden, status));
    setBezig(true);
    setOpslagFout(null);
    bewaarDetailformulier(config.naam, data.ingreep.ingreep_id, naarDetails(config, waarden, status))
      .then(() => window.location.assign(`/brief/${data.ingreep.ingreep_id}`))
      .catch((e: unknown) => {
        setOpslagFout(e instanceof Error ? e.message : "Opslaan is mislukt.");
        setBezig(false);
      });
  };
  const zet = (c: string, w: Waarde) => {
    setWaarden((oud) => wijzigHandmatig(config, oud, c, w));
    setAangeraakt((a) => new Set(a).add(c));
    setVoorgesteld(({ [c]: _weg, ...rest }) => rest);
  };

  const snel = (nieuw: Waarden) => {
    setWaarden((oud) => snelInvullen(config, oud, nieuw, opties));
    setAangeraakt((a) => new Set([...a, ...Object.keys(nieuw)]));
    setVoorgesteld((v) => Object.fromEntries(Object.entries(v).filter(([c]) => !(c in nieuw))));
  };

  return (
    <div>
      {!popup && (
        <>
      <a href="/ingrepen" className={`text-sm font-medium text-primary hover:underline ${FOCUS}`}>‹ Terug naar ingrepen</a>
      <h1 className="mt-2 text-2xl font-semibold tracking-tight text-primary">{config.titel}</h1>
      <p className="mt-1 text-sm text-muted">
        Ingreep {data.ingreep.ingreep_id} · {datum(data.ingreep.datum)} · patiënt {data.ingreep.patient_id}
        {data.ingreep.arts && ` · ${data.ingreep.arts}`}
      </p>
      <p className="mt-1 text-sm">
        <span className="text-muted">Getarificeerde procedures: </span>
        {data.procedures.map((p) => `${p.procedure_key} ${p.naam ?? ""}`.trim()).join(", ") || "–"}
      </p>

        </>
      )}

      <nav aria-label="Secties" className="sticky top-0 z-10 -mx-1 mt-4 flex gap-1 overflow-x-auto border-b border-line bg-white/95 px-1 py-2 backdrop-blur">
        {secties.map((sectie, i) => sectieZichtbaar(config, i, waarden) && (
          <button key={sectie.titel} type="button" disabled={!zichtbaar(i)} onClick={() => naarSectie(i)}
            className={`inline-flex flex-none items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium text-primary ring-1 ring-line hover:bg-surface disabled:cursor-not-allowed disabled:opacity-40 ${FOCUS}`}>
            {i < verplicht && <Vinkje ok={ok[i]} klein />}{sectie.titel}
          </button>
        ))}
      </nav>

      <div className="mt-4 space-y-4">
        {secties.map((sectie, i) => {
          const verplichtSectie = i < verplicht;
          if (!zichtbaar(i)) return null; // een sectie verschijnt pas als de vorige in orde is
          return (
            <section key={sectie.titel} id={`sectie-${i}`} className="scroll-mt-14 rounded-xl border border-line bg-white p-4">
              <div className="flex items-center justify-between gap-3">
                <h2 className="flex items-center gap-2 text-base font-semibold">
                  {verplichtSectie && <Vinkje ok={ok[i]} />}
                  {sectie.titel}
                </h2>
                <Uitklapknop open={open[i]} label={sectie.titel} onClick={() => setOpen((o) => o.map((v, j) => (j === i ? !v : v)))} />
              </div>
              {!open[i] && (
                <p className="mt-2 line-clamp-2 text-sm text-muted">{samenvatting(i) || "Nog niets ingevuld."}</p>
              )}
              {open[i] && (
                <div className="mt-4 space-y-5">
                  {sectie.knoppen && (
                    <div>
                      <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">Prefills</h3>
                      <div className="mt-2 flex flex-wrap gap-2">
                        {sectie.knoppen.map((knop) => (
                          <button key={knop.tekst} type="button" onClick={() => snel(knop.waarden())}
                            className={`rounded-full px-4 py-1.5 text-sm font-medium text-primary ring-2 ring-accent hover:bg-accent ${FOCUS}`}>
                            {knop.tekst}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                  {sectie.rijen.map((rij, r) => (
                    <div key={r} className={rij.kop || rij.lijn ? "space-y-4 border-t border-line pt-4 first:border-0 first:pt-0" : undefined}>
                    {rij.kop && <h3 className="text-sm font-semibold text-primary">{rij.kop}</h3>}
                    <div className={`grid gap-x-8 gap-y-4 ${KOLOMMEN[rij.kolommen.length]}`}>
                      {rij.kolommen.map((codes, k) => (
                        <div key={k} className="space-y-4">
                          {rij.koppen && <h3 className="text-sm font-semibold text-primary">{rij.koppen[k]}</h3>}
                          {getoond(codes).map((c) => c.startsWith(KOP) ? (
                            <h3 key={c} className="border-t border-line pt-3 text-xs font-semibold uppercase tracking-wide text-muted first:border-0 first:pt-0">{c.slice(2)}</h3>
                          ) : (
                            <Fragment key={c}>
                              {config.afbeeldingen?.filter((a) => a.voor === c && !status[c]?.disabled && (a.toon?.(waarden) ?? true)).map((a) => (
                                <img key={a.src} src={a.src} alt={a.alt} loading="lazy" className="max-h-64 rounded-lg" onError={(e) => { e.currentTarget.style.display = "none"; }} />
                              ))}
                              <DetailVeld code={c} rijen={config.rijen?.[c]} vast={!!config.volgorde?.[c]} soort={soortVan(config, c)} label={label(c)} waarde={waarden[c]}
                                status={status[c]} opties={opties(c, waarden)} voorgesteld={voorgesteld[c]} aangeraakt={aangeraakt.has(c)} onChange={(w) => zet(c, w)} />
                            </Fragment>
                          ))}
                        </div>
                      ))}
                    </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          );
        })}
      </div>

      <div className={popup ? "sticky bottom-0 -mx-4 mt-6 flex items-center gap-3 border-t border-line bg-white px-4 py-3 sm:-mx-6 sm:px-6" : "mt-6 flex items-center gap-3"}>
        <button type="button" disabled={!kanOpslaan || bezig} onClick={bewaar}
          className={KNOP_ACCENT}>
          <IcoonOpslaan />{popup ? "Bewaren en terug naar tarificatie" : bezig ? "Opslaan…" : "Opslaan"}
        </button>
        {!kanOpslaan && <span className="text-xs text-muted">De secties met een vinkje moeten in orde zijn om op te slaan.</span>}
        {opslagFout && <span role="alert" className="text-sm text-red-700">{opslagFout}</span>}
      </div>
    </div>
  );
}
