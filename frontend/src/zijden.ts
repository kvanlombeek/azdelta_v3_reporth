import type { Procedure, Selectie } from "./types";

// Eén gekozen rij = één procedure aan één zijde. Een bilaterale ingreep is dus dezelfde procedure twee keer onder elkaar:
// één keer links en één keer rechts, elk met een eigen detailformulier. "Geen": lateraliteit niet van toepassing.
export type Zijde = "Links" | "Rechts" | "Geen";
export const STRALEN = [1, 2, 3, 4, 5];

export type Gekozen = {
  id: string; // uniek per rij (dezelfde procedure kan twee keer voorkomen)
  procedure: Procedure;
  zijde: Zijde | null; // null = nog niet gekozen
  stralen: number[]; // niet meer te kiezen in de tarificatie (de arts vult ze in het detailformulier in); enkel nog bewaard voor bestaande ingrepen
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
