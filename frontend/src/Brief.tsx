import { useEffect, useRef, useState } from "react";
import { ApiFout, bewaarBrief, genereerBrief, haalBrief } from "./api";
import { Kader } from "./Kader";
import { Laden } from "./Spinner";
import { IcoonOpslaan, KNOP_ACCENT } from "./Icoon";
import { Uitklapknop } from "./velden";
import type { BriefAntwoord, BriefBlok, BriefItem, BriefRij } from "./types";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";
const KNOP = `inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-primary ring-1 ring-line hover:bg-surface disabled:cursor-not-allowed disabled:opacity-40 ${FOCUS}`;
const datum = (iso: string | null | undefined) => (iso ? iso.split("-").reverse().join("/") : "");

type Toestand = { soort: "laden" } | { soort: "fout"; bericht: string } | { soort: "klaar"; data: BriefAntwoord };

export function BriefPagina({ id }: { id: number }) {
  const [toestand, setToestand] = useState<Toestand>({ soort: "laden" });
  const [poging, setPoging] = useState(0);

  useEffect(() => {
    let geannuleerd = false;
    setToestand({ soort: "laden" });
    haalBrief(id)
      .then((data) => !geannuleerd && setToestand({ soort: "klaar", data }))
      .catch((e: unknown) => !geannuleerd && setToestand({ soort: "fout", bericht: e instanceof ApiFout ? e.message : "Er ging iets mis." }));
    return () => { geannuleerd = true; };
  }, [id, poging]);

  return (
    <Kader breed>
      {toestand.soort === "laden" && <p className="py-20 text-center text-sm text-muted">Brief ophalen…</p>}
      {toestand.soort === "fout" && (
        <div className="mx-auto max-w-md rounded-xl bg-white p-8 shadow-sm ring-1 ring-line">
          <h1 className="text-lg font-semibold text-primary">Brief niet beschikbaar</h1>
          <p className="mt-2 text-sm text-muted">{toestand.bericht}</p>
          <div className="mt-6 flex gap-3">
            <a href="/ingrepen" className={`rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white hover:opacity-90 ${FOCUS}`}>Naar ingrepen</a>
            <button onClick={() => setPoging((p) => p + 1)} className={KNOP}>Opnieuw proberen</button>
          </div>
        </div>
      )}
      {toestand.soort === "klaar" && <BriefScherm data={toestand.data} />}
    </Kader>
  );
}

