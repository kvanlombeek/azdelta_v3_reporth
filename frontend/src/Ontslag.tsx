import { useEffect, useState, type ReactNode } from "react";
import { ApiFout, bewaarOntslag, haalOntslag } from "./api";
import { datum } from "./Ingrepen";
import { Kader } from "./Kader";
import { DATUM_INPUT, INPUT, Keuzerondjes } from "./velden";
import type { OntslagAntwoord, OntslagWaarden } from "./types";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";

// Ontslagformulier per opname (rug), opvolger van Retool `_3Ontslag`. De regels hieronder zijn de spiegel van `app/ontslag.py`
// (actief/verplicht): pas je het ene aan, pas het andere aan. Een niet-actief veld heeft nooit een waarde.

type Soort = "vinkjes" | "rondjes" | "tekst";
const VELDEN: { veld: string; soort: Soort; label: string }[] = [
  { veld: "CD_REINTVENT_IDX_SURG", soort: "vinkjes", label: "Heringreep na de index-ingreep" },
  { veld: "TX_REINTVENT_IDX_SURG", soort: "tekst", label: "Andere heringreep" },
  { veld: "CD_POSTOP_SURG_COMPLIC", soort: "vinkjes", label: "Chirurgische complicaties vóór ontslag" },
  { veld: "TX_POSTOP_SURG_COMPLIC_OTH", soort: "tekst", label: "Andere chirurgische complicatie" },
  { veld: "CD_STA_SURG_COMPLIC", soort: "rondjes", label: "Status van de chirurgische complicaties" },
  { veld: "CD_POSTOP_GEN_COMPLIC", soort: "vinkjes", label: "Algemene complicaties vóór ontslag" },
  { veld: "TX_POSTOP_GEN_COMPLIC_OTH", soort: "tekst", label: "Andere algemene complicatie" },
  { veld: "CD_DISCHARGE_CLINICAL_STATUS", soort: "vinkjes", label: "Klinische toestand bij ontslag" },
  { veld: "CD_THERPC_GOA_DISCH", soort: "rondjes", label: "Therapeutisch doel bij ontslag" },
  { veld: "CD_DISCHARGE_NEURO_STATUS", soort: "vinkjes", label: "Neurologische toestand bij ontslag" },
  { veld: "TX_DISCHARGE_NEURO_COMMENT", soort: "tekst", label: "Opmerking bij neurologische afwijking" },
  { veld: "CD_HOSP_STAY", soort: "vinkjes", label: "Verblijf" },
  { veld: "CD_DISCHARGE_WOUND_STATUS", soort: "vinkjes", label: "Wonde en verband bij ontslag" },
  { veld: "TX_DISCHARGE_WOUND_CARE", soort: "tekst", label: "Specifieke wondzorg / nazorg" },
  { veld: "CD_DISCHARGE_PARACLINICAL_STATUS", soort: "vinkjes", label: "RX en labo bij ontslag" },
  { veld: "CD_DISCHARGE_PLAN", soort: "vinkjes", label: "Beleid bij ontslag" },
];
const VAST_VERPLICHT = ["CD_REINTVENT_IDX_SURG", "CD_POSTOP_SURG_COMPLIC", "CD_POSTOP_GEN_COMPLIC", "CD_THERPC_GOA_DISCH", "CD_HOSP_STAY"];
const NEURO_UITVAL = ["sensory_deficit", "motor_deficit", "foot_drop", "other"];
const WONDE_ZORG = ["blood_on_dressing", "wound_leakage", "redon_present", "second_redon", "other"];

// Zoals de knop "Vlot verloop" in Retool.
const VLOT_VERLOOP: OntslagWaarden = {
  CD_REINTVENT_IDX_SURG: ["none"],
  CD_POSTOP_SURG_COMPLIC: ["none"],
  CD_POSTOP_GEN_COMPLIC: ["none"],
  CD_DISCHARGE_CLINICAL_STATUS: ["better_than_preop", "pain_ok", "mobilising_ok", "walking_safe"],
  CD_DISCHARGE_NEURO_STATUS: ["neuro_intact", "neuro_intact_ll", "sensory_ok", "motor_ok"],
  CD_DISCHARGE_WOUND_STATUS: ["dressing_dry", "wound_ok"],
  CD_DISCHARGE_PARACLINICAL_STATUS: ["rx_ok", "lab_ok"],
  CD_DISCHARGE_PLAN: ["discharge"],
  CD_HOSP_STAY: ["uneventful"],
  CD_THERPC_GOA_DISCH: "1",
};

