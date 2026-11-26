// Generiek detailformulier (`_3GenericDetailForm`): de velden komen per procedure uit de database (`generic_proc`).
// De regels hieronder zijn de spiegel van app/generic_formulier.py en app/generic_regels.py: de arts krijgt live feedback,
// de server controleert bij het opslaan opnieuw en is doorslaggevend. Pas je hier iets aan, pas het daar ook aan.

export const GENERIEK = "_3GenericDetailForm";

export type Voorwaarde =
  | { veld: string; op: "is" | "isniet" | "bevat"; waarde: string }
  | { en: Voorwaarde[] }
  | { of: Voorwaarde[] }
  | { altijd: boolean };

export type GenSoort = "single_select" | "multi_select" | "textarea" | "switch" | "text" | "number";
export type GenWaarde = string | string[] | boolean | number;
export type GenWaarden = Record<string, GenWaarde>;

export type GenVeld = {
  sleutel: string;
  label: string | null;
  sectie: "diagnose" | "techniek" | "postop";
  subsectie: string | null;
  subsectie_volgorde: number | null;
  kolom: 1 | 2;
  volgorde: number | null;
  soort: GenSoort;
  verplicht: boolean;
  verplicht_als: Voorwaarde | null;
  zichtbaar_als: Voorwaarde | null;
  opties_sleutel: string | null;
  ouder: string | null;
  standaard: GenWaarde | null;
  zonder_opties: boolean;
};
export type GenOptie = { waarde: string; label: string | null; ouder_waarde: string | null; afbeelding: string | null; extra: string | null };
export type GenFormulier = { procedure_key: string | null; velden: GenVeld[]; opties: Record<string, GenOptie[]>; vrije_tekst: string };
export type GenAntwoord = {
  ingreep: { ingreep_id: number; patient_id: string; datum: string; arts: string | null };
  procedures: { procedure_key: string; naam: string | null }[];
  details: Record<string, unknown>;
  formulier: GenFormulier;
};

export const SECTIES: { sectie: GenVeld["sectie"]; titel: string }[] = [
  { sectie: "diagnose", titel: "Diagnose" },
  { sectie: "techniek", titel: "Techniek" },
  { sectie: "postop", titel: "Postop" },
];

export const isLeeg = (w: GenWaarde | undefined | null): boolean =>
  w == null || w === false || (Array.isArray(w) && w.length === 0) || (typeof w === "string" && w.trim() === "");

const tekst = (w: unknown): string => (typeof w === "boolean" ? String(w) : w == null ? "" : String(w).trim());

function termWaar(t: { veld: string; op: "is" | "isniet" | "bevat"; waarde: string }, waarden: GenWaarden): boolean {
  const huidig = waarden[t.veld];
  const aanwezig = Array.isArray(huidig)
    ? huidig.map(tekst).includes(t.waarde)
    : t.op === "bevat"
      ? tekst(huidig).split(",").map((d) => d.trim()).includes(t.waarde)
      : tekst(huidig) === t.waarde;
  return t.op === "isniet" ? !aanwezig : aanwezig;
}

export function isWaar(v: Voorwaarde | null | undefined, waarden: GenWaarden, standaard = true): boolean {
  if (!v) return standaard;
  if ("altijd" in v) return v.altijd;
  if ("veld" in v) return termWaar(v, waarden);
  if ("en" in v) return v.en.every((k) => isWaar(k, waarden));
  return v.of.some((k) => isWaar(k, waarden));
}

/** De opties die bij de waarde van het ouderveld horen; een optie zonder `ouder_waarde` geldt altijd. */
export function optiesVoor(veld: GenVeld, formulier: GenFormulier, waarden: GenWaarden): GenOptie[] {
  const lijst = (veld.opties_sleutel && formulier.opties[veld.opties_sleutel]) || [];
  if (!veld.ouder) return lijst;
  const o = waarden[veld.ouder];
  const huidig = (Array.isArray(o) ? o : isLeeg(o) ? [] : [o]).map(tekst);
  return lijst.filter((x) => x.ouder_waarde == null || huidig.includes(x.ouder_waarde));
}

