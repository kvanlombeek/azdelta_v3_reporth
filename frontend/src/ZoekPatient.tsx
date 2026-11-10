import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { ApiFout, haalBrieftekst, maakPatient, startNieuweIngreep, zoekPatient } from "./api";
import { datum, Stappen } from "./Ingrepen";
import { Kader } from "./Kader";
import { Laden } from "./Spinner";
import { PatientRijen } from "./PatientPopup";
import type { HistorischeIngreep, NieuwePatientVerzoek, PatientZoekAntwoord } from "./types";
import { DATUM_INPUT, INPUT, SELECT, Keuzerondjes, Uitklapknop, Veld } from "./velden";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";
const KNOP = `rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white hover:opacity-90 disabled:opacity-40 ${FOCUS}`;
const KNOP_RAND = `inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium text-primary ring-1 ring-line hover:bg-surface disabled:opacity-40 ${FOCUS}`;
const TITEL = "underline decoration-accent decoration-2 underline-offset-4"; // titel van een card, onderlijnd in de accentkleur
const KAART = "rounded-xl border border-line bg-white p-5";

type Toestand =
  | { soort: "leeg" }
  | { soort: "laden" }
  | { soort: "fout"; bericht: string }
  | { soort: "klaar"; data: PatientZoekAntwoord };

