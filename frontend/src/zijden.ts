import type { Procedure, ProcedureDetails, Selectie } from "./types";

// Eén gekozen rij = één procedure aan één zijde. Een bilaterale ingreep is dus dezelfde procedure twee keer onder elkaar:
// één keer links en één keer rechts, elk met een eigen detailformulier. "Geen": lateraliteit niet van toepassing.
export type Zijde = "Links" | "Rechts" | "Geen";
export const STRALEN = [1, 2, 3, 4, 5];

export type Gekozen = {
  id: string; // uniek per rij (dezelfde procedure kan twee keer voorkomen)
  procedure: Procedure;
  zijde: Zijde | null; // null = nog niet gekozen
  stralen: number[]; // te kiezen enkel bij `procedure.straalkeuze` (knipmesvinger, hamerteen/klauwteen); bij andere procedures enkel bewaard voor bestaande ingrepen
};

// SNOMED-codes van de lateraliteit (zie app/tarificatie.py).
const LINKS = "7771000";
const RECHTS = "24028007";
const BILATERAAL = "51440002";
const NIET_VAN_TOEPASSING = "24847006";

let teller = 0;
const nieuwId = () => `rij${++teller}`;

/** De zijden die de lateraliteit bovenaan aanduidt. */
export function kopZijden(kop: string): Zijde[] {
  if (kop === LINKS) return ["Links"];
  if (kop === RECHTS) return ["Rechts"];
  if (kop === BILATERAAL) return ["Links", "Rechts"];
  return [];
}

export const isNietVanToepassing = (kop: string) => kop === NIET_VAN_TOEPASSING;

/** Een nieuwe procedure: één rij per zijde van de lateraliteit bovenaan (bilateraal = twee rijen), anders één rij zonder zijde. */
export function nieuweKeuzes(procedure: Procedure, kop: string): Gekozen[] {
  const zijden: (Zijde | null)[] = isNietVanToepassing(kop) ? ["Geen"] : kopZijden(kop).length ? kopZijden(kop) : [null];
  return zijden.map((zijde) => ({ id: nieuwId(), procedure, zijde, stralen: [] }));
}

/** Dezelfde procedure aan de andere zijde (of zonder zijde als de eerste er geen heeft). */
export function andereZijde(g: Gekozen): Gekozen {
  const zijde: Zijde | null = g.zijde === "Links" ? "Rechts" : g.zijde === "Rechts" ? "Links" : null;
  return { id: nieuwId(), procedure: g.procedure, zijde, stralen: [] };
}

/** De zijde zoals ze bewaard wordt: bij "niet van toepassing" bovenaan is het altijd "Geen". */
export function zijdeVan(g: Gekozen, kop: string): Zijde | null {
  return isNietVanToepassing(kop) ? "Geen" : g.zijde;
}

/** Melding als de keuze nog onvolledig is, anders null. */
export function foutmelding(g: Gekozen, kop: string): string | null {
  if (!zijdeVan(g, kop)) return "Kies links, rechts of n.v.t.";
  if (g.procedure.straalkeuze && g.stralen.length === 0) return "Duid minstens één straal aan.";
  return null;
}

/** Het formaat van de server: per procedure de (zijde, straal)-lijst, samengevoegd uit de rijen. */
export function procedureSelecties(lijst: Gekozen[], kop: string): { procedure_key: string; selecties: Selectie[] }[] {
  const per = new Map<string, Selectie[]>();
  for (const g of lijst) {
    const zijde = zijdeVan(g, kop);
    if (!zijde) continue;
    const sel = per.get(g.procedure.procedure_key) ?? [];
    // Een bestaande ingreep houdt haar stralen; zonder stralen wordt de hoofdcode één keer per zijde aangerekend.
    const nieuw = g.procedure.verschillende_stralen && g.stralen.length ? g.stralen.map((straal) => ({ zijde, straal })) : [{ zijde, straal: null }];
    for (const s of nieuw) if (!sel.some((x) => x.zijde === s.zijde && x.straal === s.straal)) sel.push(s);
    per.set(g.procedure.procedure_key, sel);
  }
  return [...per].map(([procedure_key, selecties]) => ({ procedure_key, selecties }));
}

/** De opgeslagen (zijde, straal)-rijen van een procedure terug naar gekozen rijen: één per zijde. */
export function gekozenUitSelecties(procedure: Procedure, selecties: Selectie[]): Gekozen[] {
  const zijden = [...new Set(selecties.map((s) => s.zijde))] as Zijde[];
  return zijden.map((zijde) => ({
    id: nieuwId(), procedure, zijde,
    stralen: selecties.filter((s) => s.zijde === zijde && s.straal).map((s) => s.straal as number),
  }));
}

// --- Detailformulier en snelle notitie per rij (popups "Details" en "Snelle notitie") ---

export type Details = Record<string, string | string[] | boolean | number>;
/** Wat de arts bij één rij invulde. `formulier` is het formulier waarvoor de details gelden: wijzigt de procedure van formulier, dan tellen ze niet meer. */
export type RijInhoud = { formulier: string | null; details: Details | null; notitie: string };
export type Inhoud = Record<string, RijInhoud>; // per rij-id

export const heeftDetails = (i: RijInhoud | undefined, formulier: string | null): boolean =>
  !!i && !!formulier && i.formulier === formulier && !!i.details && Object.keys(i.details).length > 0;
export const heeftInhoud = (i: RijInhoud | undefined, formulier: string | null): boolean => heeftDetails(i, formulier) || !!i?.notitie.trim();

/** De opgeslagen details en notities terug bij hun rij (procedure + zijde). */
export function inhoudUitOpslag(rijen: Gekozen[], opgeslagen: ProcedureDetails[] | undefined): Inhoud {
  const uit: Inhoud = {};
  for (const e of opgeslagen ?? []) {
    const rij = rijen.find((g) => g.procedure.procedure_key === e.procedure_key && g.zijde === e.zijde);
    if (rij) uit[rij.id] = { formulier: e.formulier, details: e.details, notitie: e.notitie ?? "" };
  }
  return uit;
}

/** Wat met het opslaan meegaat: per rij met details of een notitie. Details van een ander formulier dan dat van de procedure vallen weg. */
export function procedureDetails(rijen: Gekozen[], inhoud: Inhoud, kop: string, formulierVan: (g: Gekozen) => string | null): ProcedureDetails[] {
  const uit: ProcedureDetails[] = [];
  for (const g of rijen) {
    const zijde = zijdeVan(g, kop);
    const i = inhoud[g.id];
    if (!zijde || !i) continue;
    const formulier = formulierVan(g);
    const details = heeftDetails(i, formulier) ? i.details : null;
    const notitie = i.notitie.trim() || null;
    if (details || notitie) uit.push({ procedure_key: g.procedure.procedure_key, zijde, formulier: details ? formulier : null, details, notitie });
  }
  return uit;
}
