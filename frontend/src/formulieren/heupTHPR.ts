// Revisie heupprothese (`_3HeupTHPR`): velden uit curated_form_fields.thptkp, domein 'heupprothese'.
// Opslagsleutels volgen de Retool-widgets; één veld staat historisch onder het voorvoegsel `_3HeupTHP_`.
import { ANDERS, altijd, alsActief, cementRegels, tekst, wis, wisAlsNietAnders } from "./hulp";
import type { FormulierConfig, Regel, Sectie, Soort, Waarden } from "./types";

const ROBOT_JA = "711364006";
const THP = "304120007"; // totale heupprothese
const DUBBEL = "IM0001"; // totale dubbel mobiliteit prothese
const HEMI = "IM0002"; // hemi unipolaire
const BHP = "469999008"; // bipolaire femurkopcomponent
const RESURFACING = "465954006";
const RESURF_FEMUR_CUP = "IM0034";
const ACETAB_VOLLEDIG = "IP0003";
const ACETAB_INSERT = "IP0002";

const SOORTEN: Record<string, Soort> = {
  CD_DIAGS_REV: "check", CD_USE_NAV: "check", CD_USE_AR: "check", CD_GRAFT_FEM: "check", CD_GRAFT_ACETAB: "check",
  CD_THP_CUP_NAME: "select", CD_THP_CUP_INSERT: "select", CD_THP_FEMO_NAME: "select", CD_ACETAB_CEM_AB: "select", CD_FEMO_CEM_AB: "select",
  EXTRA_INFO_DIAGNOSE: "vrij", EXTRA_INFO_PROCEDURE: "vrij",
  CD_ACETAB_CEM_NO_AB: "tekst", CD_FEMO_CEM_NO_AB: "tekst", CD_THP_CUP_SIZE: "tekst", CD_BHP_DIA: "tekst", CD_FEMO_SIZE: "tekst",
  CD_THP_CUP_AV_PLANNED: "tekst", CD_THP_CUP_AV_DEFIN: "tekst", CD_THP_CUP_ABD_PLANNED: "tekst", CD_THP_CUP_ABD_DEFIN: "tekst", CD_FRICT_TORQ_OTH: "tekst",
};