/** Houdt enkel de waarden die zichtbaar zijn: een verborgen veld verliest zijn waarde, een keuze die geen optie (meer) is van haar veld ook
 *  (zo blijft een verouderde standaardwaarde of bewaarde code er niet in hangen, en houdt een keuzeveld zonder opties nooit een waarde). Spiegel van `opschonen` in generic_formulier.py. */
export function opschonen(formulier: GenFormulier, waarden: GenWaarden): GenWaarden {
  const perSleutel = new Map(formulier.velden.map((v) => [v.sleutel, v]));
  let huidig: GenWaarden = {};
  for (const [k, w] of Object.entries(waarden)) if ((perSleutel.has(k) || k === formulier.vrije_tekst) && !isLeeg(w)) huidig[k] = w;
  for (let ronde = 0; ronde < 10; ronde++) {
    const nieuw: GenWaarden = {};
    for (const [k, w0] of Object.entries(huidig)) {
      const veld = perSleutel.get(k);
      let w: GenWaarde = w0;
      if (veld) {
        if (!isWaar(veld.zichtbaar_als, huidig)) continue;
        if (veld.opties_sleutel) {
          const toegelaten = new Set(optiesVoor(veld, formulier, huidig).map((o) => o.waarde));
          if (Array.isArray(w)) w = w.filter((x) => toegelaten.has(x));
          else if (!toegelaten.has(String(w))) continue;
          if (isLeeg(w)) continue;
        }
      }
      nieuw[k] = w;
    }
    const gelijk = Object.keys(nieuw).length === Object.keys(huidig).length && Object.entries(nieuw).every(([k, w]) => JSON.stringify(huidig[k]) === JSON.stringify(w));
    huidig = nieuw;
    if (gelijk) break;
  }
  return huidig;
}

export const zichtbaar = (veld: GenVeld, waarden: GenWaarden) => isWaar(veld.zichtbaar_als, waarden);

/** Is dit veld nu verplicht? (Een schakelaar of een keuzeveld zonder opties nooit: die kan niemand invullen.) */
export const isVerplicht = (veld: GenVeld, waarden: GenWaarden) =>
  veld.soort !== "switch" && !veld.zonder_opties && (veld.verplicht || isWaar(veld.verplicht_als, waarden, false));

/** De sleutels van zichtbare verplichte velden zonder waarde. */
export function ontbrekend(formulier: GenFormulier, waarden: GenWaarden): string[] {
  return formulier.velden.filter((v) => zichtbaar(v, waarden) && isVerplicht(v, waarden) && isLeeg(waarden[v.sleutel])).map((v) => v.sleutel);
}

function normaliseer(veld: GenVeld, w: unknown): GenWaarde | undefined {
  if (w == null || w === "") return undefined;
  const lijst = (): string[] => {
    if (Array.isArray(w)) return w.map(String);
    const t = String(w).trim();
    if (t.startsWith("[")) {
      try {
        const g = JSON.parse(t);
        if (Array.isArray(g)) return g.map(String);
      } catch { /* geen JSON: gewone tekst */ }
    }
    return t.split(",").map((d) => d.trim()).filter(Boolean);
  };
  switch (veld.soort) {
    case "multi_select":
      return lijst();
    case "single_select":
      return lijst()[0] ?? undefined;
    case "switch":
      return w === true || ["1", "yes", "true", "ja", "y"].includes(tekst(w).toLowerCase());
    case "number":
      return Number.isFinite(Number(w)) ? String(w) : undefined;
    default:
      return Array.isArray(w) ? w.map(String).join(", ") : String(w);
  }
}

