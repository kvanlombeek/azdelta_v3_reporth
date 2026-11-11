// Duim CMC-prothese (`_3DuimCMC`): velden uit curated_form_fields.handpols (CD_*, labels en opties uit de database), peroperatief en
// postoperatief uit de gedeelde blokken. In Retool was dit de module `moduleDuimCMC` binnen het algemene formulier; de opslagsleutels
// (`_3DuimCMC_<naam>`, peroperatief en postoperatief zonder voorvoegsel) zijn dezelfde gebleven. Niets is verplicht.
import { ANDERS, lijst, tekst, wis } from "./hulp";
import { PEROP_LABELS, PEROP_REGELS, PEROP_SOORTEN, isPerop } from "./perop";
import { POSTOP_LABELS, POSTOP_REGELS, POSTOP_SECTIE, POSTOP_SOORTEN, isPostop } from "./postop";
import type { FormulierConfig, Regel, Sectie, Soort, Waarden } from "./types";

const REVISIE = ["CD_NR_REV", "CD_REV_IMPLANT_PARTS", "CD_DIAGS_REV", "CD_DIAGS_REV_OTH"];
// Maten (cup, hals, steel) per implantaat (waarde van CD_IMPLANT).
const MATEN: Record<string, string[]> = {
  touch_dm: ["CD_CMC_TOUCHDMCUP", "CD_CMC_TOUCHDMHALS", "CD_CMC_TOUCHDMSTEEL"],
  maia_dm: ["CD_CMC_MAIADMCUP", "CD_CMC_MAIADMHALS", "CD_CMC_MAIADMSTEEL"],
  maia: ["CD_CMC_MAIACUP", "CD_CMC_MAIAHALS", "CD_CMC_MAIASTEEL"],
  arpe: ["CD_CMC_ARPECUP", "CD_CMC_ARPEHALS", "CD_CMC_ARPESTEEL"],
};
const ALLE_MATEN = Object.values(MATEN).flat();
// Enkel bij een primaire prothese (niet bij een revisie).
const PRIMAIR = ["CD_CMC_KOPJE", "CD_CMCC_CEM", "CD_CMCT_CEM"];

const SOORTEN: Record<string, Soort> = {
  ...PEROP_SOORTEN, CD_REV_IMPLANT_PARTS: "check", CD_DIAGS_REV: "check", CA_PROCEDURE_DETAILS: "vrij", ...POSTOP_SOORTEN,
};
const LABELS: Record<string, string> = {
  ...PEROP_LABELS, RG_REVISIE: "Revisie", CD_DIAGS_REV_OTH: "Andere diagnose", CA_PROCEDURE_DETAILS: "Vermeld belangrijke zaken voor het verslag", ...POSTOP_LABELS,
};

// Peroperatief zonder positionering (CA_DECUBITUS) en portals (CA_ARTRO_PORTALS): die horen niet bij een duimprothese.
const PEROP: Sectie = {
  titel: "3.1 Peroperatief",
  rijen: [{ kolommen: [
    ["CA_DIAGNOSE", "CA_DIAGNOSE_OTH", "CA_ANESTESIE", "CA_ANESTESIE_OTH"],
    ["CA_GARROT", "CA_GARROT_OTH", "CA_INCISIE", "CA_INCISIE_OTH"],
  ] }],
};

const SECTIES: Sectie[] = [
  PEROP,
  { titel: "3.2 Duim CMC", rijen: [
    { kolommen: [["# Revisie", "RG_REVISIE", ...REVISIE]] },
    { kolommen: [
      ["# Implantaat", "CD_IMPLANT", "CD_FRICT_TORQ", ...PRIMAIR],
      ["# Maten", ...ALLE_MATEN]] }] },
  { titel: "3.3 Extra informatie ingreep", rijen: [{ kolommen: [["CA_PROCEDURE_DETAILS"]] }] },
  POSTOP_SECTIE,
];

const revisie = (w: Waarden) => tekst(w, "RG_REVISIE") === "Ja";

const REGELS: Record<string, Regel> = {
  // Een ander merk: de maten van de andere merken verdwijnen (ze blijven niet "op de achtergrond" staan).
  CD_IMPLANT: { bij: (w, nieuw) => Object.entries(MATEN).forEach(([merk, codes]) => { if (merk !== nieuw) wis(w, ...codes); }) },
  RG_REVISIE: { bij: (w, nieuw) => { if (nieuw !== "Ja") wis(w, ...REVISIE); } },
  CD_NR_REV: { uit: (w) => !revisie(w) },
  CD_REV_IMPLANT_PARTS: { uit: (w) => !revisie(w) },
  CD_DIAGS_REV: { uit: (w) => !revisie(w), bij: (w, nieuw) => { if (!(nieuw as string[]).includes(ANDERS)) wis(w, "CD_DIAGS_REV_OTH"); } },
  CD_DIAGS_REV_OTH: { uit: (w) => !revisie(w) || !lijst(w, "CD_DIAGS_REV").includes(ANDERS) },
  ...Object.fromEntries(PRIMAIR.map((c): [string, Regel] => [c, { uit: revisie }])),
  ...Object.fromEntries(Object.entries(MATEN).flatMap(([implantaat, codes]) => codes.map((c): [string, Regel] => [c, { uit: (w) => tekst(w, "CD_IMPLANT") !== implantaat }]))),
};

export const DUIM_CMC: FormulierConfig = {
  naam: "_3DuimCMC",
  titel: "Registratie duim CMC-prothese",
  voorvoegsel: "_3DuimCMC_",
  zonderVoorvoegsel: (c) => isPostop(c) || isPerop(c),
  secties: SECTIES,
  labels: LABELS,
  soorten: SOORTEN,
  regels: { ...PEROP_REGELS, ...POSTOP_REGELS, ...REGELS },
  verplichteSecties: 0,
  geenVoorstel: (c) => ALLE_MATEN.includes(c), // maten komen nooit uit eerdere ingrepen: de arts vult ze zelf in
  verbergUit: true, // veel afhankelijke velden (revisie, maten per merk): niet-actieve velden niet tonen
  // Zoals in Retool: de revisie komt uit de ingreep. Verder geen vaste waarden, enkel voorstellen uit eerdere ingrepen.
  beginwaarden: (data) => ({ RG_REVISIE: data.ingreep.revisie ? "Ja" : "Nee" }),
  opties: (c) => (c === "RG_REVISIE" ? [{ label: "Nee", waarde: "Nee" }, { label: "Ja", waarde: "Ja" }] : undefined),
};