function BriefScherm({ data }: { data: BriefAntwoord }) {
  const { ingreep } = data;
  const [tekst, setTekst] = useState(data.bestaande_brief?.tekst ?? "");
  const [bewaard, setBewaard] = useState(data.bestaande_brief?.tekst ?? ""); // wat in de database staat
  const [origineel, setOrigineel] = useState<string | null>(null); // AI-tekst van een nieuwe generatie, nog niet bewaard
  const [prompt, setPrompt] = useState(data.prompt);
  // Zonder bewaarde brief start het genereren meteen (één keer per bezoek aan het scherm).
  const automatisch = !data.bestaande_brief?.tekst && data.kan_genereren;
  const [bezig, setBezig] = useState<"genereren" | "opslaan" | null>(automatisch ? "genereren" : null);
  const gestart = useRef(false);
  const [bevestig, setBevestig] = useState(false);
  const [fout, setFout] = useState<string | null>(null);
  const [klembord, setKlembord] = useState<"gekopieerd" | "mislukt" | null>(null); // resultaat van de laatste kopieeractie
  const [foutStatus, setFoutStatus] = useState<number | null>(null); // HTTP-status van de laatste opslagfout (401 = sessie verlopen)
  const [klaar, setKlaar] = useState(false); // popup na het opslaan
  const gewijzigd = tekst !== bewaard;

  // Een niet-bewaarde brief gaat niet verloren door per ongeluk te sluiten.
  useEffect(() => {
    if (!gewijzigd) return;
    const stop = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", stop);
    return () => window.removeEventListener("beforeunload", stop);
  }, [gewijzigd]);

  const genereer = () => {
    setBevestig(false);
    setBezig("genereren");
    setFout(null);
    genereerBrief(ingreep.ingreep_id)
      .then((r) => { setTekst(r.brief); setOrigineel(r.brief); setPrompt(r.prompt); })
      .catch((e: unknown) => setFout(e instanceof Error ? e.message : "De brief kon niet worden gemaakt."))
      .finally(() => setBezig(null));
  };
  useEffect(() => {
    if (!automatisch || gestart.current) return;
    gestart.current = true;
    genereer();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  // De brief wordt in het patiëntendossier geplakt, dus pas na een geslaagd opslaan naar het klembord. Browsers eisen dat het kopiëren
  // vanuit de klik start: daarom geven we het klembord nu al een belofte (ClipboardItem) die de tekst pas oplevert als het opslaan gelukt is.
  // Mislukt het opslaan, dan blijft het klembord ongemoeid. Zonder ClipboardItem (oudere browsers) kopiëren we na het opslaan.
  const kopieerNaOpslaan = (opslaan: Promise<unknown>): Promise<boolean> => {
    const nu = tekst;
    if (typeof ClipboardItem !== "undefined" && navigator.clipboard?.write) {
      const blob = opslaan.then(() => new Blob([nu], { type: "text/plain" }));
      return navigator.clipboard.write([new ClipboardItem({ "text/plain": blob })]).then(() => true, () => false);
    }
    return opslaan.then(() => navigator.clipboard.writeText(nu)).then(() => true, () => false);
  };
  const kopieerNu = (): Promise<boolean> => // enkel voor een opgeslagen brief (de knop in de popup)
    navigator.clipboard.writeText(bewaard).then(() => true, () => false).then((ok) => { setKlembord(ok ? "gekopieerd" : "mislukt"); return ok; });
  const bewaar = () => {
    setBezig("opslaan");
    setFout(null);
    setFoutStatus(null);
    setKlembord(null);
    const opslaan = bewaarBrief(ingreep.ingreep_id, tekst, origineel);
    const kopie = kopieerNaOpslaan(opslaan);
    opslaan
      .then(async () => {
        setBewaard(tekst);
        setOrigineel(null);
        setKlembord((await kopie) ? "gekopieerd" : "mislukt"); // de popup toont of het kopiëren gelukt is
        setKlaar(true);
      })
      .catch((e: unknown) => {
        console.warn(e);
        const status = e instanceof ApiFout ? e.status : null;
        setFoutStatus(status);
        // De boodschap van de server (ongeldige invoer, geen toegang, geen verbinding) als ze bruikbaar is; anders een algemene melding.
        const eigen = e instanceof ApiFout && (status === 0 || status === 401 || status === 403 || status === 404 || status === 422);
        setFout(eigen ? (e as ApiFout).message : "Er ging iets mis bij het opslaan.");
      })
      .finally(() => setBezig(null));
  };

  return (
    <div>
      <a href="/ingrepen" className={`text-sm font-medium text-primary hover:underline ${FOCUS}`}>‹ Terug naar ingrepen</a>
      <h1 className="mt-2 text-2xl font-semibold tracking-tight text-primary">Brief</h1>
      <p className="mt-1 text-sm text-muted">
        Ingreep {ingreep.ingreep_id} · {datum(ingreep.datum)} · patiënt {ingreep.patient_id}
        {ingreep.arts && ` · ${ingreep.arts}`}{ingreep.domein && ` · ${ingreep.domein}`}
      </p>

      {data.waarschuwingen.length > 0 && (
        <ul role="status" className="mt-4 space-y-1 rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-900 ring-1 ring-amber-200">
          {data.waarschuwingen.map((w) => <li key={w}>⚠ {w}</li>)}
        </ul>
      )}

      <section className="mt-4 rounded-xl border border-line bg-white p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-semibold">Brief</h2>
          {data.bestaande_brief && <span className="text-xs text-muted">Bewaard op {datum(data.bestaande_brief.datum)}</span>}
        </div>
        {tekst === "" && bezig !== "genereren" && (
          <p className="mt-3 text-sm text-muted">Nog geen brief. Controleer eerst hieronder wat het AI-model krijgt, en klik dan op “Genereer brief”.</p>
        )}
        {bezig === "genereren" && <Draaier />}
        <textarea
          aria-label="Brieftekst" value={tekst} onChange={(e) => { setTekst(e.target.value); setKlembord(null); }} disabled={bezig === "genereren"} hidden={bezig === "genereren" && tekst === ""} rows={tekst === "" ? 4 : 24}
          className={`mt-3 block w-full rounded-lg border border-line bg-white px-3 py-2 font-mono text-sm leading-relaxed ${FOCUS} disabled:opacity-50`}
        />
        <div className="mt-3 flex flex-wrap items-center gap-3">
          {bevestig ? (
            <>
              <span className="text-sm">De huidige tekst wordt vervangen.</span>
              <button type="button" onClick={genereer} className={KNOP}>Ja, genereer opnieuw</button>
              <button type="button" onClick={() => setBevestig(false)} className="text-sm text-muted hover:text-primary">Annuleren</button>
            </>
          ) : (
            <button type="button" disabled={!data.kan_genereren || bezig !== null} onClick={() => (tekst.trim() ? setBevestig(true) : genereer())} className={tekst.trim() ? KNOP : KNOP_ACCENT}>
              {bezig === "genereren" ? "Brief wordt gemaakt…" : tekst.trim() ? "Genereer opnieuw" : "Genereer brief"}
            </button>
          )}
          <button type="button" disabled={!gewijzigd || tekst.trim() === "" || bezig !== null} onClick={bewaar} className={tekst.trim() && gewijzigd ? KNOP_ACCENT : KNOP}>
            <IcoonOpslaan />{bezig === "opslaan" ? "Opslaan…" : "Opslaan"}
          </button>
          {!gewijzigd && bewaard !== "" && (
            <span role="status" className={`text-sm ${klembord === "mislukt" ? "text-red-700" : "text-muted"}`}>
              {klembord === "gekopieerd" ? "Opgeslagen en gekopieerd ✓ Plak de brief nu in het patiëntendossier." : "Opgeslagen ✓"}
              {klembord === "mislukt" && " Kopiëren is mislukt: selecteer de tekst en kopieer ze zelf."}
            </span>
          )}
          {gewijzigd && tekst !== "" && bezig === null && <span className="text-sm text-amber-800">Nog niet opgeslagen</span>}
        </div>
        {fout && (
          <div role="alert" className="mt-3 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-900 ring-1 ring-red-200">
            <p className="font-medium">{foutStatus === 401 ? "Je sessie is verlopen, de brief is nog niet opgeslagen." : `${fout} De brief is nog niet opgeslagen.`}</p>
            <p className="mt-1">
              Je tekst staat nog op het scherm en is niet gekopieerd.
              {foutStatus === 401
                ? " Meld je opnieuw aan in een nieuw tabblad en klik daarna hier opnieuw op Opslaan."
                : " Klik opnieuw op Opslaan; lukt het niet, meld het dan aan Reporth met het ingreepnummer en het uur."}
            </p>
            {foutStatus === 401 && <a href="/aanmelden" target="_blank" rel="noreferrer" className={`mt-2 inline-block font-medium underline ${FOCUS}`}>Opnieuw aanmelden (nieuw tabblad)</a>}
          </div>
        )}
      </section>

      {klaar && <KlaarPopup gekopieerd={klembord === "gekopieerd"} kopieer={() => { void kopieerNu(); }} sluit={() => setKlaar(false)} />}

      <Inspectie data={data} prompt={prompt} />
    </div>
  );
}

function Draaier() {
  return <Laden tekst="De brief wordt geschreven…" detail="Dit duurt meestal enkele seconden." className="mt-3 rounded-lg bg-surface py-10 ring-1 ring-line" />;
}

// --- Inspectie: wat het AI-model krijgt ---

const TABS = ["Gegevens", "Stijl en voorbeelden", "Instructies", "Volledige prompt"] as const;
type Tab = (typeof TABS)[number];

const alleRijen = (blokken: BriefBlok[]): BriefRij[] => blokken.flatMap((b) => b.rijen ?? []);

function Inspectie({ data, prompt }: { data: BriefAntwoord; prompt: string }) {
  const rijen = alleRijen(data.blokken);
  const onvertaald = rijen.filter((r) => r.status === "onvertaald").length;
  const onbekend = rijen.filter((r) => r.status === "onbekend").length;
  const problemen = onvertaald + onbekend;
  const [open, setOpen] = useState(problemen > 0);
  const [tab, setTab] = useState<Tab>("Gegevens");
  const blok = (sleutel: string) => data.blokken.find((b) => b.sleutel === sleutel);
  const aantal = (sleutel: string) => blok(sleutel)?.items?.length ?? 0;

  return (
    <section className="mt-4 rounded-xl border border-line bg-white p-4">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">Controleer wat het AI-model krijgt</h2>
          <p className="mt-0.5 text-sm text-muted">
            {problemen > 0
              ? <span className="font-medium text-red-700">{onvertaald} niet vertaald · {onbekend} onbekend veld</span>
              : "Alle gegevens zijn vertaald."}
            {" · "}{data.tekens.toLocaleString("nl-BE")} tekens · {aantal("selflearning")} eigen brieven · {aantal("correcties")} correcties · {aantal("voorbeelden")} referentiebrieven
          </p>
        </div>
        <Uitklapknop open={open} label="inspectie van de prompt" onClick={() => setOpen((o) => !o)} />
      </div>

      {open && (
        <>
          <div role="tablist" aria-label="Onderdelen van de prompt" className="mt-4 flex gap-1 overflow-x-auto border-b border-line">
            {TABS.map((t) => (
              <button key={t} role="tab" type="button" aria-selected={tab === t} onClick={() => setTab(t)}
                className={`flex-none px-3 py-2 text-sm ${tab === t ? "border-b-2 border-primary font-semibold text-primary" : "text-muted hover:text-primary"} ${FOCUS}`}>
                {t}{t === "Gegevens" && problemen > 0 && <span className="ml-1.5 rounded-full bg-red-100 px-1.5 text-xs font-semibold text-red-700">{problemen}</span>}
              </button>
            ))}
          </div>
          <div role="tabpanel" className="mt-4">
            {tab === "Gegevens" && <Gegevens blokken={data.blokken} />}
            {tab === "Stijl en voorbeelden" && <Voorbeelden blokken={data.blokken} />}
            {tab === "Instructies" && <Instructies blokken={data.blokken} />}
            {tab === "Volledige prompt" && <Prompt prompt={prompt} />}
          </div>
        </>
      )}
    </section>
  );
}

const STATUS: Record<BriefRij["status"], { rij: string; tekst?: string }> = {
  ok: { rij: "" },
  onvertaald: { rij: "bg-red-50", tekst: "niet vertaald: het model ziet nog een code" },
  onbekend: { rij: "bg-amber-50", tekst: "onbekend veld: het model krijgt de technische naam en de ruwe waarde" },
};

function Gegevens({ blokken }: { blokken: BriefBlok[] }) {
  const met = blokken.filter((b) => b.rijen);
  return (
    <div className="space-y-6">
      <p className="text-sm text-muted">Links wat er in de database staat, rechts de tekst die het model leest. Rood of oranje: controleer dit.</p>
      {met.map((b) => (
        <div key={b.sleutel}>
          <h3 className="text-sm font-semibold text-primary">{b.titel} <span className="font-normal text-muted">· &lt;{b.tag}&gt;</span></h3>
          {b.rijen!.length === 0 ? (
            <p className="mt-1 text-sm text-muted">Geen gegevens.</p>
          ) : (
            <div className="mt-2 overflow-x-auto rounded-lg ring-1 ring-line">
              <table className="w-full text-left text-sm">
                <thead className="bg-surface text-xs uppercase tracking-wide text-muted">
                  <tr><th className="px-3 py-2 font-medium">Veld</th><th className="px-3 py-2 font-medium">Opgeslagen</th><th className="px-3 py-2 font-medium">Naar het model</th></tr>
                </thead>
                <tbody>
                  {b.rijen!.map((r, i) => (
                    <tr key={`${r.veld}-${i}`} className={`border-t border-line align-top ${STATUS[r.status].rij}`}>
                      <td className="px-3 py-1.5">{r.label}</td>
                      <td className="px-3 py-1.5 font-mono text-xs text-muted [overflow-wrap:anywhere]">{r.ruw}</td>
                      <td className="px-3 py-1.5 [overflow-wrap:anywhere]">
                        {r.ai || <span className="text-muted">–</span>}
                        {STATUS[r.status].tekst && <span className="mt-0.5 block text-xs font-medium text-red-700">{STATUS[r.status].tekst}</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

function Brieven({ items, leeg }: { items: BriefItem[]; leeg: string }) {
  if (items.length === 0) return <p className="mt-1 text-sm text-muted">{leeg}</p>;
  return (
    <div className="mt-2 divide-y divide-line rounded-lg ring-1 ring-line">
      {items.map((b, i) => (
        <details key={i} className="px-3 py-2">
          <summary className={`cursor-pointer text-sm ${FOCUS}`}>
            {b.titel ?? (b.ingreep_id ? `Ingreep ${b.ingreep_id}` : `Brief ${i + 1}`)}
            {b.datum && ` · ${datum(b.datum)}`}
            {b.reden && <span className="text-muted"> · {b.reden}</span>}
          </summary>
          <pre className="mt-2 whitespace-pre-wrap font-sans text-sm text-ink">{b.tekst}</pre>
        </details>
      ))}
    </div>
  );
}

function Voorbeelden({ blokken }: { blokken: BriefBlok[] }) {
  const stijl = blokken.find((b) => b.sleutel === "stijl");
  const correcties = blokken.find((b) => b.sleutel === "correcties")?.items ?? [];
  return (
    <div className="space-y-6">
      <div>
        <h3 className="text-sm font-semibold text-primary">Stijlbrief van de arts</h3>
        <p className="text-sm text-muted">
          {stijl?.info === "persoonlijk" ? "De persoonlijke voorbeeldbrief van deze arts." : "De arts heeft nog geen eigen voorbeeldbrief: de standaardhuisstijl wordt gebruikt."}
        </p>
        <Brieven items={[{ titel: "Stijlbrief", tekst: stijl?.tekst }]} leeg="" />
      </div>
      <div>
        <h3 className="text-sm font-semibold text-primary">Recente brieven van de arts ({blokken.find((b) => b.sleutel === "selflearning")?.items?.length ?? 0})</h3>
        <p className="text-sm text-muted">De laatste vier brieven voor dezelfde procedure, aangevuld uit hetzelfde domein.</p>
        <Brieven items={blokken.find((b) => b.sleutel === "selflearning")?.items ?? []} leeg="Geen eerdere brieven van deze arts." />
      </div>
      <div>
        <h3 className="text-sm font-semibold text-primary">Correcties van de arts ({correcties.length})</h3>
        <p className="text-sm text-muted">De nieuwste 50 aanpassingen van de arts in bewerkte brieven van dit domein.</p>
        {correcties.length === 0 ? (
          <p className="mt-1 text-sm text-muted">Geen correcties.</p>
        ) : (
          <div className="mt-2 max-h-96 overflow-auto rounded-lg ring-1 ring-line">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-surface text-xs uppercase tracking-wide text-muted">
                <tr><th className="px-3 py-2 font-medium">Brief</th><th className="px-3 py-2 font-medium">Vervangen</th><th className="px-3 py-2 font-medium">Door</th></tr>
              </thead>
              <tbody>
                {correcties.map((c, i) => (
                  <tr key={i} className="border-t border-line align-top">
                    <td className="whitespace-nowrap px-3 py-1.5 text-xs text-muted">{c.ingreep_id}</td>
                    <td className="whitespace-pre-wrap px-3 py-1.5 [overflow-wrap:anywhere]">{c.vervangen}</td>
                    <td className="whitespace-pre-wrap px-3 py-1.5 [overflow-wrap:anywhere]">{c.door}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      <div>
        <h3 className="text-sm font-semibold text-primary">Medische referentiebrieven · Contentful ({blokken.find((b) => b.sleutel === "voorbeelden")?.items?.length ?? 0})</h3>
        <p className="text-sm text-muted">Bepalen de medische correctheid, niet de stijl. Beheerd door de hoofdarts.</p>
        <Brieven items={blokken.find((b) => b.sleutel === "voorbeelden")?.items ?? []} leeg="Geen referentiebrieven gevonden." />
      </div>
    </div>
  );
}

function Instructies({ blokken }: { blokken: BriefBlok[] }) {
  return (
    <div className="space-y-4">
      {["instructies", "correcties_instructie"].map((s) => blokken.find((b) => b.sleutel === s)).filter((b): b is BriefBlok => !!b).map((b) => (
        <div key={b.sleutel}>
          <h3 className="text-sm font-semibold text-primary">{b.titel}</h3>
          <pre className="mt-2 whitespace-pre-wrap rounded-lg bg-surface p-3 font-sans text-sm text-ink ring-1 ring-line">{b.tekst}</pre>
        </div>
      ))}
    </div>
  );
}

function Prompt({ prompt }: { prompt: string }) {
  const [gekopieerd, setGekopieerd] = useState(false);
  const kopieer = () => navigator.clipboard.writeText(prompt).then(() => { setGekopieerd(true); setTimeout(() => setGekopieerd(false), 2000); }).catch(() => {});
  return (
    <div>
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-muted">Exact de tekst die naar het model gaat ({prompt.length.toLocaleString("nl-BE")} tekens).</p>
        <button type="button" onClick={kopieer} className={KNOP}>{gekopieerd ? "Gekopieerd ✓" : "Kopieer"}</button>
      </div>
      <pre className="mt-2 max-h-[40rem] overflow-auto whitespace-pre-wrap rounded-lg bg-surface p-3 font-mono text-xs leading-relaxed text-ink ring-1 ring-line">{prompt}</pre>
    </div>
  );
}

// Popup na het opslaan: eerst plakken in Hix, pas na bevestiging kan de arts terug naar de planning. Sluiten kan enkel met ✕ of "Werk verder" (niet per ongeluk via Escape of naast de popup klikken).
function KlaarPopup({ gekopieerd, kopieer, sluit }: { gekopieerd: boolean; kopieer: () => void; sluit: () => void }) {
  const [geplakt, setGeplakt] = useState(false);
  const bevestig = useRef<HTMLInputElement>(null);
  useEffect(() => { bevestig.current?.focus(); }, []);
  return (
    <div className="fixed inset-0 z-20 flex items-center justify-center bg-black/40 p-4">
      <div role="alertdialog" aria-modal="true" aria-labelledby="klaar-titel" className="relative w-full max-w-md rounded-xl bg-white p-6 shadow-lg">
        <button type="button" onClick={sluit} aria-label="Sluiten" className={`absolute right-3 top-3 rounded-md px-2 py-1 text-lg leading-none text-muted hover:bg-surface hover:text-primary ${FOCUS}`}>✕</button>
        <h2 id="klaar-titel" className="pr-8 text-lg font-semibold text-primary">✓ De brief is opgeslagen</h2>
        <div className="mt-4 rounded-lg bg-surface p-4 ring-1 ring-line">
          <p className="text-base font-semibold text-primary">Plak de brief nu in het patiëntendossier (Hix)</p>
          {gekopieerd ? (
            <p className="mt-1 text-sm">De brief staat op je klembord: ga naar Hix en plak met Ctrl+V (Cmd+V op Mac).</p>
          ) : (
            <>
              <p className="mt-1 text-sm">Kopiëren naar het klembord is mislukt. Klik op “Brief kopiëren” (of selecteer de tekst en kopieer ze zelf) en plak ze dan in Hix.</p>
              <button type="button" onClick={kopieer} className={`mt-3 ${KNOP}`}>Brief kopiëren</button>
            </>
          )}
        </div>
        <label className="mt-4 flex cursor-pointer items-start gap-3 text-sm font-medium text-primary">
          <input ref={bevestig} type="checkbox" checked={geplakt} onChange={(e) => setGeplakt(e.target.checked)} className="mt-0.5 h-5 w-5 shrink-0" />
          <span>Ik heb de brief in Hix geplakt</span>
        </label>
        <div className="mt-6 flex flex-wrap items-center justify-end gap-3">
          <button type="button" onClick={sluit} className={`rounded-md px-3 py-2 text-sm text-muted hover:bg-surface hover:text-primary ${FOCUS}`}>Werk verder</button>
          {geplakt
            ? <a href="/" className={KNOP_ACCENT}>Terug naar planning</a>
            : <span aria-disabled="true" title="Plak eerst de brief in Hix en vink hierboven aan" className="inline-flex cursor-not-allowed items-center rounded-lg bg-surface px-4 py-2 text-sm font-medium text-muted opacity-60 ring-1 ring-line">Terug naar planning</span>}
        </div>
      </div>
    </div>
  );
}
