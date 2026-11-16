// Knie-TKP (`_3KnieTKP`): indeling, labels en regels (codes zoals in curated_form_fields.thptkp, domein 'knieprothese').
import { ANDERS, CEMENT_AUTO_AB, CEMENT_MET_AB, GEEN, altijd, alsActief, cementRegels, geenIsExclusief, lijst, maatRegels, tekst, wis, wisAlsNietAnders } from "./hulp";
import type { Antwoord, FormulierConfig, Keuze, Regel, Sectie, Soort, Waarden } from "./types";

const SOORTEN: Record<string, Soort> = {
  CD_PREO_PROC_KNEE: "check", CA_ANESTESIE: "check", CD_USE_NAV: "check", CD_USE_AR: "check", CD_IMPLANT_INS: "check",
  CD_KNEE_TKP_NAME: "select", CD_FEMO_SIZE: "select", CD_TIB_SIZE: "select", CD_PTR_SIZE: "select",
  CD_FEMO_CEM_AB: "select", CD_TIB_CEM_AB: "select", CD_PTR_CEM_AB: "select",
  CD_FEMO_CEM_NO_AB: "select", CD_TIB_CEM_NO_AB: "select", CD_PTR_CEM_NO_AB: "select",
  EXTRA_INFO_DIAGNOSE: "vrij", TX_OPDETAILS_OTH: "vrij", TX_ExtraInfo: "vrij",
};

const LABELS: Record<string, string> = {
  TX_DIAGS_OTH: "Andere diagnose", TX_PREO_PROC_KNEE_OTH: "Andere preoperatie", CD_DRCT_ALIGN: "Preoperatief alignement van de knie",
  EXTRA_INFO_DIAGNOSE: "Extra informatie diagnose", CA_ANESTESIE: "Anesthesietype", CD_USE_NAV: "Navigatie",
  CD_USE_AR: "Augmented reality", CD_TPE_ROBOT: "Type robot", TX_TPE_ROBOT_OTH: "Ander type robot", TX_MODEL_ROBOT: "Naam van de robot",
  TX_INSTRU_MANU: "Naam instrument", TX_TPE_INSTRU: "Type instrument", TX_OPDETAILS_OTH: "Extra details operatie",
  TX_KNEE_TKP_NAME_OTH: "Andere prothese", TX_FEMO_SIZE_OTH: "Andere maat", TX_TIB_SIZE_OTH: "Andere maat", TX_PTR_SIZE_OTH: "Andere maat",
  CD_FEMO_CEM_AB: "Cement naam met AB", CD_TIB_CEM_AB: "Cement naam met AB", CD_PTR_CEM_AB: "Cement naam met AB",
  CD_FEMO_CEM_NO_AB: "Cement naam zonder AB", CD_TIB_CEM_NO_AB: "Cement naam zonder AB", CD_PTR_CEM_NO_AB: "Cement naam zonder AB",
  TX_ExtraInfo: "Extra informatie",
};


const SECTIES: Sectie[] = [
  { titel: "3.1 Diagnose", rijen: [
    { kolommen: [["CD_DIAGS", "TX_DIAGS_OTH"], ["CD_PREO_PROC_KNEE", "TX_PREO_PROC_KNEE_OTH"]] },
    { kolommen: [["CD_DRCT_ALIGN"]] }, { kolommen: [["EXTRA_INFO_DIAGNOSE"]] }] },
  { titel: "3.2 Ingreep details", rijen: [{ kolommen: [
    ["# Anesthesie en aanpak", "CA_ANESTESIE", "CD_SURGL_APPR", "CD_TBRST_OSTEO", "CD_QUADR_SNIP"],
    ["# Navigatie en augmented reality", "CD_USE_NAV", "CD_USE_AR", "# Robot", "CD_USE_ROBOT", "CD_TPE_ROBOT", "TX_TPE_ROBOT_OTH", "TX_MODEL_ROBOT",
      "# Instrumenten", "CD_INSTRU_USE", "TX_INSTRU_MANU", "TX_TPE_INSTRU"]] }] },
  { titel: "3.3 Implantaat", rijen: [
    { kolommen: [["# Implantaat", "CD_IMPLANT", "CD_IMPLANT_INS", "CD_TPE_CONSTRAINED", "CD_PTR"], ["# Details van het implantaat", "CD_IMPLANT_KNEE_TOT_PROST", "CD_IMPLANT_KNEE_UNICND", "CD_INS_THICKNESS"]] },
    { kolommen: [["TX_OPDETAILS_OTH"]] }] },
  { titel: "3.4 Maten", rijen: [
    { kolommen: [["CD_KNEE_TKP_NAME", "TX_KNEE_TKP_NAME_OTH"]] },
    { koppen: ["Femoraal", "Tibiaal", "Patellair"], kolommen: [["CD_FEMO_SIZE", "TX_FEMO_SIZE_OTH"], ["CD_TIB_SIZE", "TX_TIB_SIZE_OTH"], ["CD_PTR_SIZE", "TX_PTR_SIZE_OTH"]] }] },
  { titel: "3.5 Fixatie", rijen: [{ koppen: ["Femoraal", "Tibiaal", "Patellair"], kolommen: [
    ["CD_FEMO_CEM", "CD_FEMO_CEM_AB", "CD_FEMO_CEM_NO_AB"], ["CD_TIB_CEM", "CD_TIB_CEM_AB", "CD_TIB_CEM_NO_AB"], ["CD_PTR_CEM", "CD_PTR_CEM_AB", "CD_PTR_CEM_NO_AB"]] }] },
  { titel: "3.6 Extra informatie", rijen: [{ kolommen: [["TX_ExtraInfo"]] }] },
];