const lijst = (w: OntslagWaarden, veld: string): string[] => {
  const v = w[veld];
  return Array.isArray(v) ? v : v ? [v] : [];
};

function actief(w: OntslagWaarden): Record<string, boolean> {
  const chir = lijst(w, "CD_POSTOP_SURG_COMPLIC");
  return {
    TX_REINTVENT_IDX_SURG: lijst(w, "CD_REINTVENT_IDX_SURG").includes("other"),
    TX_POSTOP_SURG_COMPLIC_OTH: chir.includes("other"),
    TX_POSTOP_GEN_COMPLIC_OTH: lijst(w, "CD_POSTOP_GEN_COMPLIC").includes("other"),
    CD_STA_SURG_COMPLIC: chir.some((c) => c !== "none"),
    TX_DISCHARGE_NEURO_COMMENT: lijst(w, "CD_DISCHARGE_NEURO_STATUS").some((c) => NEURO_UITVAL.includes(c)),
    TX_DISCHARGE_WOUND_CARE: lijst(w, "CD_DISCHARGE_WOUND_STATUS").some((c) => WONDE_ZORG.includes(c)),
  };
}

function verplicht(w: OntslagWaarden): Set<string> {
  const a = actief(w);
  return new Set([...VAST_VERPLICHT, ...["TX_REINTVENT_IDX_SURG", "TX_POSTOP_SURG_COMPLIC_OTH", "TX_POSTOP_GEN_COMPLIC_OTH", "CD_STA_SURG_COMPLIC"].filter((v) => a[v])]);
}

// Na elke wijziging: niet-actieve velden leegmaken (een veld dat uitvalt, mag zijn oude waarde niet bewaren).
function opgeschoond(w: OntslagWaarden): OntslagWaarden {
  const a = actief(w);
  return Object.fromEntries(Object.entries(w).filter(([v, x]) => a[v] !== false && (Array.isArray(x) ? x.length > 0 : x.trim() !== "")));
}

const isLeeg = (x: string | string[] | undefined) => (Array.isArray(x) ? x.length === 0 : !x?.trim());

// ISO-datum + n dagen (UTC, zodat zomertijd niet meespeelt).
function verschuif(iso: string, dagen: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + dagen);
  return d.toISOString().slice(0, 10);
}
const DAGEN = ["zondag", "maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag"];
const MAANDEN = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september", "oktober", "november", "december"];
const leesbaar = (iso: string) => {
  const d = new Date(`${iso}T00:00:00Z`);
  return `${DAGEN[d.getUTCDay()]} ${d.getUTCDate()} ${MAANDEN[d.getUTCMonth()]}`;
};

type Toestand = { soort: "laden" } | { soort: "fout"; bericht: string } | { soort: "klaar"; data: OntslagAntwoord };

export function Ontslag({ opnameId }: { opnameId: string }) {
  const [toestand, setToestand] = useState<Toestand>({ soort: "laden" });
  const [poging, setPoging] = useState(0);

  useEffect(() => {
    setToestand({ soort: "laden" });
    haalOntslag(opnameId)
      .then((data) => setToestand({ soort: "klaar", data }))
      .catch((e) => setToestand({
        soort: "fout",
        bericht: e instanceof ApiFout && e.status === 404 ? "Deze opname werd niet gevonden, of je hebt er geen toegang toe."
          : e instanceof ApiFout ? e.message : "Er ging iets mis. Probeer het opnieuw.",
      }));
  }, [opnameId, poging]);

  return (
    <Kader>
      <a href="/ontslagen" className={`text-sm text-muted hover:text-primary ${FOCUS}`}>← Ontslag rug</a>
      {toestand.soort === "laden" && <p className="py-20 text-center text-sm text-muted">Opname laden…</p>}
      {toestand.soort === "fout" && (
        <p role="alert" className="mt-6 text-sm text-red-700">{toestand.bericht}{" "}
          <button type="button" onClick={() => setPoging((p) => p + 1)} className={`underline ${FOCUS}`}>Opnieuw proberen</button>
        </p>
      )}
      {toestand.soort === "klaar" && <Formulier data={toestand.data} />}
    </Kader>
  );
}