export function ZoekPatiënt() {
  const [invoer, setInvoer] = useState(() => new URLSearchParams(window.location.search).get("id") ?? "");
  const [toestand, setToestand] = useState<Toestand>({ soort: "leeg" });
  const stop = useRef<AbortController | null>(null);

  const zoek = (waarde: string) => {
    const id = waarde.trim();
    stop.current?.abort();
    if (!id) {
      setToestand({ soort: "leeg" });
      window.history.replaceState(null, "", "/patienten");
      return;
    }
    const ac = new AbortController();
    stop.current = ac;
    setToestand({ soort: "laden" });
    window.history.replaceState(null, "", `/patienten?id=${encodeURIComponent(id)}`);
    zoekPatient(id, ac.signal)
      .then((data) => !ac.signal.aborted && setToestand({ soort: "klaar", data }))
      .catch((e: unknown) => {
        if (ac.signal.aborted) return;
        setToestand({ soort: "fout", bericht: e instanceof ApiFout && e.status !== 404 ? e.message : "Er ging iets mis." });
      });
  };

  useEffect(() => {
    if (invoer.trim()) zoek(invoer);
    return () => stop.current?.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const verstuur = (e: FormEvent) => {
    e.preventDefault();
    zoek(invoer);
  };

  return (
    <Kader>
      <h1 className="text-2xl font-semibold tracking-tight text-primary">Zoek patiënt</h1>
      <p className="mt-1 text-sm text-muted">Plak het patiëntnummer uit het EPD om de ingrepen en de planning van een patiënt te zien.</p>

      <form onSubmit={verstuur} role="search" className="mt-6 flex max-w-md items-center gap-3">
        <label htmlFor="zoek-patient" className="sr-only">Patiëntnummer</label>
        <input id="zoek-patient" type="search" autoComplete="off" autoFocus value={invoer} maxLength={40}
          onChange={(e) => setInvoer(e.target.value)}
          onPaste={(e) => {
            // Plakken zoekt meteen; het veld is op dat moment nog niet bijgewerkt.
            const tekst = e.clipboardData.getData("text").trim();
            if (tekst) { e.preventDefault(); setInvoer(tekst); zoek(tekst); }
          }}
          placeholder="Patiëntnummer" className="block w-full min-w-0 rounded-lg border border-line bg-white px-3 py-2 text-sm focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary/30" />
        <button type="submit" className={KNOP}>Zoeken</button>
      </form>

      <div className="mt-6" aria-live="polite">
        {toestand.soort === "laden" && <Laden tekst="Patiënt zoeken…" className="py-16" />}
        {toestand.soort === "fout" && <p role="alert" className="text-sm text-red-700">{toestand.bericht}</p>}
        {toestand.soort === "klaar" && (
          toestand.data.patient
            ? <Resultaat data={toestand.data} />
            : <NieuwePatient patientId={toestand.data.patient_id} regel={toestand.data.patient_id_regel} />
        )}
      </div>
    </Kader>
  );
}

const naarTarificatie = (r: { patient_id: string; planning_hash: string }) => {
  window.location.href = `/tarificatie/nieuw/${encodeURIComponent(r.patient_id)}/${r.planning_hash}`;
};

const uniek = <T,>(lijst: T[]) => [...new Set(lijst)];

// Titel "datum hoofdprocedure", daaronder de arts, regio/zijde/stralen; rechts de knoppen, eronder een voorbeeld van de bewaarde brief.
function IngreepRij({ ingreep: i }: { ingreep: HistorischeIngreep }) {
  const hoofd = i.procedures.filter((p) => p.procedure_key === i.hoofd_key);
  const voor = hoofd.length ? hoofd : i.procedures; // zijden en stralen van de hoofdprocedure
  const titel = i.hoofd_naam ?? i.procedures[0]?.naam ?? i.procedures[0]?.procedure_key ?? "–";
  const zijden = uniek(voor.flatMap((p) => p.zijden));
  const stralen = uniek(voor.flatMap((p) => p.stralen)).sort((a, b) => a - b);
  const detail = [i.regio, (zijden.length ? zijden : i.lateraliteit ? [i.lateraliteit] : []).join(" + "), stralen.length ? `straal ${stralen.join(", ")}` : ""].filter(Boolean).join(" · ");

  return (
    <li className="py-4 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 text-sm">
          <p className="font-medium text-primary"><span className="tabular-nums">{datum(i.datum)}</span> {titel}</p>
          {i.arts && <p className="text-muted">{i.arts}</p>}
          {detail && <p className="text-muted">{detail}</p>}
        </div>
        <Stappen ingreep={i} />
      </div>
      {i.heeft_brief && <BriefVoorbeeld ingreepId={i.ingreep_id} />}
    </li>
  );
}

// De bewaarde brief: de eerste regels met een fade-out, een pijltje klapt hem helemaal open.
function BriefVoorbeeld({ ingreepId }: { ingreepId: number }) {
  const [tekst, setTekst] = useState<string | null>(null);
  const [fout, setFout] = useState(false);
  const [open, setOpen] = useState(false);
  const [langer, setLanger] = useState(false); // past de tekst niet in het voorbeeld?
  const vak = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    let geannuleerd = false;
    haalBrieftekst(ingreepId)
      .then((r) => !geannuleerd && setTekst(r.tekst))
      .catch(() => !geannuleerd && setFout(true));
    return () => { geannuleerd = true; };
  }, [ingreepId]);

  useLayoutEffect(() => {
    if (vak.current && !open) setLanger(vak.current.scrollHeight > vak.current.clientHeight + 1);
  }, [tekst, open]);

  if (fout) return <p className="mt-3 text-sm text-muted">De brief kon niet worden geladen.</p>;
  if (tekst === null) return <p className="mt-3 text-sm text-muted">Brief laden…</p>;
  return (
    <div className="mt-3 rounded-lg bg-surface p-3">
      <div className="relative">
        <p ref={vak} className={`whitespace-pre-wrap text-sm leading-6 ${open ? "" : "line-clamp-4"}`}>{tekst}</p>
        {!open && langer && <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 h-10 bg-gradient-to-t from-surface to-transparent" />}
      </div>
      {(langer || open) && (
        <div className="mt-1 flex justify-center">
          <Uitklapknop open={open} onClick={() => setOpen(!open)} label="volledige brief" />
        </div>
      )}
    </div>
  );
}

// Een nieuwe ingreep voor een bestaande patiënt zonder planning, bv. een tweede ingreep in spoed. De arts kiest in de tarificatie.
function NieuweIngreepKnop({ patientId }: { patientId: string }) {
  const [fout, setFout] = useState<string | null>(null);
  const [bezig, setBezig] = useState(false);
  const start = () => {
    setBezig(true);
    setFout(null);
    startNieuweIngreep(patientId)
      .then(naarTarificatie)
      .catch((e: unknown) => {
        setFout(e instanceof Error ? e.message : "Starten is mislukt.");
        setBezig(false);
      });
  };
  return (
    <div>
      <button type="button" onClick={start} disabled={bezig} className={KNOP_RAND}>
        <span aria-hidden className="text-base leading-none">+</span>{bezig ? "Starten…" : "Nieuwe ingreep"}
      </button>
      {fout && <p role="alert" className="mt-2 text-sm text-red-700">{fout}</p>}
    </div>
  );
}

function Resultaat({ data }: { data: PatientZoekAntwoord }) {
  const { patient, ingrepen, planning } = data;
  return (
    <div className="space-y-6">
      <section className={KAART} aria-label="Patiëntgegevens">
        <h2 className="mb-3 text-sm font-semibold text-primary">
          <span className={TITEL}>Patiëntinformatie</span> <span className="font-normal text-muted">· {data.patient_id}</span>
        </h2>
        <PatientRijen patientId={data.patient_id} patient={patient!} zonderNummer />
      </section>

      {planning && (
        <section className={KAART} aria-label="Geplande ingreep">
          <h2 className="text-sm font-semibold text-primary"><span className={TITEL}>Geplande ingreep, nog niet getarificeerd</span></h2>
          <p className="mt-3 text-sm font-medium text-primary">
            <span className="tabular-nums">{datum(planning.datum)}</span>{planning.beschrijving && ` ${planning.beschrijving}`}
          </p>
          {planning.arts && <p className="text-sm text-muted">{planning.arts}</p>}
          <a href={`/tarificatie/nieuw/${encodeURIComponent(data.patient_id)}/${planning.planning_hash}`} className={`${KNOP} mt-4 inline-block`}>
            Tarificatie starten
          </a>
        </section>
      )}

      <section className={KAART} aria-label="Geregistreerde ingrepen">
        <h2 className="text-sm font-semibold text-primary"><span className={TITEL}>Geregistreerde ingrepen</span></h2>
        {ingrepen.length === 0 ? (
          <p className="mt-3 text-sm text-muted">Nog geen ingrepen geregistreerd.{!planning && " Er is ook geen recente planning voor deze patiënt."}</p>
        ) : (
          <ul className="mt-3 divide-y divide-line">
            {ingrepen.map((i) => <IngreepRij key={i.ingreep_id} ingreep={i} />)}
          </ul>
        )}
        {!planning && <div className="mt-4"><NieuweIngreepKnop patientId={data.patient_id} /></div>}
      </section>
    </div>
  );
}

// Niet gevonden: waarschijnlijk een spoedopname. De arts geeft de gegevens zelf in; daarna loopt de gewone tarificatie.
// Het nummer moet eerst aan de regel van de groep voldoen (AZ Delta: 10 cijfers): een typefout mag geen nieuwe patiënt worden.
const ASA_KLASSEN = ["ASA klasse I", "ASA klasse II", "ASA klasse III", "ASA klasse IV", "ASA klasse V"];

function NieuwePatient({ patientId, regel }: { patientId: string; regel: PatientZoekAntwoord["patient_id_regel"] }) {
  const [geslacht, setGeslacht] = useState<"man" | "vrouw" | null>(null);
  const [geboortedatum, setGeboortedatum] = useState("");
  const [asa, setAsa] = useState("");
  const [lengte, setLengte] = useState("");
  const [gewicht, setGewicht] = useState("");
  const [fout, setFout] = useState<string | null>(null);
  const [bezig, setBezig] = useState(false);

  if (regel && !new RegExp(regel.patroon).test(patientId)) {
    return (
      <section className={KAART}>
        <h2 className="text-sm font-semibold text-primary"><span className={TITEL}>Patiënt niet gevonden</span></h2>
        <p className="mt-3 text-sm">
          {patientId} staat niet in Reporth en is geen geldig patiëntnummer: dat heeft {regel.uitleg}.
        </p>
        <p className="mt-1 text-sm text-muted">Controleer het nummer in het EPD en zoek opnieuw.</p>
      </section>
    );
  }

  // Lengte en gewicht zijn optioneel en hele getallen.
  const geheel = (w: string) => (/^\d{1,3}$/.test(w.trim()) ? Number(w) : null);
  const l = geheel(lengte);
  const g = geheel(gewicht);
  const lengteFout = lengte.trim() !== "" && (l === null || l < 30 || l > 250);
  const gewichtFout = gewicht.trim() !== "" && (g === null || g < 1 || g > 400);
  const bmi = l !== null && g !== null && !lengteFout && !gewichtFout ? Math.round((g / (l / 100) ** 2) * 10) / 10 : null;
  const klaar = !!geslacht && !!geboortedatum && !lengteFout && !gewichtFout;

  const bewaar = (e: FormEvent) => {
    e.preventDefault();
    if (!klaar || !geslacht) return;
    setBezig(true);
    setFout(null);
    const verzoek: NieuwePatientVerzoek = {
      patient_id: patientId, geslacht, geboortedatum,
      ...(asa && { asa_klasse: asa }), ...(l !== null && { lengte: l }), ...(g !== null && { gewicht: g }),
    };
    maakPatient(verzoek)
      .then(naarTarificatie)
      .catch((e: unknown) => {
        setFout(e instanceof Error ? e.message : "Aanmaken is mislukt.");
        setBezig(false);
      });
  };

  return (
    <form onSubmit={bewaar} className={KAART}>
      <h2 className="text-sm font-semibold text-primary"><span className={TITEL}>Patiënt niet gevonden</span></h2>
      <p className="mt-3 text-sm text-muted">
        Patiënt {patientId} staat niet in Reporth. Dit is waarschijnlijk een spoedopname: geef de gegevens zelf in en ga dan verder naar de tarificatie.
      </p>
      <div className="mt-5 grid gap-x-8 gap-y-4 sm:grid-cols-2">
        <div className="space-y-4">
          <Veld label="Geboortedatum" verplicht htmlFor="np-geboorte">
            <input id="np-geboorte" type="date" value={geboortedatum} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setGeboortedatum(e.target.value)} className={DATUM_INPUT} />
          </Veld>
          <Keuzerondjes legende="Geslacht" verplicht naam="geslacht" inline vast waarde={geslacht} onChange={(w) => setGeslacht(w as "man" | "vrouw")}
            opties={[{ waarde: "man", label: "Man" }, { waarde: "vrouw", label: "Vrouw" }]} />
        </div>
        <div className="space-y-4">
          <Veld label="ASA-klasse" htmlFor="np-asa">
            <select id="np-asa" value={asa} onChange={(e) => setAsa(e.target.value)} className={SELECT}>
              <option value="">Niet ingevuld</option>
              {ASA_KLASSEN.map((k) => <option key={k} value={k}>{k}</option>)}
            </select>
          </Veld>
          <Veld label="Lengte (cm)" htmlFor="np-lengte" fout={lengteFout ? "Geef een heel getal tussen 30 en 250." : undefined}>
            <input id="np-lengte" inputMode="numeric" value={lengte} onChange={(e) => setLengte(e.target.value)} aria-invalid={lengteFout} className={INPUT} />
          </Veld>
          <Veld label="Gewicht (kg)" htmlFor="np-gewicht" hint={bmi != null ? `BMI ${bmi}` : undefined} fout={gewichtFout ? "Geef een heel getal tussen 1 en 400." : undefined}>
            <input id="np-gewicht" inputMode="numeric" value={gewicht} onChange={(e) => setGewicht(e.target.value)} aria-invalid={gewichtFout} className={INPUT} />
          </Veld>
        </div>
      </div>
      {fout && <p role="alert" className="mt-4 text-sm text-red-700">{fout}</p>}
      <div className="mt-6">
        <button type="submit" disabled={!klaar || bezig} className={KNOP}>{bezig ? "Bewaren…" : "Bewaar en ga naar tarificatie"}</button>
      </div>
    </form>
  );
}
