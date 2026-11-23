import { useEffect, useRef, useState } from "react";
import { ApiFout, beoordeelChat, downloadChatExcel, haalChatOpties, stelChatVraag } from "./api";
import { IcoonKopieer, IcoonVink, KNOP_ACCENT } from "./Icoon";
import { Kader } from "./Kader";
import { Markdown } from "./Markdown";
import { Spinner } from "./Spinner";
import { SELECT } from "./velden";
import type { ChatBericht, ChatBron, ChatEvent, ChatFilters } from "./types";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";
const KNOP = `rounded-lg px-3 py-1.5 text-xs font-medium text-primary ring-1 ring-line hover:bg-surface disabled:opacity-40 ${FOCUS}`;
const VOORBEELDEN = [
  "Hoeveel totale knieprotheses heb ik dit jaar geplaatst?",
  "Wat is de gemiddelde leeftijd van de patiënten bij een meniscectomie?",
  "Hoeveel ingrepen per domein sinds januari?",
  "Welke complicaties komen voor in de brieven over heupprothesen?",
];

const datum = (iso: string | null) => (iso ? iso.split("-").reverse().join("/") : "–");

function ExcelKnop({ naam, filters }: { naam: string; filters: ChatFilters }) {
  const [bezig, setBezig] = useState(false);
  const [metBrief, setMetBrief] = useState(false);
  const [metNummer, setMetNummer] = useState(false);
  const [fout, setFout] = useState<string | null>(null);
  const download = async () => {
    setBezig(true);
    setFout(null);
    try { await downloadChatExcel(naam, filters, metBrief, metNummer); } catch (e) { setFout(e instanceof ApiFout ? e.message : "De Excel kon niet gemaakt worden."); }
    setBezig(false);
  };
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <button type="button" onClick={download} disabled={bezig} className={KNOP}>{bezig ? "Excel maken…" : "Download Excel"}</button>
      <label className="flex items-center gap-1 text-xs text-muted"><input type="checkbox" checked={metBrief} onChange={(e) => setMetBrief(e.target.checked)} /> met brieftekst</label>
      <label className="flex items-center gap-1 text-xs text-muted"><input type="checkbox" checked={metNummer} onChange={(e) => setMetNummer(e.target.checked)} /> met patiëntnummer</label>
      {fout && <span role="alert" className="text-xs text-red-700">{fout}</span>}
    </div>
  );
}

