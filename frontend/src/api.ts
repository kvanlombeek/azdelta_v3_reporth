import type { GenAntwoord } from "./formulieren/generiek";
import type { OntslagAntwoord, OntslagenAntwoord, OntslagWaarden, DagOverzicht, GemarkeerdeIngrepenAntwoord, ChatEvent, ChatFilters, ChatIndex, ChatLogboekAntwoord, ChatBericht, DemoPatient, BerekenVerzoek, DetailformulierAntwoord, BrievenOverzichtAntwoord, BriefAntwoord, OpslagVerzoek, Catalogus, IngrepenAntwoord, JaarDagIngreep, Jaaroverzicht, NieuwePatientVerzoek, PatientZoekAntwoord, PlanningAntwoord, ProcedureAntwoord, RizivResultaat, TarificatieAntwoord, Voorstel } from "./types";

export class ApiFout extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

const FOUTTEKSTEN: Record<number, string> = {
  403: "Je hebt geen toegang tot deze pagina.",
  404: "Deze ingreep werd niet gevonden, of je hebt er geen toegang toe.",
  409: "De planning is ondertussen gewijzigd. Ga terug naar de planning en open de ingreep opnieuw.",
  503: "De database is even niet bereikbaar. Probeer het zo meteen opnieuw.",
};

