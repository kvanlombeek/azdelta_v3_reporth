// Knie-artroscopie (`_3KnieArtro`): velden uit curated_form_fields.knie_acl. Niets is verplicht, zoals in Retool.
import { ANDERS, geenIsExclusief, lijst, tekst, wisAlsNietAnders } from "./hulp";
import { POSTOP_LABELS, POSTOP_REGELS, POSTOP_SECTIE, POSTOP_SOORTEN, isPostop } from "./postop";
import type { FormulierConfig, Regel, Sectie, Soort, Waarden } from "./types";

const NORMAAL = "11163003"; // intact / normaal
const ACL_RECONSTRUCTIE = "239426007";
const KNIE_ZONDER_AFWIJKING = "260413007";
const SYNOVIA_NORMAAL = "167900008";

const SOORTEN: Record<string, Soort> = {
  CD_PAT_CART: "select", CD_TIB_LAT_CART: "select", CD_TIB_MED_CART: "select", CD_TIB_MED_CART_TREAT: "select", CD_PAT_TROCH_CART: "select",
  CD_TIB_LAT_CART_TREAT: "select", CD_PAT_CART_TREAT: "select", CD_PAT_CENT: "select", CD_FEM_LAT_CART: "select", CD_FEM_MED_CART: "select",
  CD_FEM_MED_CART_TREAT: "select", CD_FEM_LAT_CART_TREAT: "select", CD_MEN_LAT: "select", CD_MEN_MED: "select", CD_MEN_LAT_TREAT: "select",
  CD_MEN_MED_TREAT: "select", CD_ALL_RECON_TYPE: "check", CD_KNEE_OTH: "check", CD_KNEE_SYN: "check",
  CD_TUN_LEN: "tekst", CD_TUN_DIA: "tekst", CD_TUN_ING: "tekst", CD_TUN_OFFSET: "tekst", CD_OP_DETAILS: "vrij", ...POSTOP_SOORTEN,
};

const LABELS: Record<string, string> = {
  CD_TIB_MED_CART: "Kraakbeen", CD_TIB_MED_CART_TREAT: "Behandeling", TX_CARTIL_TIB_MED_TREAT_OTH: "Naam kraakbeen behandeling",
  CD_TIB_LAT_CART: "Kraakbeen", CD_TIB_LAT_CART_TREAT: "Behandeling", TX_CARTIL_TIB_LAT_TREAT_OTH: "Naam kraakbeen behandeling",
  CD_FEM_MED_CART: "Kraakbeen", CD_FEM_MED_CART_TREAT: "Behandeling", TX_FEM_MED_CART_TREAT_OTH: "Beschrijving kraakbeenbehandeling",
  CD_FEM_LAT_CART: "Kraakbeen", CD_FEM_LAT_CART_TREAT: "Behandeling", TX_FEM_LAT_CART_TREAT_OTH: "Beschrijving kraakbeenbehandeling",
  CD_PAT_CART: "Kraakbeen patella", CD_PAT_TROCH_CART: "Kraakbeen trochlea", CD_PAT_CENT: "Routing patella", CD_PAT_CART_TREAT: "Behandeling",
  TX_CARTIL_PAT_TREAT_OTH: "Naam kraakbeen behandeling",
  CD_MEN_MED: "Letsel mediale meniscus", TX_MEN_MED_OTH: "Ander type letsel van de mediale meniscus", CD_MEN_MED_TREAT: "Behandeling mediale meniscus",
  TX_MEN_MED_TREAT_OTH: "Andere behandeling mediale meniscus",
  CD_MEN_LAT: "Letsel laterale meniscus", TX_MEN_LAT_OTH: "Ander type letsel van de laterale meniscus", CD_MEN_LAT_TREAT: "Behandeling laterale meniscus",
  TX_MEN_LAT_TREAT_OTH: "Andere behandeling laterale meniscus",
  CD_ACL_TEAR: "Voorste kruisband", CD_PCL_TEAR: "Achterste kruisband", CD_LCL: "Lateraal collateraal ligament", CD_MCL: "Mediaal collateraal ligament",
  CD_LACHMAN_GRADE: "Lachman", CD_PIV_GRADE: "Pivot shift", CD_ETHIO: "Oorzaak van het trauma",
  CD_SPORT_INTENSITY: "Type sport", CD_SPORT_CONTACT: "Contactsport", CD_SPORT_NON_CONTACT: "Contactloze sport",
  CD_ACL_RECON: "Reconstructie voorste kruisband", CD_FEM_FIX: "Femorale fixatie", CD_TIB_FIX: "Tibiale fixatie", CD_ACL_GRAFT: "Greffe",
  TX_TIB_FIX_OTH: "Andere tibiale fixatie", TX_FEM_FIX_OTH: "Andere femorale fixatie",
  CD_TUN_LEN: "Tunnellengte", CD_TUN_DIA: "Tunneldiameter", CD_TUN_ING: "Ingroeizone", CD_TUN_OFFSET: "Offset",
  CD_ALL_RECON: "Reconstructie anterolateraal ligament", CD_ALL_RECON_TYPE: "Type reconstructie", CD_ALL_FIX: "Fixatie anterolateraal ligament",
  CD_KNEE_OTH: "Andere afwijkingen", TX_KNEE_OTH: "Ander knieletsel", CD_KNEE_SYN: "Synovia afwijkingen", TX_KNEE_SYN_OTH: "Andere synoviale afwijking",
  CD_OP_DETAILS: "Bijkomende operatie-info", ...POSTOP_LABELS,
};