const ROBOT_JA = "711364006";
const IMPLANT_TOTAAL = "313062001";
const IMPLANT_UNI = "466873001";
const GEEN_TIBIA = ["303722003", "701730002"]; // implantaten zonder tibiaal onderdeel
const INSERT_VERPLICHT = [IMPLANT_UNI, IMPLANT_TOTAAL, "466936000", "303722003"];


const robot = (w: Waarden) => tekst(w, "CD_USE_ROBOT") === ROBOT_JA;
const instrument = (w: Waarden) => tekst(w, "CD_INSTRU_USE") === "1";
const implant = (w: Waarden) => tekst(w, "CD_IMPLANT");
const uni = (w: Waarden) => implant(w) === IMPLANT_UNI;
const zonderTibia = (w: Waarden) => GEEN_TIBIA.includes(implant(w));
const patella = (w: Waarden) => tekst(w, "CD_PTR") === "1";

const REGELS: Record<string, Regel> = {
  // 3.1 Diagnose
  CD_DIAGS: { verplicht: altijd, bij: wisAlsNietAnders("TX_DIAGS_OTH") },
  TX_DIAGS_OTH: alsActief((w) => tekst(w, "CD_DIAGS") === ANDERS),
  CD_PREO_PROC_KNEE: {
    verplicht: altijd,
    bij: wisAlsNietAnders("TX_PREO_PROC_KNEE_OTH"),
    fout: (w) =>
      lijst(w, "CD_PREO_PROC_KNEE").includes(GEEN) && lijst(w, "CD_PREO_PROC_KNEE").length > 1
        ? "‘Geen’ kan niet gecombineerd worden met andere opties."
        : undefined,
  },
  TX_PREO_PROC_KNEE_OTH: alsActief((w) => lijst(w, "CD_PREO_PROC_KNEE").includes(ANDERS)),
  CD_DRCT_ALIGN: { verplicht: altijd },

  // 3.2 Ingreep details
  CA_ANESTESIE: { verplicht: altijd },
  CD_SURGL_APPR: { verplicht: altijd },
  CD_TBRST_OSTEO: { verplicht: altijd },
  CD_QUADR_SNIP: { verplicht: altijd },
  CD_USE_NAV: { verplicht: altijd, bij: geenIsExclusief("CD_USE_NAV") },
  CD_USE_AR: { verplicht: altijd, bij: geenIsExclusief("CD_USE_AR") },
  CD_USE_ROBOT: {
    verplicht: altijd,
    bij: (w, nieuw) => {
      if (nieuw === ROBOT_JA) {
        w.CD_TPE_ROBOT = "TR0002";
        w.TX_MODEL_ROBOT = "MAKO";
      } else {
        wis(w, "CD_TPE_ROBOT", "TX_TPE_ROBOT_OTH", "TX_MODEL_ROBOT");
      }
    },
  },
  CD_TPE_ROBOT: {
    ...alsActief(robot),
    bij: (w, nieuw) => {
      if (nieuw === "TR8002") {
        w.TX_MODEL_ROBOT = "MAKO";
        w.CD_KNEE_TKP_NAME = "triathlon_stryker";
      } else if (nieuw === ANDERS) {
        w.CD_KNEE_TKP_NAME = "unity_corin";
      }
      if (nieuw !== ANDERS) wis(w, "TX_TPE_ROBOT_OTH");
    },
  },
  TX_TPE_ROBOT_OTH: alsActief((w) => robot(w) && tekst(w, "CD_TPE_ROBOT") === ANDERS),
  TX_MODEL_ROBOT: alsActief(robot),
  CD_INSTRU_USE: {
    verplicht: altijd,
    bij: (w, nieuw) => {
      if (nieuw !== "1") wis(w, "TX_INSTRU_MANU", "TX_TPE_INSTRU");
    },
  },
  TX_INSTRU_MANU: alsActief(instrument),
  TX_TPE_INSTRU: alsActief(instrument),

  // 3.3 Implantaat
  CD_IMPLANT: {
    verplicht: altijd,
    bij: (w, nieuw, oud) => {
      if (nieuw !== IMPLANT_TOTAAL) wis(w, "CD_IMPLANT_KNEE_TOT_PROST");
      if (nieuw === IMPLANT_UNI) {
        w.CD_PTR = "nvt";
        wis(w, "CD_PTR_CEM", "CD_PTR_CEM_AB", "CD_PTR_CEM_NO_AB");
      } else {
        wis(w, "CD_IMPLANT_KNEE_UNICND");
        if (oud.CD_PTR === "nvt") wis(w, "CD_PTR");
      }
    },
  },
  CD_IMPLANT_KNEE_TOT_PROST: alsActief((w) => implant(w) === IMPLANT_TOTAAL),
  CD_IMPLANT_KNEE_UNICND: alsActief(uni),
  CD_IMPLANT_INS: { verplicht: (w) => INSERT_VERPLICHT.includes(implant(w)) },
  CD_TPE_CONSTRAINED: { uit: (w) => uni(w) || lijst(w, "CD_IMPLANT_INS").includes(GEEN) },
  CD_INS_THICKNESS: { uit: zonderTibia },
  CD_PTR: {
    uit: uni,
    verplicht: altijd,
    bij: (w, nieuw) => {
      if (nieuw === "1") {
        w.CD_PTR_CEM = CEMENT_MET_AB;
        w.CD_PTR_CEM_AB = CEMENT_AUTO_AB;
        wis(w, "CD_PTR_CEM_NO_AB");
      } else {
        wis(w, "CD_PTR_CEM", "CD_PTR_CEM_AB", "CD_PTR_CEM_NO_AB", "CD_PTR_SIZE", "TX_PTR_SIZE_OTH");
      }
    },
  },

  // 3.4 Maten
  // Een andere prothese heeft andere maten: de gekozen maten van de vorige prothese vervallen.
  CD_KNEE_TKP_NAME: { bij: (w, nieuw, oud) => { wisAlsNietAnders("TX_KNEE_TKP_NAME_OTH")?.(w, nieuw, oud); wis(w, "CD_FEMO_SIZE", "TX_FEMO_SIZE_OTH", "CD_TIB_SIZE", "TX_TIB_SIZE_OTH", "CD_PTR_SIZE", "TX_PTR_SIZE_OTH"); } },
  TX_KNEE_TKP_NAME_OTH: { uit: (w) => tekst(w, "CD_KNEE_TKP_NAME") !== ANDERS },
  ...maatRegels("FEMO", () => false),
  ...maatRegels("TIB", zonderTibia),
  ...maatRegels("PTR", (w) => !patella(w)),

  // 3.5 Fixatie
  ...cementRegels("FEMO", () => true),
  ...cementRegels("TIB", (w) => !zonderTibia(w)),
  ...cementRegels("PTR", patella),
};


