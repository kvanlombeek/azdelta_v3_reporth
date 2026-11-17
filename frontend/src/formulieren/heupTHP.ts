// Totale heupprothese (`_3HeupTHP`): velden uit curated_form_fields.thptkp, domein 'heupprothese'.
import { ANDERS, altijd, alsActief, cementRegels, tekst, wis, wisAlsNietAnders } from "./hulp";
import { POSTOP_LABELS, POSTOP_REGELS, POSTOP_SOORTEN, postopSectie, isPostop } from "./postop";
import type { FormulierConfig, Regel, Sectie, Soort, Waarden } from "./types";

const ROBOT_JA = "711364006";
const THP = "304120007"; // totale heupprothese
const DUBBEL = "IM0001"; // totale dubbel mobiliteit prothese
const HEMI = "IM0002"; // hemi unipolaire
const BHP = "469999008"; // bipolaire femurkopcomponent
const RESURFACING = "465954006";
const RESURF_FEMUR_CUP = "IM0034"; // resurfacing: femoraal + cup
const ROBOT_MAKO = "TR0002";

const SOORTEN: Record<string, Soort> = {
  CD_USE_NAV: "check", CD_USE_AR: "check", CD_GRAFT_FEM: "check", CD_GRAFT_ACETAB: "check",
  CD_THP_CUP_NAME: "select", CD_THP_CUP_INSERT: "select", CD_THP_FEMO_NAME: "select", CD_ACETAB_CEM_AB: "select", CD_FEMO_CEM_AB: "select",
  EXTRA_INFO_DIAGNOSE: "vrij", EXTRA_INFO_PROCEDURE: "vrij",
  CD_ACETAB_CEM_NO_AB: "tekst", CD_FEMO_CEM_NO_AB: "tekst", CD_THP_CUP_SIZE: "tekst", CD_BHP_DIA: "tekst", CD_FEMO_SIZE: "tekst",
  CD_THP_CUP_AV_PLANNED: "tekst", CD_THP_CUP_AV_DEFIN: "tekst", CD_THP_CUP_ABD_PLANNED: "tekst", CD_THP_CUP_ABD_DEFIN: "tekst",
  CD_THP_FEMO_HEAD_SIZE_OTH: "tekst", ...POSTOP_SOORTEN,
};

const LABELS: Record<string, string> = {
  CD_DIAGS: "Diagnose primair", TX_DIAGS_OTH: "Andere diagnose", EXTRA_INFO_DIAGNOSE: "Extra informatie diagnose",
  CD_PROC_REM_OSTS_MAT: "THP na verwijderen osteosynthese", CD_USE_ROBOT: "Gebruik robot?", CD_SURGL_APPR_TROCHA: "Trochanter osteotomie",
  CD_TPE_ROBOT: "Type robot", TX_MODEL_ROBOT: "Model robot", TX_TPE_ROBOT_OTH: "Ander type robot",
  CD_INSTRU_USE: "Gebruik specifiek instrument", TX_INSTRU_MANU: "Naam instrument", TX_TPE_INSTRU: "Type instrument",
  CD_IMPLANT_HIP_RESURF: "Resurfacing type", CD_IMPLANT_HIP: "Type implantaat", CD_IMPLANT_HIP_RSCT: "Resectie prothese",
  CD_FRICT_TORQ_RESURF: "Wrijvingskoppel bij resurfacing", CD_IMPLANT_HIP_RSCT_TPE_FEM: "Type resectie prothese", CD_IMPLANT_HIP_RSCT_TPE: "Type resectie prothese",
  CD_FRICT_TORQ_HEAD: "Kopje bij dubbele mobiliteitsprothese", TX_FRICT_TORQ_HEAD: "Ander kopje", CD_FRICT_TORQ: "Wrijvingskoppel",
  CD_FRICT_TORQ_CUP: "Frictiekoppel cup dubbele mobiliteitsprothese", TX_FRICT_TORQ_CUP_OTH: "Ander kopje", CD_IMPLANT_HIP_HEMI: "Hemi unipolaire type",
  CD_MODL_NECK: "Gebruik modulaire hals", CD_MODL_NECK_DRCT_OFFS: "Offset", CD_MODL_NECK_PROX_BOD: "Gebruik modulaire proximal body",
  CD_THP_CUP_NAME: "Merk cup", TX_THP_CUP_NAME_OTH: "Naam cup", CD_THP_CUP_SIZE: "Maat cup", CD_BHP_DIA: "Maat cup bij BHP",
  CD_THP_CUP_AV_PLANNED: "Geplande anteversie van de cup", CD_THP_CUP_AV_DEFIN: "Gerealiseerde (definitieve) anteversie van de cup",
  CD_THP_CUP_ABD_PLANNED: "Geplande abductie van de cup", CD_THP_CUP_ABD_DEFIN: "Gerealiseerde (definitieve) abductie van de cup",
  CD_THP_CUP_INSERT: "Cup insert type", CD_THP_FEMO_NAME: "Merk femorale component", TX_THP_FEMO_NAME_OTH: "Ander merk femorale component",
  CD_FEMO_SIZE: "Maat femorale component", CD_THP_FEMO_HEAD_TPE: "Materiaal femur kop", CD_THP_FEMO_HEAD_SIZE: "Diameter kopje",
  CD_THP_FEMO_HEAD_SIZE_OTH: "Andere maat kopje", CD_THP_HEAD_LENGTH: "Lengte kopje", TX_THP_HEAD_LENGTH_OTHER: "Andere maat of type kopje",
  CD_GRAFT_FEM: "Gebruik graft femoraal", CD_GRAFT_ACETAB: "Gebruik graft acetabulair", CD_GRAFT_AUGM: "Augment gebruik",
  CD_GRAFT_CEM_COMPON: "Cement voor fixatie componenten onderling (insert in cup of ring, augments en cup)", CD_GRAFT_SUPP_RING: "Gebruik steunring",
  CD_ACETAB_CEM: "Gebruik cement acetabulair", CD_ACETAB_CEM_AB: "Cement naam met antibiotica", CD_ACETAB_CEM_NO_AB: "Cement naam zonder antibiotica",
  CD_FEMO_CEM: "Gebruik cement femoraal", CD_FEMO_CEM_AB: "Cement naam met antibiotica", CD_FEMO_CEM_NO_AB: "Cement naam zonder antibiotica",
  EXTRA_INFO_PROCEDURE: "Bijkomende informatie over de ingreep", ...POSTOP_LABELS,
};

