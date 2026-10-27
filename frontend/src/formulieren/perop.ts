// Peroperatief blok (diagnose, anesthesie, positionering, garrot, incisie, portals). In Retool zat dit in de module `modulePeroperatief`, die
// niet in de export staat: de velden en opslagsleutels (zonder voorvoegsel) zijn afgeleid uit algemene_velden en de opgeslagen details.
// Alles is optioneel.
import { andersRegels } from "./hulp";
import type { Regel, Sectie, Soort } from "./types";

const CODES = new Set([
  "CA_DIAGNOSE", "CA_DIAGNOSE_OTH", "CA_ANESTESIE", "CA_ANESTESIE_OTH", "CA_DECUBITUS", "CA_DECUBITUS_OTH", "CA_GARROT", "CA_GARROT_OTH",
  "CA_INCISIE", "CA_INCISIE_OTH", "CA_ARTRO_PORTALS", "CA_ARTRO_PORTALS_OTH",
]);
export const isPerop = (code: string) => CODES.has(code);

export const PEROP_SECTIE: Sectie = {
  titel: "3.1 Peroperatief",
  rijen: [{ kolommen: [
    ["CA_DIAGNOSE", "CA_DIAGNOSE_OTH", "CA_ANESTESIE", "CA_ANESTESIE_OTH", "CA_DECUBITUS", "CA_DECUBITUS_OTH"],
    ["CA_GARROT", "CA_GARROT_OTH", "CA_INCISIE", "CA_INCISIE_OTH", "CA_ARTRO_PORTALS", "CA_ARTRO_PORTALS_OTH"],
  ] }],
};

export const PEROP_LABELS: Record<string, string> = {
  CA_DIAGNOSE: "Diagnose", CA_DIAGNOSE_OTH: "Andere diagnose", CA_ANESTESIE: "Type anestesie", CA_ANESTESIE_OTH: "Andere anestesie",
  CA_DECUBITUS: "Positionering van de patiënt", CA_DECUBITUS_OTH: "Andere positionering", CA_GARROT: "Gebruik garrot", CA_GARROT_OTH: "Ander garrot",
  CA_INCISIE: "Incisie", CA_INCISIE_OTH: "Andere incisie", CA_ARTRO_PORTALS: "Portal gebruikt bij de artroscopie", CA_ARTRO_PORTALS_OTH: "Andere portals",
};

export const PEROP_SOORTEN: Record<string, Soort> = {
  CA_DIAGNOSE: "check", CA_ANESTESIE: "check", CA_GARROT: "check", CA_INCISIE: "check", CA_ARTRO_PORTALS: "check",
};

export const PEROP_REGELS: Record<string, Regel> = {
  ...andersRegels("CA_DIAGNOSE", "CA_DIAGNOSE_OTH"), ...andersRegels("CA_ANESTESIE", "CA_ANESTESIE_OTH"),
  ...andersRegels("CA_DECUBITUS", "CA_DECUBITUS_OTH"), ...andersRegels("CA_GARROT", "CA_GARROT_OTH"),
  ...andersRegels("CA_INCISIE", "CA_INCISIE_OTH"), ...andersRegels("CA_ARTRO_PORTALS", "CA_ARTRO_PORTALS_OTH"),
};
