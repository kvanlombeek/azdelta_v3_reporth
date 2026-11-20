// Postoperatief blok dat meerdere formulieren delen. In Retool zat dit in de module `modulePostoperatief`, die niet in de export
// staat: de velden en opslagsleutels (zonder voorvoegsel) zijn afgeleid uit curated_form_fields.algemene_velden en de opgeslagen details.
// Alles is optioneel. De opties (en de revalidatieschema's) horen bij het domein van het formulier.
import { ANDERS, andersRegels } from "./hulp";
import { knoppenVoor, type PostopKnop } from "./postopKnoppen";
import type { Regel, Sectie, Soort, Waarden } from "./types";

export const isPostop = (code: string) => code.startsWith("CA_POSTOP_") || code === "DT_DISCHARGE";

export const POSTOP_SECTIE: Sectie = {
  titel: "Postoperatief",
  rijen: [
    { kolommen: [
      ["DT_DISCHARGE", "CA_POSTOP_BANDAGE", "CA_POSTOP_BANDAGE_OTH", "CA_POSTOP_WB", "CA_POSTOP_WB_OTH", "CA_POSTOP_WOUND_CARE", "CA_POSTOP_WOUND_CARE_OTH"],
      ["CA_POSTOP_PAINKILLERS", "CA_POSTOP_PAINKILLERS_OTH", "CA_POSTOP_DVT_PREVENTION", "CA_POSTOP_DVT_PREVENTION_OTH", "CA_POSTOP_CHECK_PO", "CA_POSTOP_CHECK_PO_OTH"],
    ] },
    { kolommen: [
      ["# Kinesitherapie", "CA_POSTOP_KINESIST", "CA_POSTOP_KINESIST_OTH", "CA_POSTOP_KINESIST_INSTRUCTIES", "CA_POSTOP_KINESIST_INSTRUCTIES_OTH", "CA_POSTOP_KINESIST_URL"],
      ["# Huisarts", "CA_POSTOP_HUISARTS", "CA_POSTOP_HUISARTS_OTH"],
    ] },
    { kolommen: [["CA_POSTOP_INSTRUCTIES_GP_OTH"]] }, // standaardzin met instructies: helemaal onderaan, over de volle breedte
  ],
};

// Het postoperatieve blok met de snelknoppen van het domein (schouder, heup-prothese); zonder domein geen knoppen.
export const postopSectie = (domein?: PostopKnop["domein"], titel?: string): Sectie => ({
  ...POSTOP_SECTIE, ...(titel ? { titel } : {}), ...(domein ? { knoppen: knoppenVoor(domein) } : {}),
});

export const POSTOP_LABELS: Record<string, string> = {
  DT_DISCHARGE: "Ontslagdatum",
  CA_POSTOP_BANDAGE_OTH: "Ander type verband of brace", CA_POSTOP_WB_OTH: "Ander steunadvies", CA_POSTOP_WOUND_CARE_OTH: "Andere wondverzorging",
  CA_POSTOP_PAINKILLERS_OTH: "Andere pijnstilling", CA_POSTOP_DVT_PREVENTION_OTH: "Andere trombosepreventie", CA_POSTOP_CHECK_PO_OTH: "Andere controle",
  CA_POSTOP_KINESIST_OTH: "Andere opstart kine", CA_POSTOP_KINESIST_INSTRUCTIES_OTH: "Ander kinevoorschrift of advies",
  CA_POSTOP_HUISARTS_OTH: "Andere huisarts of thuisverpleging",
  CA_POSTOP_INSTRUCTIES_GP_OTH: "Instructies voor huisarts of thuisverpleging",
};

export const POSTOP_SOORTEN: Record<string, Soort> = {
  DT_DISCHARGE: "datum",
  CA_POSTOP_BANDAGE: "check", CA_POSTOP_WB: "check", CA_POSTOP_WOUND_CARE: "check", CA_POSTOP_PAINKILLERS: "check",
  CA_POSTOP_DVT_PREVENTION: "check", CA_POSTOP_CHECK_PO: "check", CA_POSTOP_KINESIST_INSTRUCTIES: "check",
  CA_POSTOP_KINESIST_URL: "select", CA_POSTOP_HUISARTS_OTH: "tekst", CA_POSTOP_INSTRUCTIES_GP_OTH: "vrij",
};

const bevatAnders = (v: unknown) => (Array.isArray(v) ? v : [v]).includes(ANDERS);

// "Andere …": het tekstveld is enkel actief als 'Andere' (74964007) gekozen is en wordt anders gewist.
// Huisarts: de optie "Andere" heeft hier de waarde `huisarts_oth` (niet de standaardcode).
const HUISARTS_ANDERS = "huisarts_oth";

export const POSTOP_REGELS: Record<string, Regel> = { ...andersRegels("CA_POSTOP_HUISARTS", "CA_POSTOP_HUISARTS_OTH", HUISARTS_ANDERS), ...Object.fromEntries(
  ["BANDAGE", "WB", "WOUND_CARE", "PAINKILLERS", "DVT_PREVENTION", "CHECK_PO", "KINESIST", "KINESIST_INSTRUCTIES"].flatMap((k) => [
    [`CA_POSTOP_${k}_OTH`, { uit: (w: Waarden) => !bevatAnders(w[`CA_POSTOP_${k}`]) } as Regel],
    [`CA_POSTOP_${k}`, { bij: (w: Waarden, nieuw: unknown) => { if (!bevatAnders(nieuw)) delete w[`CA_POSTOP_${k}_OTH`]; } } as Regel],
  ]),
) };
