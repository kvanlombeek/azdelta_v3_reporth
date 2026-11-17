// Reversed schouderprothese (`_3SchouderTSPR`): velden uit curated_form_fields.schouder en (positionering, anesthesie, incisie) algemene_velden.
// Niets is verplicht, zoals in Retool. Het postoperatieve blok is gedeeld.
import { ANDERS, tekst } from "./hulp";
import { POSTOP_LABELS, POSTOP_REGELS, POSTOP_SOORTEN, postopSectie, isPostop } from "./postop";
import type { FormulierConfig, Regel, Sectie, Soort, Waarden } from "./types";

const SOORTEN: Record<string, Soort> = {
  CA_ANESTESIE: "check", CD_REV_IMPLANT_PARTS: "check", EXTRA_INFO_DIAGNOSE: "vrij", CD_TSPR_Dimensions_Humerus: "vrij", CD_TSPR_Dimensions_Glenoid: "vrij",
  ...POSTOP_SOORTEN,
};

const LABELS: Record<string, string> = {
  CD_RevisieTSPR: "Revisie", CA_DECUBITUS: "Positionering van de patiënt", TX_DIAGS_OTH_TSP: "Andere diagnose", CA_ANESTESIE: "Anesthesie",
  CD_NR_REV: "Revisienummer", CA_INCISIE: "Incisie", CD_REV_AFTER_SPAC: "Revisie na spacer", CD_REV_IMPLANT_PARTS: "Gereviseerde componenten",
  EXTRA_INFO_DIAGNOSE: "Extra informatie peroperatief", CD_TSPR_Dimensions_Humerus: "Maten", CD_TSPR_Dimensions_Glenoid: "Maten", ...POSTOP_LABELS,
};

// Invulsjablonen voor de maten, afhankelijk van het gekozen type component (zoals in Retool).
const SJABLONEN_HUMERUS: Record<string, string> = {
  prima_short_stem: "Maat steel [1 tot 5]:\nCookie [Ja/Nee]:\nMaat liner:",
  smr_stemmed: "Maat stem [mm]:\nHumeral extension  [ja/nee]:\nMaat liner [mm]:",
};
const SJABLONEN_GLENOID: Record<string, string> = {
  prima: "Diameter [mm]:\nPeg [mm]:\nTilt [degrees]:\nMaat glenosfeer[mm]:\nOffset glenosfeer [short-medium-long]:",
  "360_deg": "Diameter [mm]:\nPeg:\nTilt [degrees]:\nLateralisatie:\nMaat glenosfeer[mm]:",
};
// Zet het sjabloon van het nieuwe type, tenzij de arts de maten al zelf heeft ingevuld.
const sjabloonBij = (veld: string, sjablonen: Record<string, string>): Regel["bij"] => (w, nieuw) => {
  const huidig = tekst(w, veld);
  if (huidig === "" || Object.values(sjablonen).includes(huidig)) {
    const sjabloon = sjablonen[nieuw as string];
    if (sjabloon) w[veld] = sjabloon;
    else delete w[veld];
  }
};

const SECTIES: Sectie[] = [
  { titel: "1. Preoperatieve gegevens en voorbereiding", rijen: [
    { kolommen: [
      ["CD_RevisieTSPR", "CD_DIAGNOSE_TSP", "TX_DIAGS_OTH_TSP", "CD_NR_REV", "CD_REV_AFTER_SPAC", "CD_REV_IMPLANT_PARTS"],
      ["CA_DECUBITUS", "CA_ANESTESIE", "CA_INCISIE"]] },
    { kolommen: [["EXTRA_INFO_DIAGNOSE"]] }] },
  { titel: "2. Chirurgische procedure en protheseplaatsing", rijen: [{ kolommen: [["CD_TSPA_HC_RES", "CD_TSPA_GLEN_PREP", "CD_TSPR_SUBSCAP"]] }] },
  { titel: "3. Geplaatste componenten", rijen: [
    { kolommen: [["CD_FIRM"]] },
    { kolommen: [
      ["# 3.1 Humerale component", "CD_TSPA_LIMA_HUM_FIX", "CD_TSPA_HUM_RETROVER", "CD_CEM_FIX", "CD_TSPR_Dimensions_Humerus"],
      ["# 3.2 Glenoïd component", "CD_TSPR_LIMA_GLEN", "CD_TSPR_Dimensions_Glenoid"]] }] },
  postopSectie("Schouder"),
];

const revisie = (w: Waarden) => tekst(w, "CD_RevisieTSPR") === "Ja";

const REGELS: Record<string, Regel> = {
  CD_DIAGNOSE_TSP: { bij: (w, nieuw) => { if (nieuw !== ANDERS) delete w.TX_DIAGS_OTH_TSP; } },
  TX_DIAGS_OTH_TSP: { uit: (w) => tekst(w, "CD_DIAGNOSE_TSP") !== ANDERS },
  CD_NR_REV: { uit: (w) => !revisie(w) },
  CD_REV_AFTER_SPAC: { uit: (w) => !revisie(w) },
  CD_REV_IMPLANT_PARTS: { uit: (w) => !revisie(w) },
  CD_TSPA_LIMA_HUM_FIX: { bij: sjabloonBij("CD_TSPR_Dimensions_Humerus", SJABLONEN_HUMERUS) },
  CD_CEM_FIX: { uit: (w) => tekst(w, "CD_TSPA_LIMA_HUM_FIX") !== "smr_stemmed" },
  CD_TSPR_LIMA_GLEN: { bij: sjabloonBij("CD_TSPR_Dimensions_Glenoid", SJABLONEN_GLENOID) },
};

export const SCHOUDER_TSPR: FormulierConfig = {
  rijen: { CD_TSPR_Dimensions_Humerus: 5, CD_TSPR_Dimensions_Glenoid: 5 },
  naam: "_3SchouderTSPR",
  titel: "Registratie reversed schouder prothese",
  voorvoegsel: "_3SchouderTSPR_",
  zonderVoorvoegsel: isPostop,
  secties: SECTIES,
  labels: LABELS,
  soorten: SOORTEN,
  regels: { ...POSTOP_REGELS, ...REGELS },
  verplichteSecties: 0,
  beginwaarden: (data) => ({ CD_RevisieTSPR: data.ingreep.revisie ? "Ja" : "Nee" }),
  opties: (c) => (c === "CD_RevisieTSPR" ? [{ label: "Ja", waarde: "Ja" }, { label: "Nee", waarde: "Nee" }] : undefined),
};
