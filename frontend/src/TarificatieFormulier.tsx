import { useEffect, useRef, useState } from "react";
import { bewaarBestaandeTarificatie, bewaarNieuweTarificatie } from "./api";
import { useCatalogus } from "./catalogus";
import { GEEN_MARKERS, KwalitatieveMarkers, markersFout } from "./KwalitatieveMarkers";
import { PatientKaart } from "./PatientKaart";
import { datumNl, PatientLink } from "./PatientPopup";
import { Procedures } from "./Procedures";
import { Tarificatie } from "./Tarificatie";
import { DATUM_INPUT, INPUT, SELECT, Keuzerondjes, Uitklapknop, Veld } from "./velden";
import type { Markers, Rij, TarificatieAntwoord } from "./types";
import { foutmelding, gekozenUitSelecties, heeftDetails, inhoudUitOpslag, procedureDetails, procedureSelecties, type Gekozen, type Inhoud } from "./zijden";
import { heeftFormulier } from "./formulieren";
import { IcoonVolgende, KNOP_ACCENT } from "./Icoon";

const GEHOSPITALISEERD = "Gehospitaliseerd";
const nGetal = (n: string | null | undefined) => Number(/\d+/.exec(n ?? "")?.[0] ?? 0); // "N 588" -> 588

type Hulp = "" | "geen" | "assistent" | "collega"; // "" = nog niet gekozen (nieuwe ingreep: de arts kiest bewust)

type Waarden = {
  datum: string;
  campus_code: string;
  opname_id: string;
  ambulant_gehospitaliseerd: string;
  arts_email: string;
  hulp: Hulp;
  hulp_id: string; // internnummer van de assistent, of e-mail van de collega-arts
  regio: string;
  lateraliteit: string;
};
type Fouten = Partial<Record<keyof Waarden, string>>;

export function valideer(w: Waarden): Fouten {
  const f: Fouten = {};
  if (!/^\d{4}-\d{2}-\d{2}$/.test(w.datum)) f.datum = "Geef een geldige datum in.";
  if (!w.campus_code) f.campus_code = "Kies een campus.";
  if (!/^\d{8,9}$/.test(w.opname_id)) f.opname_id = "Het opnamenummer bestaat uit 8 of 9 cijfers.";
  if (!w.ambulant_gehospitaliseerd) f.ambulant_gehospitaliseerd = "Kies ambulant of gehospitaliseerd.";
  if (!w.arts_email) f.arts_email = "Kies de uitvoerende arts.";
  if (!w.hulp) f.hulp = "Kies Geen, een assistent of een collega arts.";
  else if (w.hulp !== "geen" && !w.hulp_id) f.hulp_id = w.hulp === "assistent" ? "Kies een assistent." : "Kies een collega arts.";
  if (!w.regio) f.regio = "Kies een lichaamsregio.";
  if (!w.lateraliteit) f.lateraliteit = "Kies de lateraliteit.";
  return f;
}