const SECTIES: Sectie[] = [
  { titel: "3.1 Kraakbeen inspectie en behandeling", rijen: [{ kolommen: [
    ["# Mediaal femoraal", "CD_FEM_MED_CART", "CD_FEM_MED_CART_TREAT", "TX_FEM_MED_CART_TREAT_OTH", "# Mediaal tibiaal", "CD_TIB_MED_CART", "CD_TIB_MED_CART_TREAT", "TX_CARTIL_TIB_MED_TREAT_OTH"],
    ["# Lateraal femoraal", "CD_FEM_LAT_CART", "CD_FEM_LAT_CART_TREAT", "TX_FEM_LAT_CART_TREAT_OTH", "# Lateraal tibiaal", "CD_TIB_LAT_CART", "CD_TIB_LAT_CART_TREAT", "TX_CARTIL_TIB_LAT_TREAT_OTH"],
    ["# Patella en trochlea", "CD_PAT_CART", "CD_PAT_TROCH_CART", "CD_PAT_CENT", "CD_PAT_CART_TREAT", "TX_CARTIL_PAT_TREAT_OTH"]] }] },
  { titel: "3.2 Meniscus inspectie en behandeling", rijen: [{ kolommen: [
    ["# Mediale meniscus", "CD_MEN_MED", "TX_MEN_MED_OTH", "CD_MEN_MED_TREAT", "TX_MEN_MED_TREAT_OTH"],
    ["# Laterale meniscus", "CD_MEN_LAT", "TX_MEN_LAT_OTH", "CD_MEN_LAT_TREAT", "TX_MEN_LAT_TREAT_OTH"]] }] },
  { titel: "3.3 Ligamentair", rijen: [{ kolommen: [
    ["CD_ACL_TEAR", "CD_LACHMAN_GRADE", "CD_PIV_GRADE", "CD_ETHIO", "CD_SPORT_INTENSITY", "CD_SPORT_CONTACT", "CD_SPORT_NON_CONTACT"],
    ["CD_PCL_TEAR", "CD_LCL", "CD_MCL"]] }] },
  { titel: "3.4 Reconstructie details", rijen: [{ kolommen: [
    ["CD_ACL_RECON", "CD_ACL_GRAFT", "CD_FEM_FIX", "TX_FEM_FIX_OTH", "CD_TIB_FIX", "TX_TIB_FIX_OTH", "CD_TUN_LEN", "CD_TUN_DIA", "CD_TUN_ING", "CD_TUN_OFFSET"],
    ["CD_ALL_RECON", "CD_ALL_RECON_TYPE", "CD_ALL_FIX"]] }] },
  { titel: "3.5 Algemene afwijkingen", rijen: [
    { kolommen: [["CD_KNEE_OTH", "TX_KNEE_OTH"], ["CD_KNEE_SYN", "TX_KNEE_SYN_OTH"]] }, { kolommen: [["CD_OP_DETAILS"]] }] },
  POSTOP_SECTIE,
];

// Een behandeling hoort enkel bij een afwijkend kraakbeen of meniscus (niet 'intact').
const behandeling = (letsel: string, behandelingVeld: string, tekstVeld: string): Record<string, Regel> => ({
  [behandelingVeld]: {
    uit: (w: Waarden) => tekst(w, letsel) === NORMAAL,
    bij: wisAlsNietAnders(tekstVeld),
  },
  [tekstVeld]: { uit: (w: Waarden) => tekst(w, letsel) === NORMAAL || tekst(w, behandelingVeld) !== ANDERS },
});
const afwijkend = (w: Waarden, veld: string) => tekst(w, veld) !== "" && tekst(w, veld) !== NORMAAL;
const reconstructie = (w: Waarden) => tekst(w, "CD_ACL_RECON") === ACL_RECONSTRUCTIE;