function Formulier({ data }: { data: OntslagAntwoord }) {
  const [waarden, setWaarden] = useState<OntslagWaarden>(data.details);
  const [ontslagDatum, setOntslagDatum] = useState(data.ontslag_datum ?? "");
  const [bezig, setBezig] = useState(false);
  const [fout, setFout] = useState<string | null>(null);

  const zet = (veld: string, w: string | string[]) => setWaarden((oud) => opgeschoond({ ...oud, [veld]: w }));
  const a = actief(waarden);
  const nodig = verplicht(waarden);
  const ontbrekend = [...nodig].filter((v) => isLeeg(waarden[v]));
  const eersteIngreep = data.ingrepen.map((i) => i.datum).filter(Boolean).sort()[0] ?? null;
  const datumFout = ontslagDatum && eersteIngreep && ontslagDatum < eersteIngreep ? "De ontslagdatum ligt vóór de eerste ingreep." : undefined;
  const datumOk = !!ontslagDatum && !datumFout;
  const klaar = datumOk && ontbrekend.length === 0;

  async function bewaar() {
    setBezig(true);
    setFout(null);
    try {
      await bewaarOntslag(data.opname_id, ontslagDatum, opgeschoond(waarden));
      window.location.href = "/ontslagen";
    } catch (e) {
      setFout(e instanceof ApiFout ? e.message : "Opslaan is mislukt. Probeer het opnieuw.");
      setBezig(false);
    }
  }

  return (
    <div className="mt-4 space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-primary">Ontslag opname {data.opname_id}</h1>
        <p className="mt-1 text-sm text-muted">Patiënt {data.patient_id}{data.bewaard && " · ontslag al bewaard, wijzigingen overschrijven het"}</p>
      </div>

      <Sectie titel={`Voorafgaande ingrepen (${data.ingrepen.length})`}>
        <ul className="space-y-3">
          {data.ingrepen.map((i) => (
            <li key={i.ingreep_id} className="rounded-lg border border-line p-3 text-sm">
              <div className="flex flex-wrap gap-x-4 gap-y-1">
                <span className="tabular-nums text-muted">#{i.ingreep_id}</span>
                <span className="tabular-nums">{datum(i.datum)}</span>
                <span>{i.arts}</span>
                {i.assistent && <span className="text-muted">assistent {i.assistent}</span>}
              </div>
              <div className="mt-1 font-medium text-primary">{i.procedures.join(", ") || "–"}</div>
              {i.brief ? (
                <details className="mt-2">
                  <summary className={`cursor-pointer text-muted hover:text-primary ${FOCUS}`}>Verslag tonen</summary>
                  <p className="mt-2 whitespace-pre-line text-ink">{i.brief}</p>
                </details>
              ) : <p className="mt-2 text-muted">Geen verslag.</p>}
            </li>
          ))}
        </ul>
      </Sectie>

      <Sectie titel="Ontslagdatum" ok={datumOk}>
        <div className="max-w-xs">
          <label htmlFor="ontslag-datum" className="block text-sm font-semibold">Ontslagdatum<span className="text-red-600" aria-hidden> *</span></label>
          <input id="ontslag-datum" type="date" value={ontslagDatum} onChange={(e) => setOntslagDatum(e.target.value)} aria-invalid={!!datumFout} className={`mt-1 ${DATUM_INPUT}`} />
          {datumFout && <p role="alert" className="mt-1 text-xs text-red-600">{datumFout}</p>}
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          {([["2 dagen geleden", -2], ["Gisteren", -1], ["Vandaag", 0], ["Morgen", 1]] as const).map(([naam, n]) => {
            const iso = verschuif(data.vandaag, n);
            return (
              <button key={naam} type="button" onClick={() => setOntslagDatum(iso)} aria-pressed={ontslagDatum === iso}
                className={`rounded-full px-3 py-1 text-sm ring-1 ${ontslagDatum === iso ? "bg-primary text-white ring-primary" : "text-primary ring-line hover:bg-surface"} ${FOCUS}`}>
                {naam}: {leesbaar(iso)}
              </button>
            );
          })}
        </div>
      </Sectie>

      <Sectie titel="Postoperatief verloop en resultaat" ok={ontbrekend.length === 0}
        actie={<button type="button" onClick={() => setWaarden(opgeschoond(VLOT_VERLOOP))} className={`rounded-lg px-3 py-1.5 text-sm font-medium text-primary ring-1 ring-line hover:bg-surface ${FOCUS}`}>Vlot verloop</button>}>
        <div className="grid gap-5 sm:grid-cols-2">
          {VELDEN.filter((v) => a[v.veld] !== false).map((v) => {
            const opties = data.velden[v.veld]?.opties ?? [];
            const isVerplicht = nodig.has(v.veld);
            if (v.soort === "tekst") {
              return (
                <div key={v.veld} className="sm:col-span-2">
                  <label htmlFor={v.veld} className="block text-sm font-medium">{v.label}{isVerplicht && <span className="text-red-600" aria-hidden> *</span>}</label>
                  <input id={v.veld} value={(waarden[v.veld] as string) ?? ""} maxLength={2000} onChange={(e) => setWaarden((oud) => ({ ...oud, [v.veld]: e.target.value }))} className={`mt-1 ${INPUT}`} />
                </div>
              );
            }
            if (v.soort === "rondjes") {
              return (
                <Keuzerondjes key={v.veld} legende={v.label} verplicht={isVerplicht} naam={v.veld} rustig vast opties={opties}
                  waarde={(waarden[v.veld] as string) ?? null} onChange={(w) => zet(v.veld, w)} />
              );
            }
            return <Vinkjes key={v.veld} label={v.label} verplicht={isVerplicht} opties={opties} gekozen={lijst(waarden, v.veld)} onChange={(w) => zet(v.veld, w)} />;
          })}
        </div>
      </Sectie>

      <div className="flex flex-wrap items-center gap-4">
        <button type="button" onClick={bewaar} disabled={!klaar || bezig}
          className={`rounded-lg bg-primary px-5 py-2.5 text-sm font-medium text-white hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40 ${FOCUS}`}>
          {bezig ? "Bewaren…" : "Bewaar en terug"}
        </button>
        {!klaar && <p className="text-sm text-muted">Vul de ontslagdatum en alle verplichte velden (*) in.</p>}
        {fout && <p role="alert" className="text-sm text-red-700">{fout}</p>}
      </div>
    </div>
  );
}