// Beginwaarden komen uit de planning (of straks een bestaande ingreep, of blanco): het formulier
// kijkt enkel naar `voorinvulling` en weet niet waar die vandaan komt.
export function TarificatieFormulier({ antwoord }: { antwoord: TarificatieAntwoord }) {
  const { voorinvulling: v, opties, opgeslagen } = antwoord;
  // Een bestaande ingreep opent met alles ingevuld en ingeklapt, de tarificatie zoals opgeslagen.
  const assistent = opties.assistenten.some((a) => a.internnummer === v.assistent) ? (v.assistent ?? "") : "";
  const [w, setW] = useState<Waarden>({
    datum: v.datum ?? "",
    campus_code: v.campus_code ?? "",
    opname_id: v.opname_id ?? "",
    ambulant_gehospitaliseerd: v.ambulant_gehospitaliseerd ?? "",
    arts_email: v.arts_email ?? "",
    hulp: assistent ? "assistent" : opgeslagen ? "geen" : "", // een nieuwe ingreep start zonder keuze: de arts kiest bewust Geen, een assistent of een collega
    hulp_id: assistent,
    regio: v.regio ?? "",
    lateraliteit: v.lateraliteit ?? "",
  });
  const [fouten, setFouten] = useState<Fouten>({});
  // Patiëntkaart eerst: bij een nieuwe ingreep zonder comorbiditeit staat de kaart open (de procedure is nog niet gekozen, dus we weten niet of het naar Sciensano gaat). Verplicht bij gehospitaliseerd; anders mag de arts doorklikken.
  const [comorb, setComorb] = useState(antwoord.patient.comorbiditeit);
  const [comorbFout, setComorbFout] = useState(false);
  const [startGeblokkeerd] = useState(!opgeslagen && comorb.codes.length === 0);
  const [patientOpen, setPatientOpen] = useState(startGeblokkeerd);
  const [patientKlaar, setPatientKlaar] = useState(!startGeblokkeerd);
  const [kaart1Open, setKaart1Open] = useState(!opgeslagen && !startGeblokkeerd);
  const [kaart2, setKaart2] = useState(!!opgeslagen); // verschijnt na "Volgende" en blijft daarna staan
  const [kaart2Open, setKaart2Open] = useState(false);
  const [kaart3, setKaart3] = useState(!!opgeslagen);
  const [gekozen, setGekozen] = useState<Gekozen[]>(() => (opgeslagen?.procedures ?? []).flatMap((p) => gekozenUitSelecties(p.procedure, p.selecties)));
  // Details en snelle notitie per rij (popups in de procedurekaart); ze gaan mee met het opslaan.
  const [inhoud, setInhoudRaw] = useState<Inhoud>(() => inhoudUitOpslag(gekozen, opgeslagen?.procedure_details));
  // Niet-opgeslagen wijzigingen: een nieuwe ingreep bestaat pas na "Ingreep opslaan"; bij een bestaande ingreep tellen gewijzigde details of notities.
  const [inhoudGewijzigd, setInhoudGewijzigd] = useState(false);
  const setInhoud = (i: Inhoud) => { setInhoudRaw(i); setInhoudGewijzigd(true); };
  const opgeslagenKlaar = useRef(false); // na een geslaagde opslag mag de pagina weg zonder waarschuwing
  const nietOpgeslagen = (!opgeslagen || inhoudGewijzigd) && !opgeslagenKlaar.current;
  useEffect(() => {
    if (!nietOpgeslagen) return;
    const waarschuw = (e: BeforeUnloadEvent) => { if (!opgeslagenKlaar.current) { e.preventDefault(); e.returnValue = ""; } };
    window.addEventListener("beforeunload", waarschuw);
    return () => window.removeEventListener("beforeunload", waarschuw);
  }, [nietOpgeslagen]);
  // Kwalitatieve markers. Een bestaande ingreep toont wat er staat; zonder enige marker telt dat als "Geen van bovenstaande".
  const [markers, setMarkers] = useState<Markers>(opgeslagen?.markers ?? GEEN_MARKERS);
  const [geenMarkers, setGeenMarkers] = useState(!!opgeslagen && !(markers.revisie || markers.infectie || markers.amyloidose || markers.markering));
  const [markersOpen, setMarkersOpen] = useState(!opgeslagen);
  const [markersMelding, setMarkersMelding] = useState<string | null>(null);
  // Sciensano: een gekozen procedure met een verplicht detailformulier maakt de comorbiditeit ook ambulant verplicht.
  const catalogus = useCatalogus();
  const sciensano = !opgeslagen && gekozen.some((g) => catalogus?.procedures.find((p) => p.procedure_key === g.procedure.procedure_key)?.comorbiditeit_verplicht);
  const comorbVerplicht = !opgeslagen && (w.ambulant_gehospitaliseerd === GEHOSPITALISEERD || sciensano);

  // Terug naar de patiëntkaart: de comorbiditeit ontbreekt nog en is verplicht.
  const naarComorbiditeit = () => {
    setComorbFout(true);
    setPatientOpen(true);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  // Kiest de arts een procedure met een Sciensano-formulier terwijl de comorbiditeit leeg is, dan springt de pagina terug naar boven.
  useEffect(() => {
    if (sciensano && comorb.codes.length === 0) naarComorbiditeit();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sciensano]);

  // Assistent: bij een procedure met een N-waarde boven de drempel (de hoogste telt, van de hoofdcode) is een assistent of collega arts verplicht.
  const [hulpFout, setHulpFout] = useState(false);
  const hoogsteN = Math.max(0, ...gekozen.map((g) => {
    const code = w.ambulant_gehospitaliseerd === GEHOSPITALISEERD ? g.procedure.nc_main_h : g.procedure.nc_main_a;
    return nGetal(code ? catalogus?.nomenclatuur[code]?.n_waarde : null);
  }));
  const drempel = opties.assistent_verplicht_boven_n;
  const hulpOntbreekt = !opgeslagen && drempel != null && hoogsteN > drempel && w.hulp === "geen";
  const naarHulp = () => {
    setHulpFout(true);
    setKaart1Open(true);
    setTimeout(() => document.getElementById("algemene-gegevens")?.scrollIntoView({ behavior: "smooth", block: "start" }), 0);
  };
  // Kiest de arts een procedure met een hoge N-waarde zonder assistent, dan springt de pagina terug naar de algemene gegevens.
  useEffect(() => {
    if (hulpOntbreekt) naarHulp();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hulpOntbreekt]);
  // Revisie: een nieuw gekozen revisieprocedure vinkt "Revisie" aan (één keer: zet de arts het uit, dan blijft het uit; een bestaande ingreep blijft zoals opgeslagen).
  const revisieGezien = useRef(new Set(opgeslagen ? gekozen.map((g) => g.procedure.procedure_key) : []));
  useEffect(() => {
    if (!catalogus) return;
    const nieuw = gekozen.filter((g) => !revisieGezien.current.has(g.procedure.procedure_key));
    nieuw.forEach((g) => revisieGezien.current.add(g.procedure.procedure_key));
    if (nieuw.some((g) => catalogus.procedures.find((p) => p.procedure_key === g.procedure.procedure_key)?.revisie)) {
      setMarkers((m) => ({ ...m, revisie: true }));
      setGeenMarkers(false);
    }
  }, [gekozen, catalogus]);
  const compleet = gekozen.every((g) => !foutmelding(g, w.lateraliteit)); // alle zijden en stralen gekozen

  const zet = <K extends keyof Waarden>(k: K, waarde: Waarden[K]) => setW((oud) => ({ ...oud, [k]: waarde }));

  const verstuur = (e: React.FormEvent) => {
    e.preventDefault();
    const f = valideer(w);
    setFouten(f);
    if (Object.keys(f).length) {
      document.querySelector<HTMLElement>("[role=alert]")?.scrollIntoView({ block: "center", behavior: "smooth" });
      return;
    }
    if (comorbVerplicht && comorb.codes.length === 0) {
      naarComorbiditeit();
      return;
    }
    setKaart1Open(false);
    if (!kaart2) {
      setKaart2(true);
      setKaart2Open(true);
    }
  };

  // Slaat de ingreep op (nieuw of bijgewerkt) en geeft het ingreep_id terug; fouten gaan naar de tarificatiekaart.
  const formulierVan = (g: Gekozen) => {
    const f = catalogus?.procedures.find((p) => p.procedure_key === g.procedure.procedure_key)?.detail_formulier;
    return heeftFormulier(f) ? f : null;
  };
  const bewaar = (rijen: Rij[]): Promise<number> => {
    if (!catalogus) return Promise.reject(new Error("De procedurelijst is nog niet geladen. Probeer het zo opnieuw."));
    // Een nieuwe ingreep heeft het formulier van elke procedure met een verplicht formulier ingevuld nodig (Sciensano e.a.; de server controleert dit ook).
    const ontbrekend = opgeslagen ? undefined : gekozen.find((g) => catalogus.procedures.find((p) => p.procedure_key === g.procedure.procedure_key)?.detail_verplicht && !heeftDetails(inhoud[g.id], formulierVan(g)));
    if (ontbrekend) return Promise.reject(new Error(`Vul eerst het detailformulier in van ${ontbrekend.procedure.procedure_name} (verplicht).`));
    if (hulpOntbreekt) {
      naarHulp();
      return Promise.reject(new Error(`Duid een assistent of collega arts aan (verplicht bij een N-waarde hoger dan ${drempel}).`));
    }
    if (comorbVerplicht && comorb.codes.length === 0) {
      naarComorbiditeit();
      return Promise.reject(new Error("Vul eerst de comorbiditeiten van de patiënt in."));
    }
    const markersProbleem = markersFout(markers, geenMarkers);
    if (markersProbleem) {
      setMarkersMelding(markersProbleem);
      setMarkersOpen(true);
      setTimeout(() => document.getElementById("markers-titel")?.scrollIntoView({ behavior: "smooth", block: "start" }), 0);
      return Promise.reject(new Error(`Vul eerst de kwalitatieve markers in: ${markersProbleem}`));
    }
    const verzoek = {
      datum: w.datum, campus_code: w.campus_code, opname_id: w.opname_id, ambulant_gehospitaliseerd: w.ambulant_gehospitaliseerd,
      arts_email: w.arts_email, hulp: w.hulp || "geen", hulp_id: w.hulp === "assistent" || w.hulp === "collega" ? w.hulp_id : null, regio: w.regio, lateraliteit: w.lateraliteit,
      procedures: procedureSelecties(gekozen, w.lateraliteit),
      rijen: rijen.map((r) => ({ code: r.code, zijde: r.zijde, straal: r.straal })),
      ...(comorb.codes.length > 0 && { comorbiditeit: comorb }),
      markers,
      procedure_details: procedureDetails(gekozen, inhoud, w.lateraliteit, formulierVan),
    };
    const opslag = opgeslagen
      ? bewaarBestaandeTarificatie(verzoek, opgeslagen.ingreep_id)
      : bewaarNieuweTarificatie(verzoek, antwoord.patient_id, antwoord.planning_hash ?? "");
    return opslag.then((r) => { opgeslagenKlaar.current = true; return r.ingreep_id; });
  };

  const collegas = opties.artsen.filter((a) => a.email !== w.arts_email);
  const naam = (lijst: { email: string; naam: string }[], email: string) => lijst.find((a) => a.email === email)?.naam;
  const samenvatting = [
    w.datum.split("-").reverse().join("/"),
    opties.campussen.find((c) => c.campus_code === w.campus_code)?.campus_naam,
    w.ambulant_gehospitaliseerd,
    naam(opties.artsen, w.arts_email),
    w.regio,
    opties.lateraliteiten.find((l) => l.code === w.lateraliteit)?.naam,
  ].filter(Boolean).join(" · ");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{opgeslagen ? `Bestaande ingreep ${opgeslagen.ingreep_id}: tarificatie` : "Nieuwe ingreep: tarificatie"}</h1>
        <p className="mt-1 text-sm text-muted" aria-label="Patiënt">
          Patiënt <PatientLink patientId={antwoord.patient_id} patient={antwoord.patient} comorb={comorb} opties={opties.comorbiditeiten} />
          {[antwoord.patient.geslacht, datumNl(antwoord.patient.geboortedatum)]
            .filter(Boolean).map((x) => ` · ${x}`).join("")}
        </p>
      </div>

      <PatientKaart
        patientId={antwoord.patient_id} patient={antwoord.patient} opties={opties.comorbiditeiten} comorb={comorb} setComorb={setComorb}
        open={patientOpen} setOpen={setPatientOpen} verplicht={comorbVerplicht} sciensano={sciensano} fout={comorbFout}
        volgende={patientKlaar ? null : "Volgende: algemene gegevens"}
        onVolgende={() => { setComorbFout(false); setPatientKlaar(true); setPatientOpen(false); setKaart1Open(true); }}
      />

      {patientKlaar && <form id="algemene-gegevens" onSubmit={verstuur} noValidate className="rounded-xl border border-line bg-white">
        <div className="flex items-start gap-3 p-5 sm:px-6">
          {kaart2 && !kaart1Open && (
            <span aria-hidden className="mt-0.5 flex h-6 w-6 flex-none items-center justify-center rounded-full bg-accent text-accent-ink">✓</span>
          )}
          <div className="min-w-0 flex-1">
            <h2 className="text-lg font-semibold tracking-tight">2. Algemene gegevens</h2>
            <p className="mt-0.5 text-sm text-muted">
              {kaart1Open ? "Deze gegevens komen uit de planning. Pas aan wat niet klopt." : samenvatting}
            </p>
          </div>
          {kaart2 && <Uitklapknop open={kaart1Open} onClick={() => setKaart1Open(!kaart1Open)} label="algemene gegevens" />}
        </div>

        {kaart1Open && (
          <div className="space-y-6 border-t border-line p-5 sm:p-6">
        <div className="grid gap-5 sm:grid-cols-2">
            <div className="space-y-5">
              <Veld label="Datum" verplicht htmlFor="datum" fout={fouten.datum}>
                <input id="datum" type="date" value={w.datum} onChange={(e) => zet("datum", e.target.value)} className={DATUM_INPUT} aria-invalid={!!fouten.datum} />
              </Veld>
              <Veld label="Opnamenummer" verplicht htmlFor="opname" hint="Inschrijvingsnummer uit HIX: 8 of 9 cijfers." fout={fouten.opname_id}>
                <input id="opname" inputMode="numeric" value={w.opname_id} onChange={(e) => zet("opname_id", e.target.value.trim())} className={INPUT} aria-invalid={!!fouten.opname_id} />
              </Veld>
            </div>
          </div>

          <div className="grid gap-5 sm:grid-cols-2">
            <Keuzerondjes
              legende="Campus" verplicht naam="campus" waarde={w.campus_code} fout={fouten.campus_code}
              opties={opties.campussen.map((c) => ({ waarde: c.campus_code, label: c.campus_naam }))}
              onChange={(x) => zet("campus_code", x)}
            />
            <Keuzerondjes
              legende="Ambulant / gehospitaliseerd" verplicht naam="verblijf" waarde={w.ambulant_gehospitaliseerd} fout={fouten.ambulant_gehospitaliseerd}
              opties={opties.ambulant_gehospitaliseerd.map((x) => ({ waarde: x, label: x }))}
              onChange={(x) => zet("ambulant_gehospitaliseerd", x)}
            />
          </div>

          <hr className="border-line" />

          <div className="grid gap-5 sm:grid-cols-2">
            <Veld label="Uitvoerende arts" verplicht htmlFor="arts" fout={fouten.arts_email}>
              <select id="arts" value={w.arts_email} onChange={(e) => zet("arts_email", e.target.value)} className={SELECT} aria-invalid={!!fouten.arts_email}>
                <option value="">Kies een arts…</option>
                {opties.artsen.map((a) => <option key={a.email} value={a.email}>{a.naam}</option>)}
              </select>
            </Veld>
            <div className="space-y-2">
              <Keuzerondjes
                inline vast verplicht legende="Assistent of collega arts" naam="hulp" waarde={w.hulp}
                fout={fouten.hulp ?? (hulpFout && hulpOntbreekt ? `Verplicht bij een procedure met een N-waarde hoger dan ${drempel}: kies een assistent of collega arts.` : undefined)}
                opties={[{ waarde: "geen", label: "Geen" }, { waarde: "assistent", label: "Assistent" }, { waarde: "collega", label: "Collega arts" }]}
                onChange={(x) => { setW((o) => ({ ...o, hulp: x as Hulp, hulp_id: "" })); }}
              />
              {(w.hulp === "assistent" || w.hulp === "collega") && (
                <Veld label={w.hulp === "assistent" ? "Assistent" : "Collega arts"} verplicht htmlFor="hulp_id" fout={fouten.hulp_id}>
                  <select id="hulp_id" value={w.hulp_id} onChange={(e) => zet("hulp_id", e.target.value)} className={SELECT} aria-invalid={!!fouten.hulp_id}>
                    <option value="">Kies…</option>
                    {w.hulp === "assistent"
                      ? opties.assistenten.map((a) => <option key={a.internnummer} value={a.internnummer}>{a.naam}</option>)
                      : collegas.map((a) => <option key={a.email} value={a.email}>{a.naam}</option>)}
                  </select>
                </Veld>
              )}
            </div>
          </div>

          <hr className="border-line" />

          <div className="grid gap-5 sm:grid-cols-2">
            <Keuzerondjes
              legende="Lichaamsregio" verplicht naam="regio" waarde={w.regio} fout={fouten.regio}
              opties={opties.regios.map((r) => ({ waarde: r, label: r }))}
              onChange={(x) => zet("regio", x)}
            />
            <Keuzerondjes
              legende="Lateraliteit" verplicht naam="lateraliteit" waarde={w.lateraliteit} fout={fouten.lateraliteit}
              opties={opties.lateraliteiten.map((l) => ({ waarde: l.code, label: l.naam }))}
              onChange={(x) => zet("lateraliteit", x)}
            />
          </div>

            <div className="flex flex-wrap items-center gap-4">
              <button type="submit" className={KNOP_ACCENT}>
                Volgende: procedures<IcoonVolgende />
              </button>
              <a href="/" className="text-sm text-muted hover:text-primary">Annuleren</a>
            </div>
          </div>
        )}
      </form>}

      {kaart2 && (
        <Procedures
          startzoek={v.beschrijving} gematcht={antwoord.gematchte_procedures} regio={w.regio} verblijf={w.ambulant_gehospitaliseerd} lateraliteit={w.lateraliteit}
          gekozen={gekozen} setGekozen={setGekozen} inhoud={inhoud} setInhoud={setInhoud} nieuweIngreep={!opgeslagen}
          open={kaart2Open} klaar={kaart3} onToggle={() => setKaart2Open(!kaart2Open)}
          onVolgende={() => { setKaart2Open(false); setKaart3(true); }}
        />
      )}
      {kaart3 && compleet && (
        <Tarificatie gekozen={gekozen} verblijf={w.ambulant_gehospitaliseerd} regio={w.regio} kop={w.lateraliteit} opgeslagen={opgeslagen} onOpslaan={bewaar}
          markersKaart={<KwalitatieveMarkers
            markers={markers} setMarkers={(m) => { setMarkers(m); setMarkersMelding(null); }} geen={geenMarkers} setGeen={(g) => { setGeenMarkers(g); setMarkersMelding(null); }}
            infectieTypes={opties.infectie_types} open={markersOpen} setOpen={setMarkersOpen} fout={markersMelding}
          />} />
      )}
    </div>
  );
}