const SECTIES: Sectie[] = [
  { titel: "3.1 Diagnose", rijen: [{ kolommen: [["CD_DIAGS", "TX_DIAGS_OTH"]] }, { kolommen: [["EXTRA_INFO_DIAGNOSE"]] }] },
  { titel: "3.2 Ingreep details", rijen: [{ kolommen: [
    ["CD_PROC_REM_OSTS_MAT", "CD_SURGL_APPR", "CD_SURGL_APPR_FEMO", "CD_SURGL_APPR_TROCHA", "CD_USE_NAV", "CD_USE_AR"],
    ["CD_USE_ROBOT", "CD_TPE_ROBOT", "TX_TPE_ROBOT_OTH", "TX_MODEL_ROBOT", "CD_INSTRU_USE", "TX_INSTRU_MANU", "TX_TPE_INSTRU"]] }] },
  { titel: "3.3 Implantaat", rijen: [
    { kolommen: [
      ["CD_IMPLANT_HIP", "CD_IMPLANT_HIP_RESURF", "CD_FRICT_TORQ_RESURF", "CD_IMPLANT_HIP_HEMI", "CD_FRICT_TORQ", "CD_FRICT_TORQ_HEAD", "TX_FRICT_TORQ_HEAD", "CD_FRICT_TORQ_CUP", "TX_FRICT_TORQ_CUP_OTH"],
      ["CD_IMPLANT_HIP_RSCT", "CD_IMPLANT_HIP_RSCT_TPE_FEM", "CD_IMPLANT_HIP_RSCT_TPE", "# Modulaire hals", "CD_MODL_NECK", "CD_MODL_NECK_DRCT_FRONTL", "CD_MODL_NECK_DRCT_LTRL", "CD_MODL_NECK_DRCT_OFFS", "CD_MODL_NECK_PROX_BOD"]] }] },
  { titel: "3.4 Maten implantaten", rijen: [{ kolommen: [
    ["# Cup", "CD_THP_CUP_NAME", "TX_THP_CUP_NAME_OTH", "CD_THP_CUP_SIZE", "CD_BHP_DIA", "CD_THP_CUP_INSERT", "CD_THP_CUP_AV_PLANNED", "CD_THP_CUP_AV_DEFIN", "CD_THP_CUP_ABD_PLANNED", "CD_THP_CUP_ABD_DEFIN"],
    ["# Femorale component", "CD_THP_FEMO_NAME", "TX_THP_FEMO_NAME_OTH", "CD_FEMO_SIZE", "CD_THP_FEMO_HEAD_TPE", "CD_THP_FEMO_HEAD_SIZE", "CD_THP_FEMO_HEAD_SIZE_OTH", "CD_THP_HEAD_LENGTH", "TX_THP_HEAD_LENGTH_OTHER"]] }] },
  { titel: "3.5 Graft", rijen: [{ kolommen: [["CD_GRAFT_FEM", "CD_GRAFT_ACETAB"], ["CD_GRAFT_AUGM", "CD_GRAFT_CEM_COMPON", "CD_GRAFT_SUPP_RING"]] }] },
  { titel: "3.6 Interface", rijen: [{ koppen: ["Acetabulair", "Femoraal"], kolommen: [
    ["CD_ACETAB_CEM", "CD_ACETAB_CEM_AB", "CD_ACETAB_CEM_NO_AB"], ["CD_FEMO_CEM", "CD_FEMO_CEM_AB", "CD_FEMO_CEM_NO_AB"]] }] },
  { titel: "3.7 Extra informatie over de ingreep", rijen: [{ kolommen: [["EXTRA_INFO_PROCEDURE"]] }] },
  postopSectie("Heup"),
];