// `behoudPagina`: bij een verlopen sessie niet naar het aanmeldscherm sturen (dan gaat wat de arts intikte verloren) maar een fout geven.
async function haal<T>(url: string, signal?: AbortSignal, body?: unknown, methode?: "POST" | "PUT" | "DELETE", behoudPagina = false): Promise<T> {
  let r: Response;
  try {
    r = await fetch(url, {
      method: methode ?? (body === undefined ? "GET" : "POST"),
      headers: { Accept: "application/json", ...(body !== undefined && { "Content-Type": "application/json" }) },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (e) {
    if (signal?.aborted) throw e;
    throw new ApiFout(0, "Geen verbinding met de server. Controleer je internetverbinding.");
  }
  if (r.status === 401) {
    if (behoudPagina) throw new ApiFout(401, "Je sessie is verlopen.");
    window.location.href = "/aanmelden";
    return new Promise(() => {}); // pagina wordt verlaten
  }
  if (!r.ok) {
    // Bij 422 (ongeldige invoer) en bij opslaan (503) geeft de server zelf de boodschap.
    const detail = (await r.json().catch(() => null))?.detail;
    const tekst = typeof detail === "string" && (r.status === 422 || r.status === 429 || methode === "PUT" || methode === "DELETE" || (methode === "POST" && r.status === 503)) ? detail : undefined;
    throw new ApiFout(r.status, tekst ?? FOUTTEKSTEN[r.status] ?? "Er ging iets mis. Probeer het opnieuw.");
  }
  return r.json();
}

export const haalNieuweTarificatie = (patientId: string, hash: string) =>
  haal<TarificatieAntwoord>(`/api/tarificatie/nieuw/${encodeURIComponent(patientId)}/${encodeURIComponent(hash)}`);

export const haalBestaandeTarificatie = (ingreepId: number) => haal<TarificatieAntwoord>(`/api/tarificatie/ingreep/${ingreepId}`);

export const haalPlanning = (week: string, arts: string, onthouden: string) =>
  haal<PlanningAntwoord>(`/api/planning?${new URLSearchParams({ ...(week && { week }), ...(arts && { arts }), ...(onthouden && { onthouden }) })}`);

export const haalJaaroverzicht = (arts: string) =>
  haal<{ arts_email: string | null; overzicht: Jaaroverzicht | null }>(`/api/jaaroverzicht?${new URLSearchParams({ arts })}`);

export const haalJaarDag = (datum: string, arts: string) =>
  haal<{ datum: string; ingrepen: JaarDagIngreep[]; verborgen: number }>(`/api/jaaroverzicht/dag?${new URLSearchParams({ datum, arts })}`);

export const haalGemarkeerdeIngrepen = (arts: string, onthouden: string) =>
  haal<GemarkeerdeIngrepenAntwoord>(`/api/gemarkeerde-ingrepen?${new URLSearchParams({ arts, onthouden })}`);
export const haalOntslagen = (arts: string, afgewerkt: boolean) =>
  haal<OntslagenAntwoord>(`/api/ontslagen?${new URLSearchParams({ arts, ...(afgewerkt && { afgewerkt: "true" }) })}`);
export const haalOntslagenAantal = (arts: string) =>
  haal<{ aantal: number; groep: boolean; arts: string | null; oudste_dagen: number | null }>(`/api/ontslagen/aantal?${new URLSearchParams({ arts })}`);
export const haalOntslag = (opnameId: string) => haal<OntslagAntwoord>(`/api/ontslag/${encodeURIComponent(opnameId)}`);
export const bewaarOntslag = (opnameId: string, ontslagDatum: string, details: OntslagWaarden) =>
  haal<{ opname_id: string }>(`/api/ontslag/${encodeURIComponent(opnameId)}`, undefined, { ontslag_datum: ontslagDatum, details }, "PUT", true);
export const haalDagoverzicht = (datum: string) => haal<DagOverzicht>(`/api/dagoverzicht?${new URLSearchParams({ datum })}`);

export const annuleerPlanning = (patientId: string, planningHash: string, reden: string) =>
  haal<{ ok: boolean }>("/api/planning/annuleren", undefined, { patient_id: patientId, planning_hash: planningHash, reden }, "POST");

export const haalGebruiker = () => haal<{ name: string; demo?: boolean }>("/auth/me");

export const haalDemoPatienten = () => haal<{ patienten: DemoPatient[] }>("/api/demo/patienten");

export const startDemoPatient = (nr: number) =>
  haal<{ patient_id: string; planning_hash: string }>(`/api/demo/start/${nr}`, undefined, {}, "POST");

export const haalProcedures = (q: string, domein: string, voorkeur: string, sorteer: string, signal: AbortSignal) =>
  haal<ProcedureAntwoord>(`/api/procedures?${new URLSearchParams({ q, domein, voorkeur, sorteer, k: "10" })}`, signal);

export const zoekRiziv = (q: string, verblijf: string, signal: AbortSignal) =>
  haal<{ resultaten: RizivResultaat[] }>(`/api/nomenclatuur/zoeken?${new URLSearchParams({ q, verblijf })}`, signal);

export const haalCatalogus = () => haal<Catalogus>("/api/procedures/catalogus");

export const berekenTarificatie = (verzoek: BerekenVerzoek, signal: AbortSignal) =>
  haal<Voorstel>("/api/tarificatie/berekenen", signal, verzoek);

export const haalIngrepen = (filters: Record<string, string>, signal: AbortSignal) =>
  haal<IngrepenAntwoord>(`/api/ingrepen?${new URLSearchParams(Object.entries(filters).filter(([, w]) => w))}`, signal);

export const zoekPatient = (patientId: string, signal: AbortSignal) =>
  haal<PatientZoekAntwoord>(`/api/patienten/${encodeURIComponent(patientId)}`, signal);

export const maakPatient = (verzoek: NieuwePatientVerzoek) =>
  haal<{ patient_id: string; planning_hash: string }>("/api/patienten", undefined, verzoek, "POST");

export const startNieuweIngreep = (patientId: string) =>
  haal<{ patient_id: string; planning_hash: string }>(`/api/patienten/${encodeURIComponent(patientId)}/nieuwe-ingreep`, undefined, undefined, "POST");

export const haalDetailformulier = (formulier: string, ingreepId: number) => haal<DetailformulierAntwoord>(`/api/detailformulier/${formulier}/${ingreepId}`);

// Opslaan: geeft het ingreep_id terug. Nieuwe ingreep vanuit de planning (patient_id + hash) of bijwerken van een bestaande.
export const bewaarNieuweTarificatie = (verzoek: OpslagVerzoek, patientId: string, planningHash: string) =>
  haal<{ ingreep_id: number }>("/api/tarificatie/opslaan", undefined, { ...verzoek, patient_id: patientId, planning_hash: planningHash }, "POST");

export const bewaarBestaandeTarificatie = (verzoek: OpslagVerzoek, ingreepId: number) =>
  haal<{ ingreep_id: number }>(`/api/tarificatie/ingreep/${ingreepId}`, undefined, verzoek, "PUT");

export const bewaarDetailformulier = (formulier: string, ingreepId: number, details: Record<string, string | string[]>) =>
  haal<{ ingreep_id: number }>(`/api/detailformulier/${formulier}/${ingreepId}`, undefined, { details }, "POST");

// Detailformulier van een procedure die nog niet bewaard is (popup "Details" in de tarificatie): zonder ingreep, zonder bewaarde details.
export const haalDetailformulierVoor = (formulier: string, procedureKey: string) =>
  haal<DetailformulierAntwoord>(`/api/detailformulier-voor/${formulier}?${new URLSearchParams({ procedure_key: procedureKey })}`);
export const haalGeneriekFormulierVoor = (procedureKey: string) =>
  haal<GenAntwoord>(`/api/generic-formulier-voor?${new URLSearchParams({ procedure_key: procedureKey })}`);

// Generiek detailformulier: de velden komen per procedure uit de database.
export const haalGeneriekFormulier = (ingreepId: number) => haal<GenAntwoord>(`/api/generic-formulier/${ingreepId}`);

export const bewaarGeneriekFormulier = (ingreepId: number, details: Record<string, string | string[] | boolean | number>) =>
  haal<{ ingreep_id: number }>(`/api/generic-formulier/${ingreepId}`, undefined, { details }, "POST");

export const verwijderIngreep = (ingreepId: number) => haal<{ ingreep_id: number }>(`/api/ingrepen/${ingreepId}`, undefined, undefined, "DELETE");

// Brief: GET geeft de bestaande brief en de volledige prompt (zonder het model aan te roepen); POST laat het model schrijven; PUT bewaart.
export const haalBrieftekst = (ingreepId: number) => haal<{ tekst: string; datum: string }>(`/api/brief/${ingreepId}/tekst`);
export const haalBrief = (ingreepId: number) => haal<BriefAntwoord>(`/api/brief/${ingreepId}`);

export const genereerBrief = (ingreepId: number) =>
  haal<{ brief: string; prompt: string }>(`/api/brief/${ingreepId}/genereren`, undefined, {}, "POST");

// Opslaan van de brief is idempotent (dezelfde tekst opnieuw bewaren verandert niets): bij een tijdelijke fout (geen verbinding, 5xx)
// volgen automatisch twee nieuwe pogingen. Een verlopen sessie of ongeldige invoer wordt niet herhaald.
const pauze = (ms: number) => new Promise((klaar) => setTimeout(klaar, ms));
export async function bewaarBrief(ingreepId: number, tekst: string, origineel: string | null): Promise<{ ingreep_id: number }> {
  const POGINGEN = 3;
  for (let poging = 1; ; poging++) {
    try {
      return await haal<{ ingreep_id: number }>(`/api/brief/${ingreepId}`, undefined, { tekst, origineel }, "PUT", true);
    } catch (e) {
      const tijdelijk = e instanceof ApiFout && (e.status === 0 || e.status >= 500);
      if (!tijdelijk || poging === POGINGEN) throw e;
      await pauze(800 * poging);
    }
  }
}

export const haalBrievenOverzicht = (filters: Record<string, string>, signal: AbortSignal) =>
  haal<BrievenOverzichtAntwoord>(`/api/brieven-overzicht?${new URLSearchParams(Object.entries(filters).filter(([, w]) => w))}`, signal);

// Chat met je data. De vraag komt als stroom JSON-regels (NDJSON): elke regel is een `ChatEvent`.
export async function stelChatVraag(
  vraag: string, geschiedenis: Pick<ChatBericht, "rol" | "tekst">[], arts: string, signal: AbortSignal, bijEvent: (e: ChatEvent) => void
): Promise<void> {
  let r: Response;
  try {
    r = await fetch("/api/chat/vraag", {
      method: "POST", signal, headers: { "Content-Type": "application/json", Accept: "application/x-ndjson" },
      body: JSON.stringify({ vraag, geschiedenis, arts: arts || null }),
    });
  } catch (e) {
    if (signal.aborted) throw e;
    throw new ApiFout(0, "Geen verbinding met de server. Controleer je internetverbinding.");
  }
  if (r.status === 401) throw new ApiFout(401, "Je sessie is verlopen. Meld je opnieuw aan; je vraag blijft hier staan.");
  if (!r.ok || !r.body) {
    const detail = (await r.json().catch(() => null))?.detail;
    throw new ApiFout(r.status, typeof detail === "string" ? detail : FOUTTEKSTEN[r.status] ?? "Er ging iets mis. Probeer het opnieuw.");
  }
  const lezer = r.body.getReader();
  const decoder = new TextDecoder();
  let rest = "";
  for (;;) {
    const { done, value } = await lezer.read();
    rest += decoder.decode(value, { stream: !done });
    const regels = rest.split("\n");
    rest = regels.pop() ?? "";
    for (const regel of regels) if (regel.trim()) bijEvent(JSON.parse(regel) as ChatEvent);
    if (done) break;
  }
  if (rest.trim()) bijEvent(JSON.parse(rest) as ChatEvent);
}

export const beoordeelChat = (id: number, waarde: -1 | 0 | 1) =>
  haal<{ ok: boolean }>("/api/chat/beoordeling", undefined, { id, waarde }, "POST", true);

// Het cohort als Excel-bestand: de browser bewaart het zoals de server het benoemt.
export async function downloadChatExcel(naam: string, filters: ChatFilters, metBrief: boolean, metPatientnummer: boolean): Promise<void> {
  let r: Response;
  try {
    r = await fetch("/api/chat/excel", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ naam, filters, met_brief: metBrief, met_patientnummer: metPatientnummer }),
    });
  } catch {
    throw new ApiFout(0, "Geen verbinding met de server. Controleer je internetverbinding.");
  }
  if (!r.ok) throw new ApiFout(r.status, FOUTTEKSTEN[r.status] ?? "De Excel kon niet gemaakt worden.");
  const bestand = r.headers.get("Content-Disposition")?.match(/filename="([^"]+)"/)?.[1] ?? "cohort.xlsx";
  const url = URL.createObjectURL(await r.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = bestand;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

export const haalChatLogboek = (filters: Record<string, string>, signal: AbortSignal) =>
  haal<ChatLogboekAntwoord>(`/api/chat/logboek?${new URLSearchParams(Object.entries(filters).filter(([, w]) => w))}`, signal);
export const haalChatIndex = () => haal<ChatIndex>("/api/chat/index");
export const indexeerBrieven = () => haal<ChatIndex & { verwerkt: number; mislukt: number }>("/api/chat/indexeer?aantal=200", undefined, {}, "POST");
export const haalChatOpties = () => haal<{ admin: boolean; artsen: { email: string; naam: string }[] }>("/api/chat/opties");