// Maten per prothese (database: generic_options), met de algemene lijst als terugval voor een prothese zonder eigen lijst; zoals in Retool
// hoort `tkp_persona_zimmer` bij de lijst `persona_zimmer`.
const MATEN_VELDEN = ["CD_FEMO_SIZE", "CD_TIB_SIZE", "CD_PTR_SIZE"];
function maten(c: string, data: Antwoord, w: Waarden): Keuze[] | undefined {
  if (!MATEN_VELDEN.includes(c)) return undefined;
  const prothese = tekst(w, "CD_KNEE_TKP_NAME");
  const lijst = data.maten?.[c]?.[prothese === "tkp_persona_zimmer" ? "persona_zimmer" : prothese];
  return lijst && lijst.length > 0 ? lijst : undefined;
}

export const KNIE_TKP: FormulierConfig = {
  naam: "_3KnieTKP",
  titel: "Registratie knie TKP",
  voorvoegsel: "_3KnieTKP_",
  secties: SECTIES,
  labels: LABELS,
  soorten: SOORTEN,
  regels: REGELS,
  verplichteSecties: 5,
  opties: (c, data, w) => (c.endsWith("_CEM_AB") ? data.cementen.CEMENT_NAME_81 : c.endsWith("_CEM_NO_AB") ? data.cementen.CEMENT_NAME_83 : maten(c, data, w)),
};
