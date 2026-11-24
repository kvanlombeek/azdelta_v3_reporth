import { useEffect, useMemo, useState } from "react";
import { ApiFout, bewaarGeneriekFormulier, haalGeneriekFormulier } from "./api";
import { Kader } from "./Kader";
import { beginwaarden, isLeeg, metGedeeld, isVerplicht, naarDetails, ontbrekend, optiesVoor, SECTIES, wijzig, zichtbaar } from "./formulieren/generiek";
import type { GenAntwoord, GenFormulier, GenVeld, GenWaarde, GenWaarden } from "./formulieren/generiek";
import { IcoonOpslaan, KNOP_ACCENT } from "./Icoon";
import { INPUT, Keuzerondjes, randOpties, Uitklapknop } from "./velden";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";
const datum = (iso: string) => iso.split("-").reverse().join("/");

type Toestand = { soort: "laden" } | { soort: "fout"; bericht: string } | { soort: "klaar"; data: GenAntwoord };

export function GeneriekFormulierPagina({ id }: { id: number }) {
  const [toestand, setToestand] = useState<Toestand>({ soort: "laden" });
  const [poging, setPoging] = useState(0);

  useEffect(() => {
    let geannuleerd = false;
    setToestand({ soort: "laden" });
    haalGeneriekFormulier(id)
      .then((data) => !geannuleerd && setToestand({ soort: "klaar", data }))
      .catch((e: unknown) => !geannuleerd && setToestand({ soort: "fout", bericht: e instanceof ApiFout ? e.message : "Er ging iets mis." }));
    return () => { geannuleerd = true; };
  }, [id, poging]);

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
      {toestand.soort === "klaar" && <GeneriekFormulier data={toestand.data} />}
    </Kader>
  );
}

export type GeneriekPopup = {
  onKlaar: (details: Record<string, string | string[] | boolean | number>) => void;
  gedeeld?: Record<string, string | string[]>; // voorstellen uit het formulier van een andere procedure van dezelfde ingreep
};

