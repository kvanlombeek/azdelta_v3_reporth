// Revisie knie-TKP (`_3KnieTKPRevisie`): velden uit curated_form_fields.thptkp, domein 'knieprothese'.
// Opslagsleutels volgen de Retool-widgets, inclusief twee historische uitzonderingen (zie `sleutels`).
import {
  ANDERS, CEMENT_AUTO_AB, CEMENT_MET_AB, GEEN, altijd, alsActief, cementRegels, geenIsExclusief, lijst, maatRegels, tekst, wis, wisAlsNietAnders,
} from "./hulp";
import type { FormulierConfig, Regel, Sectie, Soort, Waarden } from "./types";

const PATELLA = "64234005";
const FEMUR = "71341001";
const TIBIA = "12611008";
const ROBOT_JA = "711364006";
const IMPLANT_TOTAAL = "313062001";
const IMPLANT_UNI = "466873001";

const SOORTEN: Record<string, Soort> = {
  CD_DIAGS_REV: "check", CA_ANESTESIE: "check", CD_USE_NAV: "check", CD_USE_AR: "check", CD_REV_IMPLANT_PARTS: "check", CD_STEM: "check",
  CD_TPE_CONSTRAINED: "check", CD_TIB_GRAFT_PROST_FILL: "check", CD_FEMO_GRAFT_PROST_FILL: "check",
  CD_KNEE_TKP_NAME: "select", CD_FEMO_SIZE: "select", CD_TIB_SIZE: "select", CD_PTR_SIZE: "select",
  CD_FEMO_CEM_AB: "select", CD_TIB_CEM_AB: "select", CD_PTR_CEM_AB: "select",
  CD_FEMO_CEM_NO_AB: "select", CD_TIB_CEM_NO_AB: "select", CD_PTR_CEM_NO_AB: "select",
  EXTRA_INFO_DIAGNOSE2: "vrij", TX_Exta_Info: "vrij",
};

const LABELS: Record<string, string> = {
  TX_DIAGS_OTH: "Andere diagnose", EXTRA_INFO_DIAGNOSE2: "Extra informatie diagnose", CA_ANESTESIE: "Anesthesietype", CD_USE_NAV: "Navigatie",
  CD_USE_AR: "Augmented reality", CD_TPE_ROBOT: "Type robot", TX_TPE_ROBOT_OTH: "Ander type robot", TX_MODEL_ROBOT: "Naam van de robot",
  CD_INSTRU_USE: "Gebruik specifiek instrument", TX_INSTRU_MANU: "Naam instrument", TX_TPE_INSTRU: "Type instrument",
  CD_IMPLANT_KNEE_UNICND: "Unicondylaire type", CD_INS_THICKNESS: "Insert dikte", CD_IMPLANT_INS: "Insert",
  CD_TPE_CONSTRAINED: "Constraint type van de insert", TX_OPDETAILS_OTH: "Andere details implantaat",
  CD_KNEE_TKP_NAME: "Naam knieprothese", TX_KNEE_TKP_NAME_OTH: "Ander type prothese",
  CD_FEMO_SIZE: "Femur maat", CD_TIB_SIZE: "Tibia maat", CD_PTR_SIZE: "Patella maat",
  TX_FEMO_SIZE_OTH: "Andere niet vermelde femorale maat", TX_TIB_SIZE_OTH: "Andere niet vermelde tibiale maat", TX_PTR_SIZE_OTH2: "Andere niet vermelde patellaire maat",
  CD_FEMO_CEM: "Femoraal cement", CD_TIB_CEM: "Tibiaal cement", CD_PTR_CEM: "Patellair cement",
  CD_FEMO_CEM_AB: "Cement naam met AB", CD_TIB_CEM_AB: "Cement naam met AB", CD_PTR_CEM_AB: "Cement naam met AB",
  CD_FEMO_CEM_NO_AB: "Cement naam zonder AB", CD_TIB_CEM_NO_AB: "Cement naam zonder AB", CD_PTR_CEM_NO_AB: "Cement naam zonder AB",
  CD_FEMO_GRAFT_PROST_FILL: "Gebruik enten femoraal bij de revisie", CD_TIB_GRAFT_PROST_FILL: "Gebruik enten tibiaal bij de revisie",
  TX_Exta_Info: "Extra informatie",
};

