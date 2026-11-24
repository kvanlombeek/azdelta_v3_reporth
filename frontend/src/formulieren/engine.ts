// Generieke regels-engine van de detailformulieren. Alles draait in de browser, zodat de arts tijdens het invullen meteen ziet wat nog ontbreekt.
// Sleutels in de formulierwaarden zijn de technische namen zonder voorvoegsel; het voorvoegsel zit enkel in de opslag.

import { isLeeg } from "./hulp";
import { KOP } from "./types";
import type { FormulierConfig, Keuze, Soort, VeldStatus, Waarde, Waarden } from "./types";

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

// Een niet-actief veld heeft nooit een waarde: wat door een keuze elders is uitgeschakeld (of in een verborgen sectie valt) wordt leeggemaakt,
// zodat het ook niet zichtbaar blijft staan of bij het terugzetten van de keuze ongevraagd terugkomt. Geeft een nieuw object terug.
export function zonderNietActief(c: FormulierConfig, w: Waarden): Waarden {
  const status = velden(c, w);
  return Object.fromEntries(Object.entries(w).filter(([code]) => !status[code]?.disabled));
}

// Een wijziging doorvoeren met de automatische gevolgen voor andere velden. Geeft een nieuw object terug.
// Alleen voor een handmatige wijziging (en een snelknop): de voorstellen lopen via `metVoorstellen`, dat dezelfde regels in volgorde toepast.
export function wijzig(c: FormulierConfig, oud: Waarden, code: string, waarde: Waarde): Waarden {
  const w: Waarden = { ...oud, [code]: waarde };
  c.regels[code]?.bij?.(w, waarde, oud);
  return w;
}

// Handmatige wijziging van de arts: `wijzig` plus het leegmaken van velden die daardoor niet meer actief zijn.
export const wijzigHandmatig = (c: FormulierConfig, oud: Waarden, code: string, waarde: Waarde): Waarden =>
  zonderNietActief(c, wijzig(c, oud, code, waarde));

// Een snelknop: de waarden één voor één doorvoeren (met de automatische gevolgen). Een keuzewaarde die geen keuze is van haar veld
// (bv. een verouderde code) wordt overgeslagen, net als een veld dat niet actief is: een niet-actief veld heeft nooit een waarde.
export function snelInvullen(c: FormulierConfig, oud: Waarden, nieuw: Waarden, opties: (code: string, w: Waarden) => Keuze[]): Waarden {
  let w = oud;
  for (const [code, waarde] of Object.entries(nieuw)) {
    if (velden(c, w)[code]?.disabled) continue;
    const soort = soortVan(c, code);
    if (soort === "radio" || soort === "select" || soort === "check") {
      const toegelaten = opties(code, w).map((o) => o.waarde);
      if ((Array.isArray(waarde) ? waarde : [waarde]).some((v) => !toegelaten.includes(v as string))) continue;
    }
    w = zonderNietActief(c, wijzig(c, w, code, waarde));
  }
  return w;
}