function BronBlok({ bron }: { bron: ChatBron }) {
  const heeftCohort = !!bron.filters && (bron.aantal ?? 0) > 0;
  return (
    <div className="rounded-lg border border-line bg-white p-3 text-xs">
      <p className="font-semibold text-primary">{bron.titel}{bron.aantal !== undefined && <span className="font-normal text-muted"> · {bron.aantal} ingrepen in dit cohort</span>}</p>
      {bron.regels.length > 0 ? <ul className="mt-1 list-disc pl-4 text-muted">{bron.regels.map((r, i) => <li key={i}>{r}</li>)}</ul> : bron.filters && <p className="mt-1 text-muted">Geen filters: alle ingrepen van de groep.</p>}
      {bron.rijen && bron.rijen.length > 0 && !(bron.rijen.length === 1 && bron.rijen[0].groep === null && bron.metriek === "aantal") && (
        <table className="mt-2 min-w-full text-left">
          <thead><tr className="text-muted"><th className="pr-4 font-medium">{bron.groepeer_per ?? "Totaal"}</th><th className="pr-4 font-medium">Ingrepen</th>{bron.metriek && bron.metriek !== "aantal" && <th className="font-medium">{bron.metriek} {bron.variabele} (n)</th>}</tr></thead>
          <tbody>{bron.rijen.map((r, i) => (
            <tr key={i}><td className="pr-4">{r.groep ?? "totaal"}</td><td className="pr-4 tabular-nums">{r.aantal_ingrepen}</td>
              {bron.metriek && bron.metriek !== "aantal" && <td className="tabular-nums">{r.waarde ?? "–"} ({r.aantal_met_waarde})</td>}</tr>
          ))}</tbody>
        </table>
      )}
      {bron.ingrepen && bron.ingrepen.length > 0 && (
        <ul className="mt-2 space-y-0.5">{bron.ingrepen.slice(0, 25).map((g) => (
          <li key={g.ingreep_id}><a className="font-medium underline" href={`/tarificatie/ingreep/${g.ingreep_id}`}>#{g.ingreep_id}</a>{" "}
            <span className="text-muted">{datum(g.datum)} · {g.procedures ?? g.domein} · {g.zijde ?? ""} {g.leeftijd !== null ? `· ${g.leeftijd} j` : ""}</span>
            {g.heeft_brief && <> · <a className="underline" href={`/brief/${g.ingreep_id}`}>brief</a></>}</li>
        ))}</ul>
      )}
      {bron.brieven && bron.brieven.length > 0 && (
        <ul className="mt-2 space-y-0.5">{bron.brieven.map((b) => (
          <li key={b.ingreep_id}><a className="font-medium underline" href={`/brief/${b.ingreep_id}`}>#{b.ingreep_id}</a> <span className="text-muted">{datum(b.datum)} · {b.procedures} · score {b.score}</span></li>
        ))}</ul>
      )}
      {bron.ingreep_ids && bron.ingreep_ids.length > 0 && <p className="mt-1">{bron.ingreep_ids.map((id) => <a key={id} className="mr-2 font-medium underline" href={`/brief/${id}`}>#{id}</a>)}</p>}
      {bron.procedures && bron.procedures.length > 0 && <ul className="mt-1 list-disc pl-4 text-muted">{bron.procedures.map((p) => <li key={p.procedure_key}>{p.naam} ({p.domein})</li>)}</ul>}
      {heeftCohort && bron.filters && <div className="mt-3 border-t border-line pt-2"><ExcelKnop naam="cohort" filters={bron.filters} /></div>}
    </div>
  );
}

function Antwoord({ bericht, bezig, onBeoordeel, onOpnieuw }: {
  bericht: ChatBericht; bezig: boolean; onBeoordeel: (w: -1 | 0 | 1) => void; onOpnieuw?: () => void;
}) {
  const [gekopieerd, setGekopieerd] = useState(false);
  const kopieer = () => navigator.clipboard.writeText(bericht.tekst).then(() => { setGekopieerd(true); setTimeout(() => setGekopieerd(false), 2000); }).catch(() => {});
  return (
    <div className="max-w-full rounded-2xl rounded-tl-sm border border-line bg-white px-4 py-3">
      {bericht.tekst ? <Markdown tekst={bericht.tekst} /> : bezig && <p className="text-sm text-muted">Even nadenken…</p>}
      {bericht.fout && (
        <p role="alert" className="mt-2 text-sm text-red-700">{bericht.tekst ? "Het antwoord is onderbroken. " : ""}
          {onOpnieuw && <button type="button" onClick={onOpnieuw} className={`underline ${FOCUS}`}>Opnieuw proberen</button>}</p>
      )}
      {!!bericht.bronnen?.length && (
        <details className="mt-3">
          <summary className={`cursor-pointer text-xs font-medium text-muted hover:text-primary ${FOCUS}`}>Hoe is dit berekend? ({bericht.bronnen.length})</summary>
          <div className="mt-2 space-y-2">{bericht.bronnen.map((b, i) => <BronBlok key={i} bron={b} />)}</div>
        </details>
      )}
      {!bezig && bericht.tekst && !bericht.fout && (
        <div className="mt-3 flex items-center gap-1.5">
          <button type="button" onClick={kopieer} className={`${KNOP} inline-flex items-center gap-1`}>{gekopieerd ? <IcoonVink /> : <IcoonKopieer />}{gekopieerd ? "Gekopieerd" : "Kopieer"}</button>
          {bericht.logId != null && <>
            <button type="button" aria-pressed={bericht.beoordeling === 1} aria-label="Goed antwoord" onClick={() => onBeoordeel(bericht.beoordeling === 1 ? 0 : 1)} className={`${KNOP} ${bericht.beoordeling === 1 ? "bg-accent" : ""}`}>👍</button>
            <button type="button" aria-pressed={bericht.beoordeling === -1} aria-label="Slecht antwoord" onClick={() => onBeoordeel(bericht.beoordeling === -1 ? 0 : -1)} className={`${KNOP} ${bericht.beoordeling === -1 ? "bg-red-100" : ""}`}>👎</button>
          </>}
        </div>
      )}
    </div>
  );
}

export function Chat() {
  const [berichten, setBerichten] = useState<ChatBericht[]>([]);
  const [invoer, setInvoer] = useState("");
  const [bezig, setBezig] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [fout, setFout] = useState<string | null>(null);
  // Enkel admins: het bereik van de vragen, de hele groep (leeg) of één arts. De server dwingt de keuze af.
  const [artsen, setArtsen] = useState<{ email: string; naam: string }[]>([]);
  const [arts, setArts] = useState("");
  const afbreken = useRef<AbortController | null>(null);
  const einde = useRef<HTMLDivElement>(null);

  useEffect(() => { einde.current?.scrollIntoView({ block: "end" }); }, [berichten, status]);
  useEffect(() => () => afbreken.current?.abort(), []);
  useEffect(() => { haalChatOpties().then((o) => setArtsen(o.admin ? o.artsen : [])).catch(() => {}); }, []);

  const wijzigLaatste = (f: (b: ChatBericht) => ChatBericht) => setBerichten((l) => l.map((b, i) => (i === l.length - 1 ? f(b) : b)));

  const stel = async (vraag: string, vorige: ChatBericht[]) => {
    const ac = new AbortController();
    afbreken.current = ac;
    setFout(null);
    setBezig(true);
    setStatus("Even nadenken…");
    setBerichten([...vorige, { rol: "gebruiker", tekst: vraag }, { rol: "assistent", tekst: "", bronnen: [] }]);
    const bijEvent = (e: ChatEvent) => {
      if (e.type === "status") setStatus(e.tekst);
      else if (e.type === "tekst") { setStatus(null); wijzigLaatste((b) => ({ ...b, tekst: b.tekst + e.delta })); }
      else if (e.type === "wis") wijzigLaatste((b) => ({ ...b, tekst: "" }));
      else if (e.type === "bron") wijzigLaatste((b) => ({ ...b, bronnen: [...(b.bronnen ?? []), e.bron] }));
      else if (e.type === "fout") { setFout(e.tekst); wijzigLaatste((b) => ({ ...b, fout: true })); }
      else if (e.type === "klaar") wijzigLaatste((b) => ({ ...b, logId: e.id, beoordeling: 0 }));
    };
    try {
      // Enkel de tekst van eerdere beurten gaat mee (niet de bronnen): de server onthoudt niets tussen vragen.
      await stelChatVraag(vraag, vorige.filter((b) => b.tekst && !b.fout).map(({ rol, tekst }) => ({ rol, tekst })), arts, ac.signal, bijEvent);
    } catch (e) {
      if (!ac.signal.aborted) {
        setFout(e instanceof ApiFout ? e.message : "Er ging iets mis. Probeer het opnieuw.");
        wijzigLaatste((b) => ({ ...b, fout: true }));
      }
    }
    setBezig(false);
    setStatus(null);
  };

  const verstuur = (tekst = invoer) => {
    const vraag = tekst.trim();
    if (!vraag || bezig) return;
    setInvoer("");
    void stel(vraag, berichten);
  };
  const opnieuw = () => {
    const laatsteVraag = [...berichten].reverse().find((b) => b.rol === "gebruiker");
    if (!laatsteVraag || bezig) return;
    void stel(laatsteVraag.tekst, berichten.slice(0, berichten.lastIndexOf(laatsteVraag)));
  };
  const stop = () => afbreken.current?.abort();
  const beoordeel = (index: number, waarde: -1 | 0 | 1) => {
    const id = berichten[index].logId;
    if (id == null) return;
    setBerichten((l) => l.map((b, i) => (i === index ? { ...b, beoordeling: waarde } : b)));
    beoordeelChat(id, waarde).catch(() => setFout("De beoordeling kon niet bewaard worden."));
  };

  const leeg = berichten.length === 0;
  // Het invoervenster: één kaart met het veld, het bereik (admins) en de knop. Leeg scherm: centraal; met gesprek: onderaan vastgeplakt.
  const invoerkaart = (
    <form onSubmit={(e) => { e.preventDefault(); verstuur(); }}
      className="rounded-2xl border border-line bg-white p-4 shadow-sm focus-within:border-primary/50 focus-within:ring-2 focus-within:ring-primary/10">
      <textarea className="block min-h-[4.5rem] w-full resize-none bg-transparent text-sm text-primary placeholder:text-muted focus:outline-none" rows={3}
        value={invoer} maxLength={4000} aria-label="Je vraag" placeholder={berichten.length === 0 ? "Stel een vraag, bv. wat is de gemiddelde leeftijd van mijn patiënten?" : "Stel een vervolgvraag of begin een nieuw gesprek"}
        onChange={(e) => setInvoer(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); verstuur(); } }} />
      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
        <span className="text-xs text-muted">Enter om te versturen, Shift+Enter voor een nieuwe regel</span>
        {bezig ? <button type="button" onClick={stop} className={`${KNOP} px-5 py-2.5`}>Stop</button>
          : <button type="submit" disabled={!invoer.trim()} className={KNOP_ACCENT}>Verstuur</button>}
      </div>
    </form>
  );

  return (
    <Kader>
      <div className="mx-auto max-w-3xl">
        <h1 className="text-2xl font-semibold tracking-tight text-primary">Chat met je data</h1>
        <p className="mt-2 text-sm text-muted">
          Stel vragen in gewone taal over de ingrepen en operatieverslagen van je groep. Cijfers komen rechtstreeks uit de database; onder elk antwoord zie je hoe ze berekend zijn.
          Vragen en antwoorden worden bewaard voor kwaliteitscontrole en zijn zichtbaar voor beheerders: typ geen namen of patiëntnummers.
        </p>

        {artsen.length > 0 && (
          <label className="mt-5 inline-flex items-center gap-2 whitespace-nowrap text-sm font-medium text-primary">Bereik (beheerder)
            <select className={`${SELECT} w-auto min-w-48 max-w-72 py-1.5`} value={arts} onChange={(e) => setArts(e.target.value)} aria-label="Bereik van de vragen">
              <option value="">Hele groep</option>
              {artsen.map((a) => <option key={a.email} value={a.email}>{a.naam}</option>)}
            </select>
          </label>
        )}

        {leeg ? (
          <section aria-label="Nieuwe vraag" className="mt-8">
            {invoerkaart}
            <div className="mt-6">
              <p className="text-sm font-medium text-primary">Probeer bijvoorbeeld</p>
              <ul className="mt-2 flex flex-col items-start gap-2">{VOORBEELDEN.map((v) => (
                <li key={v}><button type="button" onClick={() => verstuur(v)} className={`rounded-full px-4 py-2 text-left text-sm text-primary ring-1 ring-line hover:bg-surface ${FOCUS}`}>{v}</button></li>
              ))}</ul>
            </div>
          </section>
        ) : (
          <section aria-label="Gesprek" className="mt-8">
            <div className="space-y-4" aria-live="polite">
              {berichten.map((b, i) => b.rol === "gebruiker" ? (
                <div key={i} className="flex justify-end"><p className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-tr-sm bg-accent px-4 py-2.5 text-sm text-accent-ink">{b.tekst}</p></div>
              ) : (
                <Antwoord key={i} bericht={b} bezig={bezig && i === berichten.length - 1} onBeoordeel={(w) => beoordeel(i, w)}
                  onOpnieuw={i === berichten.length - 1 ? opnieuw : undefined} />
              ))}
              {status && <p role="status" className="flex items-center gap-2 text-xs text-muted"><Spinner className="h-4 w-4" />{status}</p>}
              {fout && !berichten[berichten.length - 1]?.fout && <p role="alert" className="text-sm text-red-700">{fout}</p>}
              <div ref={einde} />
            </div>
            <div className="sticky bottom-4 mt-6 space-y-2">
              {invoerkaart}
              {!bezig && <button type="button" onClick={() => { setBerichten([]); setFout(null); }} className={`text-xs text-muted underline ${FOCUS}`}>Nieuw gesprek</button>}
            </div>
          </section>
        )}
      </div>
    </Kader>
  );
}