const SECTIES: Sectie[] = [
  { titel: "3.1 Diagnose", rijen: [
    { kolommen: [["CD_DIAGS_REV", "TX_DIAGS_OTH"], ["CD_NR_REV", "CD_REV_AFTER_SPAC"]] }, { kolommen: [["EXTRA_INFO_DIAGNOSE2"]] }] },
  { titel: "3.2 Ingreep details", rijen: [{ kolommen: [
    ["# Anesthesie en aanpak", "CA_ANESTESIE", "CD_SURGL_APPR", "CD_TBRST_OSTEO", "CD_QUADR_SNIP"],
    ["# Navigatie en augmented reality", "CD_USE_NAV", "CD_USE_AR", "# Robot", "CD_USE_ROBOT", "CD_TPE_ROBOT", "TX_TPE_ROBOT_OTH", "TX_MODEL_ROBOT",
      "# Instrumenten", "CD_INSTRU_USE", "TX_INSTRU_MANU", "TX_TPE_INSTRU"]] }] },
  { titel: "3.3 Implantaat", rijen: [
    { kolommen: [["# Implantaat", "CD_IMPLANT", "CD_IMPLANT_KNEE_TOT_PROST", "CD_IMPLANT_KNEE_UNICND", "CD_REV_IMPLANT_PARTS", "CD_PRM_RESURF_PATELLA", "CD_STEM", "CD_PTR"],
      ["# Insert", "CD_IMPLANT_INS", "CD_INS_THICKNESS", "CD_TPE_CONSTRAINED"]] },
    { kolommen: [["TX_OPDETAILS_OTH"]] }] },
  { titel: "3.4 Implantaat merk en maten", rijen: [
    { kolommen: [["CD_KNEE_TKP_NAME", "TX_KNEE_TKP_NAME_OTH"]] },
    { koppen: ["Femoraal", "Tibiaal", "Patellair"], kolommen: [["CD_FEMO_SIZE", "TX_FEMO_SIZE_OTH"], ["CD_TIB_SIZE", "TX_TIB_SIZE_OTH"], ["CD_PTR_SIZE", "TX_PTR_SIZE_OTH2"]] }] },
  { titel: "3.5 Implantaat fixatie", rijen: [{ koppen: ["Femoraal", "Tibiaal", "Patellair"], kolommen: [
    ["CD_FEMO_CEM", "CD_FEMO_CEM_AB", "CD_FEMO_CEM_NO_AB", "CD_FEMO_GRAFT_PROST_FILL"],
    ["CD_TIB_CEM", "CD_TIB_CEM_AB", "CD_TIB_CEM_NO_AB", "CD_TIB_GRAFT_PROST_FILL"],
    ["CD_PTR_CEM", "CD_PTR_CEM_AB", "CD_PTR_CEM_NO_AB"]] }] },
  { titel: "3.6 Extra informatie over de ingreep", rijen: [{ kolommen: [["TX_Exta_Info"]] }] },
];

const delen = (w: Waarden) => lijst(w, "CD_REV_IMPLANT_PARTS");
const heeftDeel = (deel: string) => (w: Waarden) => delen(w).includes(deel);
const robot = (w: Waarden) => tekst(w, "CD_USE_ROBOT") === ROBOT_JA;
const instrument = (w: Waarden) => tekst(w, "CD_INSTRU_USE") === "1";
const patella = (w: Waarden) => tekst(w, "CD_PTR") === "1";