const LABELS: Record<string, string> = {
  CD_DIAGS_REV: "Diagnose revisie", TX_DIAGS_OTH: "Andere diagnose", CD_NR_REV: "Revisie", CD_REV_AFTER_SPAC: "Revisie na spacer",
  CD_REV_ACETAB: "Revisie acetabulum", CD_REV_ACETAB_IMPLANT_PARTS: "Revisie componenten acetabulair", CD_REV_FEMO: "Revisie femur",
  CD_REV_FEMO_IMPLANT_PARTS: "Componenten femur", EXTRA_INFO_DIAGNOSE: "Extra informatie diagnose",
  CD_SURGL_APPR: "Approach", CD_USE_ROBOT: "Gebruik robot?", CD_TPE_ROBOT: "Type robot", CD_SURGL_APPR_FEMO: "Femur osteotomie",
  CD_SURGL_APPR_TROCHA: "Trochanter osteotomie", TX_MODEL_ROBOT: "Model robot", TX_MODEL_ROBOT_OTH: "Model andere robot",
  CD_USE_NAV: "Navigatie", CD_USE_AR: "Augmented reality", CD_INSTRU_USE: "Gebruik specifiek instrument", TX_TPE_INSTRU: "Type instrument", TX_INSTRU_MANU: "Merk instrument",
  CD_IMPLANT_HIP_REV_HEMI: "Hemi unipolaire type", CD_IMPLANT_HIP_REV: "Type implantaat", CD_IMPLANT_HIP_REV_RESURF: "Resurfacing type",
  CD_IMPLANT_HIP_REV_RSCT: "Resectie prothese", CD_IMPLANT_HIP_RSCT_TPE: "Type resectie prothese", CD_IMPLANT_HIP_RSCT_TPE_FEM: "Type resectie prothese",
  CD_FRICT_TORQ: "Wrijvingskoppel", CD_FRICT_TORQ_OTH: "Ander wrijvingskoppel", CD_FRICT_TORQ_CUP: "Frictiekoppel cup dubbele mobiliteitsprothese",
  TX_FRICT_TORQ_CUP_OTH: "Ander frictiekoppel cup", CD_FRICT_TORQ_HEAD: "Kopje bij dubbele mobiliteitsprothese", CD_FRICT_TORQ_RESURF: "Wrijvingskoppel bij resurfacing",
  TX_FRICT_TORQ_HEAD_OTH: "Ander kopje", CD_MODL_NECK: "Gebruik modulaire hals",
  CD_THP_CUP_NAME: "Merk cup", CD_THP_FEMO_NAME: "Merk femorale component", TX_THP_CUP_NAME_OTH: "Ander merk cup", TX_THP_FEMO_NAME_OTH: "Ander merk femorale component",
  CD_THP_CUP_SIZE: "Maat cup", CD_FEMO_SIZE: "Maat femorale component", CD_BHP_DIA: "Maat cup bij BHP", CD_THP_FEMO_HEAD_TPE: "Materiaal femur kop",
  CD_THP_CUP_AV_PLANNED: "Geplande anteversie van de cup", CD_THP_CUP_AV_DEFIN: "Gerealiseerde (definitieve) anteversie van de cup",
  CD_THP_CUP_ABD_PLANNED: "Geplande abductie van de cup", CD_THP_CUP_ABD_DEFIN: "Gerealiseerde (definitieve) abductie van de cup",
  CD_THP_FEMO_HEAD_SIZE: "Doormeter kopje", CD_THP_CUP_INSERT: "Cup insert type", CD_THP_HEAD_LENGTH: "Kopje", TXR_THP_HEAD_LENGTH_OTH: "Andere maat of type kopje",
  CD_GRAFT_ACETAB: "Gebruik graft acetabulair", CD_GRAFT_FEM: "Gebruik graft femoraal", CD_GRAFT_AUGM: "Augment gebruik",
  CD_GRAFT_CEM_COMPON: "Cement voor fixatie componenten onderling", CD_GRAFT_SUPP_RING: "Gebruik steunring",
  CD_ACETAB_CEM: "Gebruik cement acetabulair", CD_FEMO_CEM: "Gebruik cement femoraal", CD_ACETAB_CEM_AB: "Naam cement", CD_FEMO_CEM_AB: "Cement naam",
  CD_ACETAB_CEM_NO_AB: "Cement zonder antibiotica", CD_FEMO_CEM_NO_AB: "Cement zonder antibiotica", EXTRA_INFO_PROCEDURE: "Extra informatie procedure",
};