/** De startwaarden: de bewaarde details, of (bij een nog leeg formulier) de standaardwaarden van de procedure. */
export function beginwaarden(formulier: GenFormulier, details: Record<string, unknown>): GenWaarden {
  const uit: GenWaarden = {};
  for (const v of formulier.velden) {
    const w = normaliseer(v, details[v.sleutel]);
    if (w !== undefined) uit[v.sleutel] = w;
  }
  const vrij = details[formulier.vrije_tekst];
  if (typeof vrij === "string" && vrij.trim()) uit[formulier.vrije_tekst] = vrij;
  // Ook wat bewaard of standaard is, houdt enkel geldige keuzes over (opschonen): de arts ziet een ongeldige waarde niet, maar ze zou wel bewaard worden.
  if (Object.keys(uit).length > 0) return opschonen(formulier, uit);
  for (const v of formulier.velden) if (!isLeeg(v.standaard)) uit[v.sleutel] = v.standaard as GenWaarde;
  return opschonen(formulier, uit);
}

/** Voorstellen uit een ander formulier van dezelfde ingreep (zie gedeeld.ts): enkel voor velden die dit formulier heeft en waarvan de waarde een keuze is. */
export function metGedeeld(formulier: GenFormulier, waarden: GenWaarden, gedeeld: Record<string, string | string[]>): GenWaarden {
  const uit = { ...waarden };
  for (const veld of formulier.velden) {
    const n = normaliseer(veld, gedeeld[veld.sleutel]);
    if (n === undefined || isLeeg(n)) continue;
    if (veld.soort === "single_select" || veld.soort === "multi_select") {
      const toegelaten = new Set(optiesVoor(veld, formulier, uit).map((o) => o.waarde));
      const gekozen = (Array.isArray(n) ? n : [n]).map(String).filter((x) => toegelaten.has(x));
      if (gekozen.length === 0) continue;
      uit[veld.sleutel] = veld.soort === "multi_select" ? gekozen : gekozen[0];
    } else uit[veld.sleutel] = n;
  }
  return uit;
}

/** Wat naar de server gaat: opgeschoond, met getallen als getal en zonder schakelaars die uit staan. */
export function naarDetails(formulier: GenFormulier, waarden: GenWaarden): Record<string, string | string[] | boolean | number> {
  const soorten = new Map(formulier.velden.map((v) => [v.sleutel, v.soort]));
  const uit: Record<string, string | string[] | boolean | number> = {};
  for (const [k, w] of Object.entries(opschonen(formulier, waarden))) {
    if (soorten.get(k) === "number") {
      const n = Number(String(w).replace(",", "."));
      if (Number.isFinite(n)) uit[k] = n;
    } else uit[k] = w;
  }
  return uit;
}

/** Een wijziging, met opruiming van keuzes die niet meer bij het ouderveld horen (en wissen van velden die door de keuze verborgen raken). */
export function wijzig(formulier: GenFormulier, waarden: GenWaarden, sleutel: string, w: GenWaarde): GenWaarden {
  const nieuw: GenWaarden = { ...waarden };
  if (isLeeg(w)) delete nieuw[sleutel];
  else nieuw[sleutel] = w;
  for (const kind of formulier.velden) {
    if (kind.ouder !== sleutel || !kind.opties_sleutel) continue;
    const toegelaten = new Set(optiesVoor(kind, formulier, nieuw).map((o) => o.waarde));
    const huidig = nieuw[kind.sleutel];
    if (Array.isArray(huidig)) {
      const rest = huidig.filter((x) => toegelaten.has(x));
      if (rest.length) nieuw[kind.sleutel] = rest;
      else delete nieuw[kind.sleutel];
    } else if (huidig !== undefined && !toegelaten.has(String(huidig))) delete nieuw[kind.sleutel];
  }
  // Een niet-actief (verborgen) veld heeft nooit een waarde: wissen, tot er niets meer verandert (een gewist veld kan een ander verbergen).
  for (let ronde = 0; ronde < 10; ronde++) {
    const weg = formulier.velden.filter((v) => nieuw[v.sleutel] !== undefined && !zichtbaar(v, nieuw));
    if (weg.length === 0) break;
    weg.forEach((v) => delete nieuw[v.sleutel]);
  }
  return nieuw;
}