const implant = (w: Waarden) => tekst(w, "CD_IMPLANT_HIP");
const isEen = (w: Waarden, ...soorten: string[]) => soorten.includes(implant(w));
const resurfCup = (w: Waarden) => implant(w) === RESURFACING && tekst(w, "CD_IMPLANT_HIP_RESURF") === RESURF_FEMUR_CUP;
const metCup = (w: Waarden) => isEen(w, THP, DUBBEL) || resurfCup(w);
const wrijving = (w: Waarden) => isEen(w, THP, BHP) || resurfCup(w);
const resectie = (w: Waarden) => tekst(w, "CD_IMPLANT_HIP_RSCT") === "1";
const robot = (w: Waarden) => tekst(w, "CD_USE_ROBOT") === ROBOT_JA;
const instrument = (w: Waarden) => tekst(w, "CD_INSTRU_USE") === "1";
const modulaireHals = (w: Waarden) => isEen(w, THP, DUBBEL, BHP);
// Verklaart een "Andere …"-tekstveld: enkel actief (niet verplicht) als het keuzeveld 'anders' heeft.
const ofAnders = (keuze: string, extra: (w: Waarden) => boolean = () => true): Regel => ({ uit: (w) => !(extra(w) && tekst(w, keuze) === ANDERS) });

