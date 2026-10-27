import { useEffect, useMemo, useState } from "react";
import { ApiFout, bewaarKnieTkp, haalKnieTkp } from "./api";
import { Kader } from "./Kader";
import { LABELS, SECTIES, SECTIE_CODES, KOP } from "./knieTkpIndeling";
import { isLeeg, metVoorstellen, naarDetails, sectiesOk, uitDetails, velden as bereken, wijzig } from "./knieTkpRegels";
import type { Waarde, Waarden } from "./knieTkpRegels";
import type { KnieTkpAntwoord, Keuze } from "./types";
import { KnieTkpVeld } from "./KnieTkpVeld";
import { Uitklapknop } from "./velden";
import { IcoonOpslaan, KNOP_ACCENT, Vinkje } from "./Icoon";

const FOCUS = "focus:outline-none focus-visible:ring-4 focus-visible:ring-accent";
const datum = (iso: string) => iso.split("-").reverse().join("/");

const KOLOMMEN = ["", "", "md:grid-cols-2", "md:grid-cols-3"];

type Toestand = { soort: "laden" } | { soort: "fout"; bericht: string } | { soort: "klaar"; data: KnieTkpAntwoord };

export function KnieTkpPagina({ id }: { id: number }) {
  const [toestand, setToestand] = useState<Toestand>({ soort: "laden" });
  const [poging, setPoging] = useState(0);

  useEffect(() => {
    let geannuleerd = false;
    setToestand({ soort: "laden" });
    haalKnieTkp(id)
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
      {toestand.soort === "klaar" && <KnieTkpFormulier data={toestand.data} />}
    </Kader>
  );
}

function KnieTkpFormulier({ data }: { data: KnieTkpAntwoord }) {
  // Een nog leeg formulier start met de voorstellen uit eerdere ingrepen; al bewaarde details blijven ongemoeid.
  const [start] = useState(() => {
    const bewaard = uitDetails(data.details);
    return Object.keys(bewaard).length === 0 && Object.keys(data.prefills ?? {}).length > 0
      ? metVoorstellen(data.prefills)
      : { waarden: bewaard, voorgesteld: {} as Record<string, "arts" | "groep"> };
  });
  const [waarden, setWaarden] = useState<Waarden>(start.waarden);
  const [voorgesteld, setVoorgesteld] = useState(start.voorgesteld);
  const [open, setOpen] = useState<boolean[]>(SECTIES.map(() => true));
  const [aangeraakt, setAangeraakt] = useState<Set<string>>(new Set());
  const [bezig, setBezig] = useState(false);
  const [opslagFout, setOpslagFout] = useState<string | null>(null);
  const status = useMemo(() => bereken(waarden), [waarden]);
  const ok = useMemo(() => sectiesOk(waarden, status), [waarden, status]);

  const opties = (c: string): Keuze[] =>
    data.algemeen[c] ?? (c.endsWith("_CEM_AB") ? data.cementen.CEMENT_NAME_81 : c.endsWith("_CEM_NO_AB") ? data.cementen.CEMENT_NAME_83 : data.velden[c]?.opties) ?? [];
  const zichtbaar = (i: number) => i === SECTIES.length - 1 || i === 0 || ok[i - 1];
  const naarSectie = (i: number) => {
    setOpen((o) => o.map((v, j) => (j === i ? true : v)));
    setTimeout(() => document.getElementById(`sectie-${i}`)?.scrollIntoView({ behavior: "smooth", block: "start" }), 0);
  };
  const samenvatting = (i: number) => {
    return SECTIE_CODES[i]
      .filter((c) => !status[c]?.disabled && !isLeeg(waarden[c]))
      .map((c) => {
        const w = waarden[c];
        const tekst = (Array.isArray(w) ? w : [w]).map((v) => opties(c).find((o) => o.waarde === v)?.label ?? v).join(", ");
        return `${LABELS[c] ?? data.velden[c]?.label ?? c}: ${tekst}`;
      })
      .join(" · ");
  };
  const kanOpslaan = ok.slice(0, 5).every(Boolean);
  const bewaar = () => {
    setBezig(true);
    setOpslagFout(null);
    bewaarKnieTkp(data.ingreep.ingreep_id, naarDetails(waarden, status))
      .then(() => window.location.assign(`/brief/${data.ingreep.ingreep_id}`))
      .catch((e: unknown) => {
        setOpslagFout(e instanceof Error ? e.message : "Opslaan is mislukt.");
        setBezig(false);
      });
  };
  const zet = (c: string, w: Waarde) => {
    setWaarden((oud) => wijzig(oud, c, w));
    setAangeraakt((a) => new Set(a).add(c));
    setVoorgesteld(({ [c]: _weg, ...rest }) => rest);
  };

  return (
    <div>
      <a href="/ingrepen" className={`text-sm font-medium text-primary hover:underline ${FOCUS}`}>‹ Terug naar ingrepen</a>
      <h1 className="mt-2 text-2xl font-semibold tracking-tight text-primary">Registratie knie TKP</h1>
      <p className="mt-1 text-sm text-muted">
        Ingreep {data.ingreep.ingreep_id} · {datum(data.ingreep.datum)} · patiënt {data.ingreep.patient_id}
        {data.ingreep.arts && ` · ${data.ingreep.arts}`}
      </p>
      <p className="mt-1 text-sm">
        <span className="text-muted">Getarificeerde procedures: </span>
        {data.procedures.map((p) => `${p.procedure_key} ${p.naam ?? ""}`.trim()).join(", ") || "–"}
      </p>

      {Object.keys(start.voorgesteld).length > 0 && (
        <p role="status" className="mt-3 rounded-lg bg-surface px-3 py-2 text-sm ring-1 ring-line">
          Het formulier is voorgesteld op basis van {Object.values(start.voorgesteld).includes("arts") ? "je eerdere ingrepen met deze procedure" : "de ingrepen van de groep"}
          {Object.values(start.voorgesteld).includes("arts") && Object.values(start.voorgesteld).includes("groep") && " (waar nodig aangevuld met de groep)"}. Controleer alles en pas aan waar nodig.
        </p>
      )}

      <nav aria-label="Secties" className="sticky top-0 z-10 -mx-1 mt-4 flex gap-1 overflow-x-auto border-b border-line bg-white/95 px-1 py-2 backdrop-blur">
        {SECTIES.map((sectie, i) => (
          <button key={sectie.titel} type="button" disabled={!zichtbaar(i)} onClick={() => naarSectie(i)}
            className={`inline-flex flex-none items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium text-primary ring-1 ring-line hover:bg-surface disabled:cursor-not-allowed disabled:opacity-40 ${FOCUS}`}>
            {i < SECTIES.length - 1 && <Vinkje ok={ok[i]} klein />}{sectie.titel}
          </button>
        ))}
      </nav>

      <div className="mt-4 space-y-4">
        {SECTIES.map((sectie, i) => {
          const laatste = i === SECTIES.length - 1;
          if (!zichtbaar(i)) return null; // een sectie verschijnt pas als de vorige in orde is
          return (
            <section key={sectie.titel} id={`sectie-${i}`} className="scroll-mt-14 rounded-xl border border-line bg-white p-4">
              <div className="flex items-center justify-between gap-3">
                <h2 className="flex items-center gap-2 text-base font-semibold">
                  {!laatste && <Vinkje ok={ok[i]} />}
                  {sectie.titel}
                </h2>
                <Uitklapknop open={open[i]} label={sectie.titel} onClick={() => setOpen((o) => o.map((v, j) => (j === i ? !v : v)))} />
              </div>
              {!open[i] && (
                <p className="mt-2 line-clamp-2 text-sm text-muted">{samenvatting(i) || "Nog niets ingevuld."}</p>
              )}
              {open[i] && (
                <div className="mt-4 space-y-5">
                  {sectie.rijen.map((rij, r) => (
                    <div key={r} className={`grid gap-x-8 gap-y-4 ${KOLOMMEN[rij.kolommen.length]}`}>
                      {rij.kolommen.map((codes, k) => (
                        <div key={k} className="space-y-4">
                          {rij.koppen && <h3 className="text-sm font-semibold text-primary">{rij.koppen[k]}</h3>}
                          {codes.map((c) => c.startsWith(KOP) ? (
                            <h3 key={c} className="border-t border-line pt-3 text-xs font-semibold uppercase tracking-wide text-muted first:border-0 first:pt-0">{c.slice(2)}</h3>
                          ) : (
                            <KnieTkpVeld key={c} code={c} label={LABELS[c] ?? data.velden[c]?.label ?? c} waarde={waarden[c]}
                              status={status[c]} opties={opties(c)} voorgesteld={voorgesteld[c]} aangeraakt={aangeraakt.has(c)} onChange={(w) => zet(c, w)} />
                          ))}
                        </div>
                      ))}
                    </div>
                  ))}
                </div>
              )}
            </section>
          );
        })}
      </div>

      <div className="mt-6 flex items-center gap-3">
        <button type="button" disabled={!kanOpslaan || bezig} onClick={bewaar}
          className={KNOP_ACCENT}>
          <IcoonOpslaan />{bezig ? "Opslaan…" : "Opslaan"}
        </button>
        {!kanOpslaan && <span className="text-xs text-muted">Sectie 3.1 t/m 3.5 moeten in orde zijn om op te slaan.</span>}
        {opslagFout && <span role="alert" className="text-sm text-red-700">{opslagFout}</span>}
      </div>
    </div>
  );
}