const REGELS: Record<string, Regel> = {
  // 3.1 Diagnose
  CD_DIAGS_REV: { verplicht: altijd, bij: wisAlsNietAnders("TX_DIAGS_OTH") },
  TX_DIAGS_OTH: alsActief((w) => lijst(w, "CD_DIAGS_REV").includes(ANDERS)),
  CD_NR_REV: { verplicht: altijd },
  CD_REV_AFTER_SPAC: { verplicht: altijd },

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
  CD_TPE_ROBOT: { ...alsActief(robot), bij: wisAlsNietAnders("TX_TPE_ROBOT_OTH") },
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
    bij: (w, nieuw) => {
      if (nieuw !== IMPLANT_TOTAAL) wis(w, "CD_IMPLANT_KNEE_TOT_PROST", "CD_TPE_CONSTRAINED");
      if (nieuw !== IMPLANT_UNI) wis(w, "CD_IMPLANT_KNEE_UNICND");
    },
  },
  CD_IMPLANT_KNEE_TOT_PROST: alsActief((w) => tekst(w, "CD_IMPLANT") === IMPLANT_TOTAAL),
  CD_IMPLANT_KNEE_UNICND: alsActief((w) => tekst(w, "CD_IMPLANT") === IMPLANT_UNI),
  CD_REV_IMPLANT_PARTS: {
    verplicht: altijd,
    bij: (w, nieuw) => {
      // Revisie van de patella: patella gecementeerd met antibiotica.
      if ((nieuw as string[]).includes(PATELLA)) {
        w.CD_PTR = "1";
        w.CD_PTR_CEM = CEMENT_MET_AB;
        w.CD_PTR_CEM_AB = CEMENT_AUTO_AB;
        wis(w, "CD_PTR_CEM_NO_AB");
      }
      // Enkel onderdelen die gereviseerd worden hebben fixatie-gegevens.
      if (!(nieuw as string[]).includes(FEMUR)) wis(w, "CD_FEMO_CEM", "CD_FEMO_CEM_AB", "CD_FEMO_CEM_NO_AB", "CD_FEMO_GRAFT_PROST_FILL");
      if (!(nieuw as string[]).includes(TIBIA)) wis(w, "CD_TIB_CEM", "CD_TIB_CEM_AB", "CD_TIB_CEM_NO_AB", "CD_TIB_GRAFT_PROST_FILL");
    },
  },
  CD_PRM_RESURF_PATELLA: {
    uit: (w) => !heeftDeel(PATELLA)(w),
    verplicht: (w) => delen(w).length === 1 && delen(w)[0] === PATELLA, // enkel patella gereviseerd
  },
  CD_IMPLANT_INS: { verplicht: altijd },
  CD_INS_THICKNESS: { uit: (w) => tekst(w, "CD_IMPLANT_INS") === GEEN },
  CD_TPE_CONSTRAINED: { uit: (w) => tekst(w, "CD_IMPLANT") !== IMPLANT_TOTAAL },
  CD_PTR: {
    verplicht: altijd,
    bij: (w, nieuw) => {
      if (nieuw === "1") {
        w.CD_PTR_CEM = CEMENT_MET_AB;
        w.CD_PTR_CEM_AB = CEMENT_AUTO_AB;
        wis(w, "CD_PTR_CEM_NO_AB");
      } else {
        wis(w, "CD_PTR_CEM", "CD_PTR_CEM_AB", "CD_PTR_CEM_NO_AB", "CD_PTR_SIZE", "TX_PTR_SIZE_OTH2");
      }
    },
  },

  // 3.4 Implantaat merk en maten
  CD_KNEE_TKP_NAME: { bij: wisAlsNietAnders("TX_KNEE_TKP_NAME_OTH") },
  TX_KNEE_TKP_NAME_OTH: { uit: (w) => tekst(w, "CD_KNEE_TKP_NAME") !== ANDERS },
  ...maatRegels("FEMO", () => false),
  ...maatRegels("TIB", () => false),
  ...maatRegels("PTR", (w) => !patella(w), "TX_PTR_SIZE_OTH2"),

  // 3.5 Implantaat fixatie
  ...cementRegels("FEMO", heeftDeel(FEMUR)),
  ...cementRegels("TIB", heeftDeel(TIBIA)),
  ...cementRegels("PTR", patella),
  CD_FEMO_GRAFT_PROST_FILL: alsActief(heeftDeel(FEMUR)),
  CD_TIB_GRAFT_PROST_FILL: alsActief(heeftDeel(TIBIA)),
};

export const KNIE_TKP_REVISIE: FormulierConfig = {
  naam: "_3KnieTKPRevisie",
  titel: "Registratie revisie knie TKP",
  voorvoegsel: "_3KnieTKPRevisie_",
  // Zoals in Retool bewaard: de anesthesie onder `_3KnieTKPR_`, de patellaire "andere maat" onder `_3KnieTKP_`.
  sleutels: { CA_ANESTESIE: "_3KnieTKPR_CA_ANESTESIE", TX_PTR_SIZE_OTH2: "_3KnieTKP_TX_PTR_SIZE_OTH2" },
  optiesVan: { CD_TIB_GRAFT_PROST_FILL: "CD_FEMO_GRAFT_PROST_FILL" },
  secties: SECTIES,
  labels: LABELS,
  soorten: SOORTEN,
  regels: REGELS,
  verplichteSecties: 5,
  opties: (c, data) => (c.endsWith("_CEM_AB") ? data.cementen.CEMENT_NAME_81 : c.endsWith("_CEM_NO_AB") ? data.cementen.CEMENT_NAME_83 : undefined),
};