export function GeneriekFormulier({ data, popup }: { data: GenAntwoord; popup?: GeneriekPopup }) {
  const f = data.formulier;
  const [waarden, setWaarden] = useState<GenWaarden>(() => {
    const begin = beginwaarden(f, data.details);
    return popup?.gedeeld && Object.keys(data.details).length === 0 ? metGedeeld(f, begin, popup.gedeeld) : begin; // enkel bij een nog leeg formulier
  });
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [aangeraakt, setAangeraakt] = useState<Set<string>>(new Set());
  const [toonAlles, setToonAlles] = useState(false);
  const [bezig, setBezig] = useState(false);
  const [opslagFout, setOpslagFout] = useState<string | null>(null);

  const zichtbareVelden = useMemo(() => f.velden.filter((v) => zichtbaar(v, waarden)), [f, waarden]);
  const ontbreekt = useMemo(() => new Set(ontbrekend(f, waarden)), [f, waarden]);
  const secties = SECTIES.map((s) => ({ ...s, velden: zichtbareVelden.filter((v) => v.sectie === s.sectie) })).filter((s) => s.velden.length > 0);

  const zet = (sleutel: string, w: GenWaarde) => {
    setWaarden((oud) => wijzig(f, oud, sleutel, w));
    setAangeraakt((a) => new Set(a).add(sleutel));
  };
  const bewaar = () => {
    setOpslagFout(null);
    if (ontbreekt.size > 0) {
      setToonAlles(true);
      setOpslagFout(`Vul de verplichte velden in (${ontbreekt.size}).`);
      const eerste = f.velden.find((v) => ontbreekt.has(v.sleutel));
      if (eerste) setTimeout(() => document.getElementById(`veld-${eerste.sleutel}`)?.scrollIntoView({ behavior: "smooth", block: "center" }), 0);
      return;
    }
    if (popup) return popup.onKlaar(naarDetails(f, waarden));
    setBezig(true);
    bewaarGeneriekFormulier(data.ingreep.ingreep_id, naarDetails(f, waarden))
      .then(() => window.location.assign(`/brief/${data.ingreep.ingreep_id}`))
      .catch((e: unknown) => {
        setOpslagFout(e instanceof Error ? e.message : "Opslaan is mislukt.");
        setBezig(false);
      });
  };

  const naam = data.procedures[0]?.naam;
  return (
    <div>
      {!popup && (
        <>
      <a href="/ingrepen" className={`text-sm font-medium text-primary hover:underline ${FOCUS}`}>‹ Terug naar ingrepen</a>
      <h1 className="mt-2 text-2xl font-semibold tracking-tight text-primary">Registratie ingreep{naam ? ` — ${naam}` : ""}</h1>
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
      {f.velden.length === 0 && (
        <p role="status" className="mt-3 rounded-lg bg-surface px-3 py-2 text-sm ring-1 ring-line">
          Voor deze procedure zijn nog geen velden ingesteld. Je kan wel extra informatie toevoegen.
        </p>
      )}

      <div className="mt-4 space-y-4">
        {secties.map((s, i) => (
          <section key={s.sectie} className="rounded-xl border border-line bg-white p-4">
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-base font-semibold">3.{i + 1} {s.titel}</h2>
              <Uitklapknop open={open[s.sectie] ?? true} label={s.titel} onClick={() => setOpen((o) => ({ ...o, [s.sectie]: !(o[s.sectie] ?? true) }))} />
            </div>
            {(open[s.sectie] ?? true) && (
              <div className="mt-4 grid gap-x-8 gap-y-4 md:grid-cols-2">
                {([1, 2] as const).map((kolom) => (
                  <div key={kolom} className="min-w-0 space-y-4">
                    {s.velden.filter((v) => v.kolom === kolom).map((v) => (
                      <GeneriekVeld key={v.sleutel} veld={v} formulier={f} waarden={waarden} fout={(toonAlles || aangeraakt.has(v.sleutel)) && ontbreekt.has(v.sleutel)} onChange={(w) => zet(v.sleutel, w)} />
                    ))}
                  </div>
                ))}
              </div>
            )}
          </section>
        ))}

        <section className="rounded-xl border border-line bg-white p-4">
          <h2 className="text-base font-semibold">3.{secties.length + 1} Vrije tekst</h2>
          <label htmlFor="veld-vrije-tekst" className="mt-3 block text-sm font-medium">Extra informatie over de ingreep</label>
          <textarea id="veld-vrije-tekst" autoComplete="off" rows={4} value={typeof waarden[f.vrije_tekst] === "string" ? (waarden[f.vrije_tekst] as string) : ""}
            onChange={(e) => zet(f.vrije_tekst, e.target.value)} className={`mt-1 ${INPUT}`} />
        </section>
      </div>

      <div className={popup ? "sticky bottom-0 -mx-4 mt-6 flex flex-wrap items-center gap-3 border-t border-line bg-white px-4 py-3 sm:-mx-6 sm:px-6" : "mt-6 flex flex-wrap items-center gap-3"}>
        <button type="button" disabled={bezig || (!!popup && ontbreekt.size > 0)} onClick={bewaar} className={KNOP_ACCENT}>
          <IcoonOpslaan />{popup ? "Bewaren en terug naar tarificatie" : bezig ? "Opslaan…" : "Opslaan"}
        </button>
        {popup && ontbreekt.size > 0 && <span className="text-xs text-muted">Nog {ontbreekt.size} verplichte velden in te vullen.</span>}
        {opslagFout && <span role="alert" className="text-sm text-red-700">{opslagFout}</span>}
      </div>
    </div>
  );
}

function GeneriekVeld({ veld, formulier, waarden, fout, onChange }: {
  veld: GenVeld; formulier: GenFormulier; waarden: GenWaarden; fout: boolean; onChange: (w: GenWaarde) => void;
}) {
  const id = `veld-${veld.sleutel}`;
  const label = veld.label ?? veld.sleutel;
  const verplicht = isVerplicht(veld, waarden);
  const w = waarden[veld.sleutel];
  const melding = fout ? "Verplicht." : undefined;
  const ster = verplicht && <span className="text-red-600" aria-hidden> *</span>;
  let inhoud;

  if (veld.soort === "single_select" || veld.soort === "multi_select") {
    const opties = randOpties(optiesVoor(veld, formulier, waarden).map((o) => ({ waarde: o.waarde, label: o.label ?? o.waarde })));
    const gekozen = Array.isArray(w) ? w : typeof w === "string" ? [w] : [];
    const metAfbeelding = (formulier.opties[veld.opties_sleutel ?? ""] ?? []).filter((o) => o.afbeelding);
    // Eén gedeelde afbeelding voor alle opties (bv. Mayo-FJD) is een overzicht: altijd tonen, ook vóór de keuze. Anders de afbeelding van de gekozen optie.
    const overzicht = metAfbeelding.length > 1 && metAfbeelding.every((o) => o.afbeelding === metAfbeelding[0].afbeelding);
    const afbeelding = overzicht ? metAfbeelding[0].afbeelding : metAfbeelding.find((o) => gekozen.includes(o.waarde))?.afbeelding;
    if (veld.zonder_opties) {
      inhoud = (
        <div>
          <p className="text-sm font-medium">{label}</p>
          <p className="mt-1 text-xs text-muted">Geen keuzes beschikbaar voor dit veld.</p>
        </div>
      );
    } else if (veld.soort === "single_select") {
      inhoud = (
        <div>
          {afbeelding && <img src={afbeelding} alt="" loading="lazy" className="mb-2 max-h-96 max-w-full rounded-lg" onError={(e) => { e.currentTarget.style.display = "none"; }} />}
          <Keuzerondjes legende={label} verplicht={verplicht} naam={id} rustig vast opties={opties} waarde={typeof w === "string" ? w : null} onChange={onChange} fout={melding} />
          {!isLeeg(w) && !verplicht && (
            <button type="button" onClick={() => onChange("")} className={`mt-1 text-xs text-muted underline hover:text-primary ${FOCUS}`}>Keuze wissen</button>
          )}
        </div>
      );
    } else {
      inhoud = (
        <fieldset>
          <legend className="text-sm font-medium">{label}{ster}</legend>
          <div className="mt-1 grid">
            {opties.map((o) => (
              <label key={o.waarde} className="flex cursor-pointer items-center gap-2 py-0.5 text-[13px] text-muted">
                <input type="checkbox" checked={gekozen.includes(o.waarde)} className={`h-4 w-4 accent-[var(--color-primary)] ${FOCUS}`}
                  onChange={(e) => onChange(e.target.checked ? [...gekozen, o.waarde] : gekozen.filter((x) => x !== o.waarde))} />
                {o.label}
              </label>
            ))}
          </div>
          {melding && <p role="alert" className="mt-1 text-xs text-red-600">{melding}</p>}
        </fieldset>
      );
    }
  } else if (veld.soort === "switch") {
    inhoud = (
      <label className="flex cursor-pointer items-center gap-2 text-sm font-medium">
        <input type="checkbox" checked={w === true} onChange={(e) => onChange(e.target.checked)} className={`h-4 w-4 accent-[var(--color-primary)] ${FOCUS}`} />
        {label}
      </label>
    );
  } else {
    const tekst = typeof w === "string" ? w : "";
    inhoud = (
      <div>
        <label htmlFor={`${id}-invoer`} className="block text-sm font-medium">{label}{ster}</label>
        {veld.soort === "textarea" ? (
          <textarea id={`${id}-invoer`} autoComplete="off" rows={3} value={tekst} onChange={(e) => onChange(e.target.value)} aria-invalid={!!melding} className={`mt-1 ${INPUT}`} />
        ) : (
          <input id={`${id}-invoer`} autoComplete="off" type={veld.soort === "number" ? "number" : "text"} inputMode={veld.soort === "number" ? "decimal" : undefined} value={tekst}
            onChange={(e) => onChange(e.target.value)} aria-invalid={!!melding} className={`mt-1 ${INPUT}`} />
        )}
        {melding && <p role="alert" className="mt-1 text-xs text-red-600">{melding}</p>}
      </div>
    );
  }
  return <div id={id} className="min-w-0 scroll-mt-20">{inhoud}</div>;
}
