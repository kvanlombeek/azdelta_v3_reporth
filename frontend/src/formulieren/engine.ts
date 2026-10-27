// Generieke regels-engine van de detailformulieren. Alles draait in de browser, zodat de arts tijdens het invullen meteen ziet wat nog ontbreekt.
// Sleutels in de formulierwaarden zijn de technische namen zonder voorvoegsel; het voorvoegsel zit enkel in de opslag.

import { isLeeg } from "./hulp";
import { KOP } from "./types";
import type { FormulierConfig, Soort, VeldStatus, Waarde, Waarden } from "./types";

export const codesPerSectie = (c: FormulierConfig): string[][] =>
  c.secties.map((s) => s.rijen.flatMap((r) => r.kolommen.flat()).filter((code) => !code.startsWith(KOP)));

// Soort invoer: expliciet in de config, anders tekst voor `TX_…` en `…_OTH`, en een keuzerondje voor de rest.
export const soortVan = (c: FormulierConfig, code: string): Soort =>
  c.soorten?.[code] ?? (code.startsWith("TX_") || code.endsWith("_OTH") ? "tekst" : "radio");

export const opslagSleutel = (c: FormulierConfig, code: string) => c.sleutels?.[code] ?? (c.zonderVoorvoegsel?.(code) ? code : c.voorvoegsel + code);

// Omgekeerd: de code bij een opslagsleutel, of null als de sleutel niet bij dit formulier hoort.
function codeVan(c: FormulierConfig, sleutel: string): string | null {
  const uitzondering = Object.entries(c.sleutels ?? {}).find(([, s]) => s === sleutel);
  if (uitzondering) return uitzondering[0];
  if (c.zonderVoorvoegsel?.(sleutel)) return sleutel;
  return sleutel.startsWith(c.voorvoegsel) ? sleutel.slice(c.voorvoegsel.length) : null;
}

// Is de sectie zichtbaar voor deze waarden? (Standaard altijd.)
export const sectieZichtbaar = (c: FormulierConfig, i: number, w: Waarden) => c.secties[i].toon?.(w) ?? true;

// Per veld uitgeschakeld/verplicht/fout. Velden zonder regel zijn vrij en ontbreken in het resultaat; velden van een verborgen sectie zijn uitgeschakeld.
export function velden(c: FormulierConfig, w: Waarden): Record<string, VeldStatus> {
  const status: Record<string, VeldStatus> = Object.fromEntries(
    Object.entries(c.regels).map(([code, r]) => {
      const uit = r.uit?.(w) ?? false;
      return [code, { disabled: uit, verplicht: !uit && (r.verplicht?.(w) ?? false), fout: r.fout?.(w) }];
    }),
  );
  codesPerSectie(c).forEach((codes, i) => {
    if (!sectieZichtbaar(c, i, w)) codes.forEach((code) => (status[code] = { disabled: true, verplicht: false }));
  });
  return status;
}

// Per sectie: zijn alle actieve verplichte velden ingevuld en is er geen fout? Een verborgen sectie telt als in orde.
export function sectiesOk(c: FormulierConfig, w: Waarden, status = velden(c, w)): boolean[] {
  return codesPerSectie(c).map((codes) =>
    codes.every((code) => {
      const s = status[code];
      return !s || s.disabled || (!s.fout && !(s.verplicht && isLeeg(w[code])));
    }),
  );
}

// Een wijziging doorvoeren met de automatische gevolgen voor andere velden. Geeft een nieuw object terug.
export function wijzig(c: FormulierConfig, oud: Waarden, code: string, waarde: Waarde): Waarden {
  const w: Waarden = { ...oud, [code]: waarde };
  c.regels[code]?.bij?.(w, waarde, oud);
  return w;
}

// De opgeslagen details (plat object) naar formulierwaarden. Sleutels van het formulier die niet (meer) in de indeling staan
// blijven behouden, zodat opnieuw opslaan geen oude gegevens wist; sleutels van andere formulieren vallen weg.
export function uitDetails(c: FormulierConfig, details: Record<string, unknown>): Waarden {
  const w: Waarden = {};
  for (const [sleutel, v] of Object.entries(details)) {
    const code = codeVan(c, sleutel);
    if (code === null) continue;
    if (typeof v === "string") w[code] = v;
    else if (Array.isArray(v)) w[code] = v.filter((x): x is string => typeof x === "string");
  }
  return w;
}

// Formulierwaarden naar de op te slaan details: enkel ingevulde, niet-uitgeschakelde velden.
export function naarDetails(c: FormulierConfig, w: Waarden, status = velden(c, w)): Record<string, Waarde> {
  return Object.fromEntries(
    Object.entries(w)
      .filter(([code, v]) => !status[code]?.disabled && !isLeeg(v))
      .map(([code, v]) => [opslagSleutel(c, code), v]),
  );
}

export type Voorstellen = Record<string, { waarde: Waarde; bron: "arts" | "groep" }>;

// Voorstellen uit eerdere ingrepen invullen in de volgorde van het formulier, via dezelfde regels als bij een handmatige keuze
// (zo ontstaan geen uitgeschakelde of tegenstrijdige velden). `voorgesteld`: de velden die zo ingevuld zijn en nog zo staan.
export function metVoorstellen(c: FormulierConfig, voorstellen: Voorstellen, start: Waarden = {}): { waarden: Waarden; voorgesteld: Record<string, "arts" | "groep"> } {
  let w: Waarden = Object.entries(start).reduce((acc, [code, waarde]) => wijzig(c, acc, code, waarde), {} as Waarden);
  const gekozen: Record<string, "arts" | "groep"> = {};
  for (const code of codesPerSectie(c).flat()) {
    const v = voorstellen[opslagSleutel(c, code)];
    if (!v || velden(c, w)[code]?.disabled) continue;
    w = wijzig(c, w, code, v.waarde);
    gekozen[code] = v.bron;
  }
  const voorgesteld = Object.fromEntries(
    Object.entries(gekozen).filter(([code]) => JSON.stringify(w[code]) === JSON.stringify(voorstellen[opslagSleutel(c, code)].waarde)),
  );
  return { waarden: w, voorgesteld };
}