const REGELS: Record<string, Regel> = {
  // 3.1 Kraakbeen
  ...behandeling("CD_TIB_MED_CART", "CD_TIB_MED_CART_TREAT", "TX_CARTIL_TIB_MED_TREAT_OTH"),
  ...behandeling("CD_TIB_LAT_CART", "CD_TIB_LAT_CART_TREAT", "TX_CARTIL_TIB_LAT_TREAT_OTH"),
  ...behandeling("CD_FEM_MED_CART", "CD_FEM_MED_CART_TREAT", "TX_FEM_MED_CART_TREAT_OTH"),
  ...behandeling("CD_FEM_LAT_CART", "CD_FEM_LAT_CART_TREAT", "TX_FEM_LAT_CART_TREAT_OTH"),
  CD_PAT_CART_TREAT: {
    uit: (w) => tekst(w, "CD_PAT_CART") === NORMAAL && tekst(w, "CD_PAT_TROCH_CART") === NORMAAL,
    bij: wisAlsNietAnders("TX_CARTIL_PAT_TREAT_OTH"),
  },
  TX_CARTIL_PAT_TREAT_OTH: { uit: (w) => tekst(w, "CD_PAT_CART_TREAT") !== ANDERS },

  // 3.2 Meniscus
  CD_MEN_MED: { bij: wisAlsNietAnders("TX_MEN_MED_OTH") },
  TX_MEN_MED_OTH: { uit: (w) => tekst(w, "CD_MEN_MED") !== ANDERS },
  ...behandeling("CD_MEN_MED", "CD_MEN_MED_TREAT", "TX_MEN_MED_TREAT_OTH"),
  CD_MEN_LAT: { bij: wisAlsNietAnders("TX_MEN_LAT_OTH") },
  TX_MEN_LAT_OTH: { uit: (w) => tekst(w, "CD_MEN_LAT") !== ANDERS },
  ...behandeling("CD_MEN_LAT", "CD_MEN_LAT_TREAT", "TX_MEN_LAT_TREAT_OTH"),

  // 3.3 Ligamentair: de details horen bij een voorste kruisband die niet intact is
  CD_LACHMAN_GRADE: { uit: (w) => !afwijkend(w, "CD_ACL_TEAR") },
  CD_PIV_GRADE: { uit: (w) => !afwijkend(w, "CD_ACL_TEAR") },
  CD_ETHIO: { uit: (w) => !afwijkend(w, "CD_ACL_TEAR") },
  CD_SPORT_INTENSITY: { uit: (w) => !afwijkend(w, "CD_ACL_TEAR") },
  CD_SPORT_CONTACT: { uit: (w) => !afwijkend(w, "CD_ACL_TEAR") || tekst(w, "CD_SPORT_INTENSITY") !== "22205004" },
  CD_SPORT_NON_CONTACT: { uit: (w) => !afwijkend(w, "CD_ACL_TEAR") || tekst(w, "CD_SPORT_INTENSITY") !== "55883006" },

  // 3.4 Reconstructie
  CD_ACL_GRAFT: { uit: (w) => !reconstructie(w) },
  CD_FEM_FIX: { uit: (w) => !reconstructie(w), bij: wisAlsNietAnders("TX_FEM_FIX_OTH") },
  TX_FEM_FIX_OTH: { uit: (w) => !reconstructie(w) || tekst(w, "CD_FEM_FIX") !== ANDERS },
  CD_TIB_FIX: { uit: (w) => !reconstructie(w), bij: wisAlsNietAnders("TX_TIB_FIX_OTH") },
  TX_TIB_FIX_OTH: { uit: (w) => !reconstructie(w) || tekst(w, "CD_TIB_FIX") !== ANDERS },
  CD_TUN_LEN: { uit: (w) => !reconstructie(w) },
  CD_TUN_DIA: { uit: (w) => !reconstructie(w) },
  CD_TUN_ING: { uit: (w) => !reconstructie(w) },
  CD_TUN_OFFSET: { uit: (w) => !reconstructie(w) },
  CD_ALL_RECON_TYPE: { uit: (w) => tekst(w, "CD_ALL_RECON") !== "1" },
  CD_ALL_FIX: { uit: (w) => tekst(w, "CD_ALL_RECON") !== "1" },

  // 3.5 Algemene afwijkingen
  CD_KNEE_OTH: { bij: (w, nieuw, oud) => { geenIsExclusief("CD_KNEE_OTH", KNIE_ZONDER_AFWIJKING)?.(w, nieuw, oud); if (!lijst(w, "CD_KNEE_OTH").includes(ANDERS)) delete w.TX_KNEE_OTH; } },
  TX_KNEE_OTH: { uit: (w) => !lijst(w, "CD_KNEE_OTH").includes(ANDERS) },
  CD_KNEE_SYN: { bij: (w, nieuw, oud) => { geenIsExclusief("CD_KNEE_SYN", SYNOVIA_NORMAAL)?.(w, nieuw, oud); if (!lijst(w, "CD_KNEE_SYN").includes(ANDERS)) delete w.TX_KNEE_SYN_OTH; } },
  TX_KNEE_SYN_OTH: { uit: (w) => !lijst(w, "CD_KNEE_SYN").includes(ANDERS) },
};

export const KNIE_ARTRO: FormulierConfig = {
  naam: "_3KnieArtro",
  titel: "Registratie knie artroscopie",
  voorvoegsel: "_3KnieArtro_",
  zonderVoorvoegsel: isPostop,
  secties: SECTIES,
  labels: LABELS,
  soorten: SOORTEN,
  regels: { ...POSTOP_REGELS, ...REGELS },
  verplichteSecties: 0,
};
