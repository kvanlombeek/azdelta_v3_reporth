// Velden die bij elke procedure van één ingreep dezelfde zijn: de anesthesie, de positionering, het garrot en het hele postoperatieve blok.
// Wie bij een eerste procedure al een formulier invulde, ziet die antwoorden als voorstel in het formulier van een volgende procedure,
// zodat de arts ze niet twee keer hoeft in te vullen. Wat per procedure verschilt (diagnose, incisie, portals, beschrijving) wordt nooit overgenomen.
// Enkel voor een generiek formulier (de aanroeper in Procedures.tsx), en enkel als voorstel bij een nog leeg formulier. De verplichte (Sciensano-)formulieren
// krijgen nooit voorstellen uit een ander formulier. De velden blijven in elk formulier staan (Sciensano en de brief lezen ze daar).
import { FORMULIEREN } from "./index";
import { uitDetails } from "./engine";
import { GENERIEK } from "./generiek";
import { isPostop } from "./postop";

const GEDEELD = /^CA_(ANESTESIE|DECUBITUS|GARROT)(_OTH)?$/;
export const isGedeeld = (code: string): boolean => GEDEELD.test(code) || isPostop(code);

export type GedeeldeWaarden = Record<string, string | string[]>; // technische naam (zonder voorvoegsel) -> waarde

/** De gedeelde waarden uit de details van één formulier. */
export function gedeeldeWaarden(formulier: string, details: Record<string, unknown>): GedeeldeWaarden {
  const config = FORMULIEREN[formulier];
  const kaal: Record<string, unknown> = formulier === GENERIEK ? details : config ? uitDetails(config, details) : {};
  const uit: GedeeldeWaarden = {};
  for (const [code, v] of Object.entries(kaal)) {
    if (!isGedeeld(code)) continue;
    if (typeof v === "string" && v.trim()) uit[code] = v;
    else if (Array.isArray(v) && v.length > 0 && v.every((x) => typeof x === "string")) uit[code] = v as string[];
  }
  return uit;
}

/** Meerdere bronnen samen: de eerste met een waarde voor een veld wint (volgorde = volgorde van de rijen). */
export const samenvoegGedeeld = (bronnen: GedeeldeWaarden[]): GedeeldeWaarden => bronnen.reduceRight((acc, b) => ({ ...acc, ...b }), {} as GedeeldeWaarden);