// De opgeslagen details (plat object) naar formulierwaarden. Enkel velden die in de indeling van het formulier staan komen mee: wat de arts
// niet ziet, wordt bij het opslaan ook niet bewaard (en dus niet naar de AI-brief gestuurd). Sleutels van andere formulieren vallen weg.
export function uitDetails(c: FormulierConfig, details: Record<string, unknown>): Waarden {
  const w: Waarden = {};
  const inFormulier = new Set(codesPerSectie(c).flat());
  for (const [sleutel, v] of Object.entries(details)) {
    const code = codeVan(c, sleutel);
    if (code === null || !inFormulier.has(code)) continue;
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

// Waarden die geen keuze (meer) zijn van hun veld verwijderen, bv. een code die uit de keuzelijst verdween. De arts ziet ze niet, maar ze zouden
// bewaard worden en naar de AI-brief gaan. Velden zonder keuzelijst (vrije tekst, datums) blijven ongemoeid.
export function metGeldigeKeuzes(w: Waarden, opties: (code: string, w: Waarden) => Keuze[]): Waarden {
  const uit: Waarden = {};
  for (const [code, v] of Object.entries(w)) {
    const toegelaten = new Set(opties(code, w).map((o) => o.waarde));
    const waarde = toegelaten.size === 0 ? v : Array.isArray(v) ? v.filter((x) => toegelaten.has(x)) : toegelaten.has(v) ? v : "";
    if (!isLeeg(waarde)) uit[code] = waarde;
  }
  return uit;
}

// Maten (implantaatmaat, diameter, lengte, dikte, offset) krijgen nooit een voorstel uit eerdere ingrepen: de arts vult ze zelf in.
// Uitzondering: de diameter van het kopje (staat bijna altijd op 36). De lengte van het kopje blijft zonder voorstel.
const MAAT_CODE = /(SIZE|HEAD_LENGTH|_DIA(_|$)|THICKNESS|Dimensions|OFFS|OFFSET|TUN_LEN)/;
const MAAT_MET_VOORSTEL = new Set(["CD_THP_FEMO_HEAD_SIZE"]);
export const isMaat = (code: string): boolean => MAAT_CODE.test(code) && !MAAT_MET_VOORSTEL.has(code);

export type Voorstellen = Record<string, { waarde: Waarde; bron: "arts" | "groep" }>;

// Voorstellen uit eerdere ingrepen invullen in de volgorde van het formulier, via dezelfde regels als bij een handmatige keuze
// (zo ontstaan geen uitgeschakelde of tegenstrijdige velden). `voorgesteld`: de velden die zo ingevuld zijn en nog zo staan.
// `opties`: de keuzes van een veld. Een voorstel bevat enkel waarden die een keuze zijn (een verouderde code uit de historiek wordt niet
// ingevuld: de arts zou ze niet zien, maar ze zou wel bewaard worden en naar de AI-brief gaan). Velden zonder keuzelijst zijn vrije tekst.
export function metVoorstellen(
  c: FormulierConfig, voorstellen: Voorstellen, start: Waarden = {}, opties?: (code: string, w: Waarden) => Keuze[],
): { waarden: Waarden; voorgesteld: Record<string, "arts" | "groep"> } {
  let w: Waarden = Object.entries(start).reduce((acc, [code, waarde]) => wijzig(c, acc, code, waarde), {} as Waarden);
  const gekozen: Record<string, "arts" | "groep"> = {};
  const gebruikt: Record<string, Waarde> = {};
  for (const code of codesPerSectie(c).flat()) {
    const v = voorstellen[opslagSleutel(c, code)];
    if (!v || isMaat(code) || c.geenVoorstel?.(code) || soortVan(c, code) === "datum" || velden(c, w)[code]?.disabled) continue; // een datum uit het verleden is nooit een voorstel
    const toegelaten = new Set((opties?.(code, w) ?? []).map((o) => o.waarde));
    const waarde = toegelaten.size === 0 ? v.waarde : Array.isArray(v.waarde) ? v.waarde.filter((x) => toegelaten.has(x)) : toegelaten.has(v.waarde) ? v.waarde : [];
    if (isLeeg(waarde)) continue;
    w = wijzig(c, w, code, waarde);
    gekozen[code] = v.bron;
    gebruikt[code] = waarde;
  }
  // Een voorstel mag nooit in een niet-actief veld blijven staan (ook niet als een latere keuze het veld uitschakelde): het zou bewaard
  // worden en naar de AI-brief gaan.
  const status = velden(c, w);
  for (const code of Object.keys(gekozen)) {
    if (status[code]?.disabled) {
      delete w[code];
      delete gekozen[code];
    }
  }
  const voorgesteld = Object.fromEntries(Object.entries(gekozen).filter(([code]) => JSON.stringify(w[code]) === JSON.stringify(gebruikt[code])));
  return { waarden: w, voorgesteld };
}