const REGELS: Record<string, Regel> = {
  // 3.1 Diagnose
  CD_DIAGS: { verplicht: altijd, bij: wisAlsNietAnders("TX_DIAGS_OTH") },
  TX_DIAGS_OTH: alsActief((w) => tekst(w, "CD_DIAGS") === ANDERS),

  // 3.2 Ingreep details
  CD_PROC_REM_OSTS_MAT: { verplicht: altijd },
  CD_SURGL_APPR: { verplicht: altijd },
  CD_SURGL_APPR_FEMO: { verplicht: altijd },
  CD_SURGL_APPR_TROCHA: { verplicht: altijd },
  CD_USE_NAV: { verplicht: altijd },
  CD_USE_AR: { verplicht: altijd },
  CD_USE_ROBOT: {
    verplicht: altijd,
    bij: (w, nieuw) => {
      if (nieuw === ROBOT_JA) {
        w.CD_TPE_ROBOT = ROBOT_MAKO;
        w.TX_MODEL_ROBOT = "MAKO";
      } else {
        wis(w, "CD_TPE_ROBOT", "TX_MODEL_ROBOT", "TX_TPE_ROBOT_OTH");
      }
    },
  },
  CD_TPE_ROBOT: {
    ...alsActief(robot),
    bij: (w, nieuw) => {
      if (nieuw === ROBOT_MAKO) {
        w.TX_MODEL_ROBOT = "MAKO";
        w.CD_THP_CUP_NAME = "Trident";
      } else {
        wis(w, "TX_MODEL_ROBOT", "CD_THP_CUP_NAME");
      }
      if (nieuw !== ANDERS) wis(w, "TX_TPE_ROBOT_OTH");
    },
  },
  TX_MODEL_ROBOT: alsActief(robot),
  TX_TPE_ROBOT_OTH: alsActief((w) => robot(w) && tekst(w, "CD_TPE_ROBOT") === ANDERS),
  CD_INSTRU_USE: { verplicht: altijd, bij: (w, nieuw) => { if (nieuw !== "1") wis(w, "TX_INSTRU_MANU", "TX_TPE_INSTRU"); } },
  TX_INSTRU_MANU: alsActief(instrument),
  TX_TPE_INSTRU: alsActief(instrument),

  // 3.3 Implantaat
  CD_IMPLANT_HIP: { verplicht: altijd },
  CD_IMPLANT_HIP_RESURF: alsActief((w) => implant(w) === RESURFACING),
  CD_FRICT_TORQ_RESURF: { uit: (w) => implant(w) !== RESURFACING },
  CD_IMPLANT_HIP_RSCT: { verplicht: altijd },
  CD_IMPLANT_HIP_RSCT_TPE_FEM: alsActief((w) => resectie(w) && !isEen(w, THP, DUBBEL)),
  CD_IMPLANT_HIP_RSCT_TPE: alsActief((w) => resectie(w) && isEen(w, THP, DUBBEL)),
  CD_FRICT_TORQ: alsActief(wrijving),
  CD_FRICT_TORQ_HEAD: { ...alsActief((w) => implant(w) === DUBBEL), bij: wisAlsNietAnders("TX_FRICT_TORQ_HEAD") },
  TX_FRICT_TORQ_HEAD: ofAnders("CD_FRICT_TORQ_HEAD", (w) => implant(w) === DUBBEL),
  CD_FRICT_TORQ_CUP: { ...alsActief((w) => implant(w) === DUBBEL), bij: wisAlsNietAnders("TX_FRICT_TORQ_CUP_OTH") },
  TX_FRICT_TORQ_CUP_OTH: ofAnders("CD_FRICT_TORQ_CUP", (w) => implant(w) === DUBBEL),
  CD_IMPLANT_HIP_HEMI: alsActief((w) => implant(w) === HEMI),
  CD_MODL_NECK: alsActief(modulaireHals),
  CD_MODL_NECK_DRCT_FRONTL: alsActief((w) => tekst(w, "CD_MODL_NECK") === "1"),
  CD_MODL_NECK_DRCT_LTRL: alsActief((w) => tekst(w, "CD_MODL_NECK") === "1"),
  CD_MODL_NECK_DRCT_OFFS: alsActief((w) => tekst(w, "CD_MODL_NECK") === "0"),
  CD_MODL_NECK_PROX_BOD: { uit: (w) => !modulaireHals(w) },

  // 3.4 Maten implantaten
  CD_THP_CUP_NAME: { ...alsActief(metCup), bij: wisAlsNietAnders("TX_THP_CUP_NAME_OTH") },
  TX_THP_CUP_NAME_OTH: ofAnders("CD_THP_CUP_NAME", metCup),
  CD_THP_CUP_SIZE: { uit: (w) => !metCup(w) },
  CD_BHP_DIA: { uit: (w) => implant(w) !== BHP },
  CD_THP_CUP_AV_PLANNED: { uit: (w) => !robot(w) },
  CD_THP_CUP_AV_DEFIN: { uit: (w) => !robot(w) },
  CD_THP_CUP_ABD_PLANNED: { uit: (w) => !robot(w) },
  CD_THP_CUP_ABD_DEFIN: { uit: (w) => !robot(w) },
  CD_THP_CUP_INSERT: { uit: (w) => isEen(w, HEMI, BHP) },
  CD_THP_FEMO_NAME: { verplicht: altijd, bij: wisAlsNietAnders("TX_THP_FEMO_NAME_OTH") },
  TX_THP_FEMO_NAME_OTH: ofAnders("CD_THP_FEMO_NAME"),
  CD_THP_FEMO_HEAD_SIZE: { bij: wisAlsNietAnders("CD_THP_FEMO_HEAD_SIZE_OTH") },
  CD_THP_FEMO_HEAD_SIZE_OTH: ofAnders("CD_THP_FEMO_HEAD_SIZE"),
  CD_THP_HEAD_LENGTH: { bij: wisAlsNietAnders("TX_THP_HEAD_LENGTH_OTHER") },
  TX_THP_HEAD_LENGTH_OTHER: ofAnders("CD_THP_HEAD_LENGTH"),

  // 3.5 Graft
  CD_GRAFT_FEM: { verplicht: altijd },
  CD_GRAFT_ACETAB: { verplicht: altijd },
  CD_GRAFT_AUGM: { verplicht: metCup },
  CD_GRAFT_CEM_COMPON: { verplicht: altijd },
  CD_GRAFT_SUPP_RING: alsActief(metCup),

  // 3.6 Interface: cement acetabulair (naam zonder antibiotica is hier een tekstveld) en femoraal
  ...cementRegels("ACETAB", (w) => implant(w) !== BHP),
  ...cementRegels("FEMO", () => true),
};

export const HEUP_THP: FormulierConfig = {
  naam: "_3HeupTHP",
  titel: "Registratie heup prothese",
  voorvoegsel: "_3HeupTHP_",
  zonderVoorvoegsel: isPostop,
  secties: SECTIES,
  labels: LABELS,
  soorten: SOORTEN,
  regels: { ...POSTOP_REGELS, ...REGELS },
  verplichteSecties: 6,
  opties: (c, data) => (c.endsWith("_CEM_AB") ? data.cementen.CEMENT_NAME_81 : undefined),
};