function Sectie({ titel, ok, actie, children }: { titel: string; ok?: boolean; actie?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-line bg-white p-5">
      <div className="mb-4 flex items-center justify-between gap-4">
        <h2 className="flex items-center gap-2 text-base font-semibold text-primary">
          {ok !== undefined && <span aria-label={ok ? "in orde" : "nog niet in orde"} className={`inline-block h-2.5 w-2.5 rounded-full ${ok ? "bg-green-600" : "bg-red-500"}`} />}
          {titel}
        </h2>
        {actie}
      </div>
      {children}
    </section>
  );
}

// Vinkjes; "Geen" sluit de andere keuzes uit (en omgekeerd).
function Vinkjes({ label, verplicht, opties, gekozen, onChange }: {
  label: string; verplicht: boolean; opties: { label: string; waarde: string }[]; gekozen: string[]; onChange: (w: string[]) => void;
}) {
  const kies = (waarde: string, aan: boolean) => {
    if (!aan) return onChange(gekozen.filter((g) => g !== waarde));
    onChange(waarde === "none" ? ["none"] : [...gekozen.filter((g) => g !== "none"), waarde]);
  };
  return (
    <fieldset>
      <legend className="text-sm font-medium">{label}{verplicht && <span className="text-red-600" aria-hidden> *</span>}</legend>
      <div className="mt-1 grid">
        {opties.map((o) => (
          <label key={o.waarde} className="flex cursor-pointer items-center gap-2 py-0.5 text-[13px] text-muted">
            <input type="checkbox" checked={gekozen.includes(o.waarde)} onChange={(e) => kies(o.waarde, e.target.checked)} className={`h-4 w-4 accent-[var(--color-primary)] ${FOCUS}`} />
            {o.label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