const SECTIES: Sectie[] = [
  { titel: "3.1 Diagnose", rijen: [
    { kolommen: [["CD_DIAGS_REV", "TX_DIAGS_OTH", "CD_NR_REV", "CD_REV_AFTER_SPAC"], ["CD_REV_ACETAB", "CD_REV_ACETAB_IMPLANT_PARTS", "CD_REV_FEMO", "CD_REV_FEMO_IMPLANT_PARTS"]] },
    { kolommen: [["EXTRA_INFO_DIAGNOSE"]] }] },
  { titel: "3.2 Ingreep details", rijen: [{ kolommen: [
    ["CD_SURGL_APPR", "CD_SURGL_APPR_FEMO", "CD_SURGL_APPR_TROCHA", "CD_USE_NAV", "CD_USE_AR"],
    ["CD_USE_ROBOT", "CD_TPE_ROBOT", "TX_MODEL_ROBOT", "TX_MODEL_ROBOT_OTH", "CD_INSTRU_USE", "TX_INSTRU_MANU", "TX_TPE_INSTRU"]] }] },
  { titel: "3.3 Toestand bij revisie", rijen: [{ kolommen: [["CD_HIP_REV_ACETAB_PAPROVSKY"], ["CD_HIP_REV_FEMO_PAPROVSKY"]] }] },
  { titel: "3.4 Implantaat na revisie", rijen: [{ kolommen: [
    ["CD_IMPLANT_HIP_REV", "CD_IMPLANT_HIP_REV_RESURF", "CD_IMPLANT_HIP_REV_HEMI", "CD_IMPLANT_HIP_REV_RSCT", "CD_IMPLANT_HIP_RSCT_TPE", "CD_IMPLANT_HIP_RSCT_TPE_FEM",
      "CD_FRICT_TORQ", "CD_FRICT_TORQ_OTH", "CD_FRICT_TORQ_RESURF", "CD_FRICT_TORQ_HEAD", "TX_FRICT_TORQ_HEAD_OTH", "CD_FRICT_TORQ_CUP", "TX_FRICT_TORQ_CUP_OTH"],
    ["# Modulaire hals", "CD_MODL_NECK", "CD_MODL_NECK_DRCT_FRONTL", "CD_MODL_NECK_DRCT_LTRL", "CD_MODL_NECK_DRCT_OFFS", "CD_MODL_NECK_PROX_BOD"]] }] },
  { titel: "3.5 Maten implantaten", rijen: [{ kolommen: [
    ["# Cup", "CD_THP_CUP_NAME", "TX_THP_CUP_NAME_OTH", "CD_THP_CUP_SIZE", "CD_BHP_DIA", "CD_THP_CUP_INSERT", "CD_THP_CUP_AV_PLANNED", "CD_THP_CUP_AV_DEFIN", "CD_THP_CUP_ABD_PLANNED", "CD_THP_CUP_ABD_DEFIN"],
    ["# Femorale component", "CD_THP_FEMO_NAME", "TX_THP_FEMO_NAME_OTH", "CD_FEMO_SIZE", "CD_THP_FEMO_HEAD_TPE", "CD_THP_FEMO_HEAD_SIZE", "CD_THP_HEAD_LENGTH", "TXR_THP_HEAD_LENGTH_OTH"]] }] },
  { titel: "3.6 Grafts", rijen: [{ kolommen: [["CD_GRAFT_ACETAB", "CD_GRAFT_FEM"], ["CD_GRAFT_AUGM", "CD_GRAFT_CEM_COMPON", "CD_GRAFT_SUPP_RING"]] }] },
  { titel: "3.7 Interface", rijen: [{ koppen: ["Acetabulair", "Femoraal"], kolommen: [
    ["CD_ACETAB_CEM", "CD_ACETAB_CEM_AB", "CD_ACETAB_CEM_NO_AB"], ["CD_FEMO_CEM", "CD_FEMO_CEM_AB", "CD_FEMO_CEM_NO_AB"]] }] },
  { titel: "3.8 Extra informatie", rijen: [{ kolommen: [["EXTRA_INFO_PROCEDURE"]] }] },
];

const implant = (w: Waarden) => tekst(w, "CD_IMPLANT_HIP_REV");
const isEen = (w: Waarden, ...soorten: string[]) => soorten.includes(implant(w));
const resurfCup = (w: Waarden) => implant(w) === RESURFACING && tekst(w, "CD_IMPLANT_HIP_REV_RESURF") === RESURF_FEMUR_CUP;
const metCup = (w: Waarden) => isEen(w, THP, DUBBEL) || resurfCup(w);
const resectie = (w: Waarden) => tekst(w, "CD_IMPLANT_HIP_REV_RSCT") === "1";
const robot = (w: Waarden) => tekst(w, "CD_USE_ROBOT") === ROBOT_JA;
const instrument = (w: Waarden) => tekst(w, "CD_INSTRU_USE") === "1";
const acetab = (w: Waarden) => tekst(w, "CD_REV_ACETAB") === "1";
const femoraal = (w: Waarden) => tekst(w, "CD_REV_FEMO") === "1";
const modulaireHals = (w: Waarden) => isEen(w, THP, DUBBEL, BHP);
// Een "Ander …"-tekstveld is enkel actief (niet verplicht) als het keuzeveld 'anders' heeft.
const ofAnders = (keuze: string, extra: (w: Waarden) => boolean = () => true): Regel => ({ uit: (w) => !(extra(w) && tekst(w, keuze) === ANDERS) });

