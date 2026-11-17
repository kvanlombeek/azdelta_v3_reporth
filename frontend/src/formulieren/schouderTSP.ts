// Anatomische schouderprothese (`_3SchouderTSP`): velden uit curated_form_fields.schouder en (positionering, anesthesie, incisie) algemene_velden.
// Niets is verplicht, zoals in Retool. Het postoperatieve blok is gedeeld.
import { ANDERS, tekst } from "./hulp";
import { POSTOP_LABELS, POSTOP_REGELS, POSTOP_SOORTEN, postopSectie, isPostop } from "./postop";
import type { FormulierConfig, Regel, Sectie, Soort, Waarden } from "./types";

const SOORTEN: Record<string, Soort> = {
  CA_ANESTESIE: "check", CD_REV_IMPLANT_PARTS_TSP: "check", EXTRA_INFO_DIAGNOSE: "vrij", CD_TSPA_HUM_SIZES: "vrij", CD_TSPA_GLEN_SIZES: "vrij",
  CD_TSPA_STEM: "select", CD_TSPA_GLEN: "select", CD_TSPA_HC_RES: "select", CD_GLEN_PRE_DRIL: "select", CD_TSPA_HUM_CUT: "select", CD_TSPA_HUM_RETROVER: "select",
  CD_CEM_FIX: "select", CD_TSPA_LIMA_PREPARATION: "select", CD_TSPA_LIMA_HUM_CEM_REV_DIA: "select",
  CD_EXTRA_INFO_PROCEDURE: "tekst", CD_EXTRA_INFO_COMPONENTS: "tekst", ...POSTOP_SOORTEN,
};

const LABELS: Record<string, string> = {
  RG_Revisie: "Revisie", TX_DIAGS_OTH: "Andere diagnose dan in de lijst", CD_NR_REV: "Hoeveelste revisie", CA_DECUBITUS: "Positionering van de patiënt",
  TX_DECUBITUS_OTH: "Andere positionering", CA_ANESTESIE: "Anesthesie", CA_INCISIE: "Incisie", EXTRA_INFO_DIAGNOSE: "Extra informatie diagnose",
  CD_EXTRA_INFO_PROCEDURE: "Extra informatie procedure", CD_TSPA_HUM_SIZES: "Maten humerus", CD_TSPA_GLEN_SIZES: "Maat glenoïd component",
  CD_EXTRA_INFO_COMPONENTS: "Extra informatie componenten", ...POSTOP_LABELS,
};

const SECTIES: Sectie[] = [
  { titel: "1. Preoperatieve gegevens en voorbereiding", rijen: [
    { kolommen: [
      ["RG_Revisie", "CD_DIAGNOSE_TSP", "TX_DIAGS_OTH", "CD_NR_REV", "CD_REV_IMPLANT_PARTS_TSP"],
      ["CA_DECUBITUS", "TX_DECUBITUS_OTH", "CA_ANESTESIE", "CA_INCISIE"]] },
    { kolommen: [["EXTRA_INFO_DIAGNOSE"]] }] },
  { titel: "2. Chirurgische procedure en protheseplaatsing", rijen: [
    { kolommen: [["CD_TSPA_SUBSCAP", "CD_TSPA_STEM", "CD_TSPA_GLEN", "CD_TSPA_HC_RES"], ["CD_GLEN_PRE_DRIL", "CD_TSPA_HUM_CUT", "CD_TSPA_HUM_RETROVER"]] },
    { kolommen: [["CD_EXTRA_INFO_PROCEDURE"]] }] },
  { titel: "3. Componenten", rijen: [
    { kolommen: [["CD_FIRM"]] },
    { kolommen: [
      ["# 3.1 Humerale component", "CD_TSPA_HUM_SIZES", "CD_TSPA_LIMA_HUM_FIX", "CD_CEM_FIX", "CD_TSPA_LIMA_HUM_HEAD", "CD_TSPA_LIMA_PREPARATION", "CD_TSPA_LIMA_HUM_CEM_REV_DIA"],
      ["# 3.2 Glenoïd component", "CD_TSPA_GLEN_SIZES", "CD_TSPA_LIMA_GLEN"]] },
    { kolommen: [["CD_EXTRA_INFO_COMPONENTS"]] }] },
  postopSectie("Schouder"),
];

const revisie = (w: Waarden) => tekst(w, "RG_Revisie") === "Ja";

const REGELS: Record<string, Regel> = {
  RG_Revisie: { bij: (w, nieuw) => { if (nieuw !== "Ja") { delete w.CD_NR_REV; delete w.CD_REV_IMPLANT_PARTS_TSP; } else delete w.CD_DIAGNOSE_TSP; } },
  CD_DIAGNOSE_TSP: { uit: revisie, bij: (w, nieuw) => { if (nieuw !== ANDERS) delete w.TX_DIAGS_OTH; } },
  TX_DIAGS_OTH: { uit: (w) => revisie(w) || tekst(w, "CD_DIAGNOSE_TSP") !== ANDERS },
  CD_NR_REV: { uit: (w) => !revisie(w) },
  CD_REV_IMPLANT_PARTS_TSP: { uit: (w) => !revisie(w) },
  CA_DECUBITUS: { bij: (w, nieuw) => { if (nieuw !== ANDERS) delete w.TX_DECUBITUS_OTH; } },
  TX_DECUBITUS_OTH: { uit: (w) => tekst(w, "CA_DECUBITUS") !== ANDERS },
  CD_TSPA_LIMA_PREPARATION: { uit: (w) => tekst(w, "CD_TSPA_LIMA_HUM_FIX") !== "stemless_core" },
};

export const SCHOUDER_TSP: FormulierConfig = {
  rijen: { CD_TSPA_HUM_SIZES: 5, CD_TSPA_GLEN_SIZES: 5 },
  naam: "_3SchouderTSP",
  titel: "Registratie anatomische schouder prothese",
  voorvoegsel: "_3SchouderTSP_",
  zonderVoorvoegsel: isPostop,
  secties: SECTIES,
  labels: LABELS,
  soorten: SOORTEN,
  regels: { ...POSTOP_REGELS, ...REGELS },
  verplichteSecties: 0,
  // Zoals in Retool: de revisie komt uit de ingreep en de maten starten als invulsjabloon.
  beginwaarden: (data) => ({
    RG_Revisie: data.ingreep.revisie ? "Ja" : "Nee",
    CD_TSPA_HUM_SIZES: "Maat humeruskop:\nCentrisch/excentrisch: \nMaat humeruscomponent: \nRetroversie: ",
    CD_TSPA_GLEN_SIZES: "Maat: \nDikte [mm]: \nMetal back maat: \nBio RSA: ",
  }),
  opties: (c) => (c === "RG_Revisie" ? [{ label: "Ja", waarde: "Ja" }, { label: "Nee", waarde: "Nee" }] : undefined),
};
