// Indeling van het knie-TKP-formulier: welke velden in welke sectie en kolom staan, hoe ze heten en wat voor invoer ze zijn.
// Een code die met "# " begint is een groepskop binnen een kolom.

export type Soort = "radio" | "check" | "select" | "tekst" | "vrij";
const SOORT: Record<string, Soort> = {
  CD_PREO_PROC_KNEE: "check", CA_ANESTESIE: "check", CD_USE_NAV: "check", CD_USE_AR: "check", CD_IMPLANT_INS: "check",
  CD_KNEE_TKP_NAME: "select", CD_FEMO_SIZE: "select", CD_TIB_SIZE: "select", CD_PTR_SIZE: "select",
  CD_FEMO_CEM_AB: "select", CD_TIB_CEM_AB: "select", CD_PTR_CEM_AB: "select",
  CD_FEMO_CEM_NO_AB: "select", CD_TIB_CEM_NO_AB: "select", CD_PTR_CEM_NO_AB: "select",
  EXTRA_INFO_DIAGNOSE: "vrij", TX_OPDETAILS_OTH: "vrij", TX_ExtraInfo: "vrij",
};
export const soortVan = (c: string): Soort => SOORT[c] ?? (c.startsWith("TX_") ? "tekst" : "radio");

export const LABELS: Record<string, string> = {
  TX_DIAGS_OTH: "Andere diagnose", TX_PREO_PROC_KNEE_OTH: "Andere preoperatie", CD_DRCT_ALIGN: "Preoperatief alignement van de knie",
  EXTRA_INFO_DIAGNOSE: "Extra informatie diagnose", CA_ANESTESIE: "Anesthesietype", CD_USE_NAV: "Navigatie",
  CD_USE_AR: "Augmented reality", CD_TPE_ROBOT: "Type robot", TX_TPE_ROBOT_OTH: "Ander type robot", TX_MODEL_ROBOT: "Naam van de robot",
  TX_INSTRU_MANU: "Naam instrument", TX_TPE_INSTRU: "Type instrument", TX_OPDETAILS_OTH: "Extra details operatie",
  TX_KNEE_TKP_NAME_OTH: "Andere prothese", TX_FEMO_SIZE_OTH: "Andere maat", TX_TIB_SIZE_OTH: "Andere maat", TX_PTR_SIZE_OTH: "Andere maat",
  CD_FEMO_CEM_AB: "Cement naam met AB", CD_TIB_CEM_AB: "Cement naam met AB", CD_PTR_CEM_AB: "Cement naam met AB",
  CD_FEMO_CEM_NO_AB: "Cement naam zonder AB", CD_TIB_CEM_NO_AB: "Cement naam zonder AB", CD_PTR_CEM_NO_AB: "Cement naam zonder AB",
  TX_ExtraInfo: "Extra informatie",
};

export type Sectie = { titel: string; rijen: { koppen?: string[]; kolommen: string[][] }[] };
export const SECTIES: Sectie[] = [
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

export const KOP = "# ";
// Per sectie de velden (zonder groepskoppen), voor de sectiestatus en de samenvatting.
export const SECTIE_CODES: string[][] = SECTIES.map((s) => s.rijen.flatMap((r) => r.kolommen.flat()).filter((c) => !c.startsWith(KOP)));