const REGELS: Record<string, Regel> = {
  // 3.1 Diagnose
  CD_DIAGS_REV: { verplicht: altijd, bij: wisAlsNietAnders("TX_DIAGS_OTH") },
  TX_DIAGS_OTH: alsActief((w) => (Array.isArray(w.CD_DIAGS_REV) ? w.CD_DIAGS_REV : []).includes(ANDERS)),
  CD_NR_REV: { verplicht: altijd },
  CD_REV_AFTER_SPAC: { verplicht: altijd },
  CD_REV_ACETAB: { verplicht: altijd, bij: (w, nieuw) => { if (nieuw === "0") wis(w, "CD_REV_ACETAB_IMPLANT_PARTS"); } },
  CD_REV_ACETAB_IMPLANT_PARTS: alsActief(acetab),
  CD_REV_FEMO: {
    verplicht: altijd,
    bij: (w, nieuw) => { if (nieuw === "0") wis(w, "CD_REV_FEMO_IMPLANT_PARTS"); },
    fout: (w) => (tekst(w, "CD_REV_ACETAB") === "0" && tekst(w, "CD_REV_FEMO") === "0" ? "Minstens één component moet gereviseerd worden." : undefined),
  },
  CD_REV_FEMO_IMPLANT_PARTS: alsActief(femoraal),

  // 3.2 Ingreep details
  CD_SURGL_APPR: { verplicht: altijd },
  CD_SURGL_APPR_FEMO: { verplicht: altijd },
  CD_SURGL_APPR_TROCHA: { verplicht: altijd },
  CD_USE_NAV: { verplicht: altijd },
  CD_USE_AR: { verplicht: altijd },
  CD_USE_ROBOT: { verplicht: altijd, bij: (w, nieuw) => { if (nieuw !== ROBOT_JA) wis(w, "CD_TPE_ROBOT", "TX_MODEL_ROBOT", "TX_MODEL_ROBOT_OTH"); } },
  CD_TPE_ROBOT: { ...alsActief(robot), bij: (w, nieuw) => { if (nieuw !== ANDERS) wis(w, "TX_MODEL_ROBOT_OTH"); } },
  TX_MODEL_ROBOT: alsActief(robot),
  TX_MODEL_ROBOT_OTH: ofAnders("CD_TPE_ROBOT", robot),
  CD_INSTRU_USE: { verplicht: altijd, bij: (w, nieuw) => { if (nieuw !== "1") wis(w, "TX_INSTRU_MANU", "TX_TPE_INSTRU"); } },
  TX_INSTRU_MANU: alsActief(instrument),
  TX_TPE_INSTRU: alsActief(instrument),

  // 3.3 Toestand bij revisie (Paprovsky)
  CD_HIP_REV_ACETAB_PAPROVSKY: alsActief(acetab),
  CD_HIP_REV_FEMO_PAPROVSKY: alsActief(femoraal),

  // 3.4 Implantaat na revisie
  CD_IMPLANT_HIP_REV: { verplicht: altijd },
  CD_IMPLANT_HIP_REV_RESURF: alsActief((w) => implant(w) === RESURFACING),
  CD_IMPLANT_HIP_REV_HEMI: alsActief((w) => implant(w) === HEMI),
  CD_IMPLANT_HIP_REV_RSCT: { verplicht: altijd },
  CD_IMPLANT_HIP_RSCT_TPE: alsActief((w) => resectie(w) && isEen(w, THP, DUBBEL)),
  CD_IMPLANT_HIP_RSCT_TPE_FEM: alsActief((w) => resectie(w) && isEen(w, BHP, HEMI, RESURFACING)),
  CD_FRICT_TORQ: { ...alsActief((w) => isEen(w, THP, BHP)), bij: wisAlsNietAnders("CD_FRICT_TORQ_OTH") },
  CD_FRICT_TORQ_OTH: ofAnders("CD_FRICT_TORQ", (w) => isEen(w, THP, BHP)),
  CD_FRICT_TORQ_RESURF: alsActief(resurfCup),
  CD_FRICT_TORQ_HEAD: { ...alsActief((w) => implant(w) === DUBBEL), bij: wisAlsNietAnders("TX_FRICT_TORQ_HEAD_OTH") },
  TX_FRICT_TORQ_HEAD_OTH: ofAnders("CD_FRICT_TORQ_HEAD", (w) => implant(w) === DUBBEL),
  CD_FRICT_TORQ_CUP: { ...alsActief((w) => implant(w) === DUBBEL), bij: wisAlsNietAnders("TX_FRICT_TORQ_CUP_OTH") },
  TX_FRICT_TORQ_CUP_OTH: ofAnders("CD_FRICT_TORQ_CUP", (w) => implant(w) === DUBBEL),
  CD_MODL_NECK: alsActief(modulaireHals),
  CD_MODL_NECK_DRCT_FRONTL: alsActief((w) => tekst(w, "CD_MODL_NECK") === "1"),
  CD_MODL_NECK_DRCT_LTRL: alsActief((w) => tekst(w, "CD_MODL_NECK") === "1"),
  CD_MODL_NECK_DRCT_OFFS: alsActief((w) => modulaireHals(w) && tekst(w, "CD_MODL_NECK") === "0"),
  CD_MODL_NECK_PROX_BOD: alsActief((w) => isEen(w, THP, DUBBEL, HEMI, BHP)),

  // 3.5 Maten implantaten
  CD_THP_CUP_NAME: { ...alsActief(metCup), bij: wisAlsNietAnders("TX_THP_CUP_NAME_OTH") },
  TX_THP_CUP_NAME_OTH: ofAnders("CD_THP_CUP_NAME", metCup),
  CD_THP_FEMO_NAME: { uit: (w) => tekst(w, "CD_REV_ACETAB_IMPLANT_PARTS") === ACETAB_INSERT, bij: wisAlsNietAnders("TX_THP_FEMO_NAME_OTH") },
  TX_THP_FEMO_NAME_OTH: ofAnders("CD_THP_FEMO_NAME", (w) => tekst(w, "CD_REV_ACETAB_IMPLANT_PARTS") !== ACETAB_INSERT),
  CD_THP_CUP_SIZE: { uit: (w) => !metCup(w) },
  CD_BHP_DIA: { uit: (w) => implant(w) !== BHP },
  CD_THP_CUP_AV_PLANNED: { uit: (w) => !robot(w) },
  CD_THP_CUP_AV_DEFIN: { uit: (w) => !robot(w) },
  CD_THP_CUP_ABD_PLANNED: { uit: (w) => !robot(w) },
  CD_THP_CUP_ABD_DEFIN: { uit: (w) => !robot(w) },
  CD_THP_CUP_INSERT: { uit: (w) => isEen(w, HEMI, BHP) },
  CD_THP_HEAD_LENGTH: { uit: (w) => !femoraal(w), bij: wisAlsNietAnders("TXR_THP_HEAD_LENGTH_OTH") },
  TXR_THP_HEAD_LENGTH_OTH: { uit: (w) => !femoraal(w) || tekst(w, "CD_THP_HEAD_LENGTH") !== ANDERS },

  // 3.6 Grafts
  CD_GRAFT_ACETAB: { verplicht: altijd },
  CD_GRAFT_FEM: { verplicht: altijd },
  CD_GRAFT_AUGM: { uit: (w) => !metCup(w), verplicht: metCup },
  CD_GRAFT_CEM_COMPON: { verplicht: altijd },
  CD_GRAFT_SUPP_RING: alsActief(metCup),

  // 3.7 Interface: acetabulair enkel bij volledige revisie van de acetabulaire component
  ...cementRegels("ACETAB", (w) => acetab(w) && tekst(w, "CD_REV_ACETAB_IMPLANT_PARTS") === ACETAB_VOLLEDIG),
  ...cementRegels("FEMO", () => true),
};

export const HEUP_THPR: FormulierConfig = {
  naam: "_3HeupTHPR",
  titel: "Registratie revisie heup prothese",
  voorvoegsel: "_3HeupTHPR_",
  sleutels: { TXR_THP_HEAD_LENGTH_OTH: "_3HeupTHP_TXR_THP_HEAD_LENGTH_OTH" },
  optiesVan: { CD_IMPLANT_HIP_REV_RSCT: "CD_IMPLANT_HIP_RSCT", CD_FEMO_SIZE: "CD_THP_FEMO_SIZE" },
  secties: SECTIES,
  labels: LABELS,
  soorten: SOORTEN,
  regels: REGELS,
  verplichteSecties: 7,
};
