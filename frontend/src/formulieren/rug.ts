// Rugchirurgie (`_3Rug`): velden uit curated_form_fields.spine, opslagsleutels `_3Spine_<code>`.
// Perop 3.1, Operatie 3.2 en Implantaat 3.3 moeten in orde zijn om op te slaan; Postoperatief 3.4 is optioneel (eigen blok, niet het gedeelde).
import { alsActief, altijd, lijst, tekst, wis, wisAlsNietAnders } from "./hulp";
import type { FormulierConfig, Regel, Sectie, Soort, Waarden } from "./types";

const ANDER = "other";
const CERVICAAL = "122494005";
const DORSAAL = "122495006";
const LUMBAAL = "122496007";
const SACRAAL = "87141009";

const SOORTEN: Record<string, Soort> = {
  CD_ADD_PATHO: "check", CD_SEC_DEGNRTN: "check", CD_CLINICAL_PRESENTATION: "check", CD_DEFRMY: "check", CD_INFECT_SPEC: "check",
  CD_LOC_TUMOR: "check", CD_REAS_REPEAT_SURGE: "check", CD_SPINE_LEVEL: "check", SPINEcervicaal: "check", SPINEdorsaal: "check",
  SPINElumbaal: "check", SPINEsacraal: "check", CD_FSN_MAT: "check", CD_SPINE_LUMB_FIXATION_COMPONENTS: "check",
  CD_POSTOP_GEN_COMPLIC: "check", CD_POSTOP_SURG_COMPLIC: "check", CD_REINTVENT_IDX_SURG: "check",
  CD_SCREWS: "vrij", EXTRA_INFO_DIAGNOSE: "vrij", EXTRA_INFO_INGREEP: "vrij", EXTRA_INFO_IMPLANTAAT: "vrij", DT_DISCH: "datum",
  CD_HOSP_STAY: "select", CD_DUR_OP: "select", CD_BILL: "tekst",
};

const LABELS: Record<string, string> = {
  CD_Techniek: "Techniek", CD_SPINE_LUMB_FIXATION_COMPONENTS: "Lumbale implantaatcomponenten", CD_BILL: "Operatienummer",
  EXTRA_INFO_DIAGNOSE: "Extra informatie diagnose", EXTRA_INFO_INGREEP: "Extra informatie ingreep", EXTRA_INFO_IMPLANTAAT: "Extra informatie implantaat",
  TX_SPINE_FIRM_OTHER: "Andere producent", TX_FIXATION_LUMB_OTHER: "Ander lumbaal implantaat", TX_FIXATION_CERV_OTHER: "Ander cervicaal implantaat",
  SPINEcervicaal: "Cervicale segmenten", SPINEdorsaal: "Dorsale segmenten", SPINElumbaal: "Lumbale segmenten", SPINEsacraal: "Sacrale segmenten",
  DT_DISCH: "Ontslagdatum", TX_CLINICAL_PRESENTATION: "Specifiëren andere klinische presentatie",
};

// "Vlot verloop" (zoals in Retool): ontslag morgen, geen complicaties of reïnterventies, verblijf zonder problemen, therapeutisch doel bereikt.
const vlotVerloop = (): Waarden => ({
  DT_DISCH: new Date(Date.now() + 24 * 3600 * 1000).toLocaleDateString("sv-SE", { timeZone: "Europe/Brussels" }),
  CD_POSTOP_SURG_COMPLIC: ["none"], CD_POSTOP_GEN_COMPLIC: ["none"], CD_REINTVENT_IDX_SURG: ["none"],
  CD_HOSP_STAY: "uneventful", CD_THERPC_GOA_DISCH: "1",
});

const SECTIES: Sectie[] = [
  { titel: "3.1 Peroperatieve gegevens", rijen: [
    { kolommen: [
      ["CD_BILL", "CD_SMOK", "asia_impairment_scale", "CD_PREV_SPINE_SURG_SAME_LVL", "CD_PREV_SPINE_SURG_OTH_LVL", "CD_DUR_SYMP_TREAT"],
      ["CD_MAIN_PATH", "TX_MAIN_PATH", "CD_PRM_DEGNRTN", "TX_PRM_DEGNRTN", "CD_SEC_DEGNRTN", "TX_SEC_DEGNRTN", "CD_LOC_TUMOR", "TX_LOC_TUMOR", "CD_INFECT_SPEC", "TX_INFECT_SPEC", "CD_REAS_REPEAT_SURGE", "TX_REAS_REPEAT_SURGE"],
      ["CD_ADD_PATHO", "TX_ADD_PATHO", "CD_SPL", "CD_DEFRMY", "TX_DEFRMY", "CD_CLINICAL_PRESENTATION", "TX_CLINICAL_PRESENTATION"]] },
    { kolommen: [["EXTRA_INFO_DIAGNOSE"]] }] },
  { titel: "3.2 Operatie", rijen: [
    { kolommen: [
      ["CD_SPINE_LEVEL", "SPINEcervicaal", "SPINEdorsaal", "SPINElumbaal", "SPINEsacraal", "CD_Techniek", "CD_HERNIA_TECHN", "CD_ENDO_INC"],
      ["CD_FSN_MAT", "TX_FSN_MAT", "CD_FIBROSIS", "CD_REDON", "CD_CSF_LEAK", "CD_WOUND_SUT", "CD_PROC_SPIN", "CD_DUR_OP", "CD_BLOOD_LOSS"]] },
    { kolommen: [["EXTRA_INFO_INGREEP"]] }] },
  { titel: "3.3 Implantaat", rijen: [
    { kolommen: [
      ["CD_IMPLANT_USE", "CD_SPINE_FIRM", "TX_SPINE_FIRM_OTHER", "CD_FIXATION_LUMB", "TX_FIXATION_LUMB_OTHER", "CD_FIXATION_CERV", "TX_FIXATION_CERV_OTHER"],
      ["CD_SPINE_LUMB_CAGE_COUNT", "CD_SPINE_LUMB_FIXATION_COMPONENTS", "CD_SCREWS"]] },
    { kolommen: [["EXTRA_INFO_IMPLANTAAT"]] }] },
  { titel: "3.4 Postoperatief", knoppen: [{ tekst: "Vlot verloop", waarden: vlotVerloop }], rijen: [
    { kolommen: [
      ["DT_DISCH", "CD_POSTOP_GEN_COMPLIC", "TX_POSTOP_GEN_COMPLIC", "CD_POSTOP_SURG_COMPLIC", "TX_POSTOP_SURG_COMPLIC", "CD_STA_SURG_COMPLIC"],
      ["CD_REINTVENT_IDX_SURG", "TX_REINTVENT_IDX_SURG", "CD_HOSP_STAY", "CD_THERPC_GOA_DISCH"]] }] },
];

const hoofd = (w: Waarden) => tekst(w, "CD_MAIN_PATH");
const bevat = (w: Waarden, c: string, v: string) => lijst(w, c).includes(v);
const niveau = (w: Waarden, n: string) => bevat(w, "CD_SPINE_LEVEL", n);
const implant = (w: Waarden) => tekst(w, "CD_IMPLANT_USE") === "1";

const spl = (w: Waarden) =>
  hoofd(w) === "5" || bevat(w, "CD_ADD_PATHO", "spondylolisthesis_non_degen") || tekst(w, "CD_PRM_DEGNRTN") === "7" || bevat(w, "CD_SEC_DEGNRTN", "degen_spondylolisthesis");
const deformiteit = (w: Waarden) =>
  hoofd(w) === "2" || tekst(w, "CD_PRM_DEGNRTN") === "6" || bevat(w, "CD_SEC_DEGNRTN", "degen_deformity");

// Een tekstveld bij een keuzeveld: enkel actief (en verplicht) als `other` gekozen is.
const alsAnder = (keuze: string, actief: (w: Waarden) => boolean = altijd): Regel => ({
  ...alsActief((w) => actief(w) && (hoofdAnder(w, keuze))),
});
const hoofdAnder = (w: Waarden, keuze: string) => (Array.isArray(w[keuze]) ? lijst(w, keuze) : [tekst(w, keuze)]).includes(ANDER);
const wisAnder = (tekstveld: string): Regel["bij"] => wisAlsNietAnders(tekstveld, ANDER);

// Segmentlijst per niveau: verplicht zodra het niveau gekozen is, anders gewist.
const segmenten = (n: string): Regel => ({ ...alsActief((w) => niveau(w, n)) });

const REGELS: Record<string, Regel> = {
  // 3.1
  CD_SMOK: { verplicht: altijd },
  asia_impairment_scale: { verplicht: altijd },
  CD_PREV_SPINE_SURG_SAME_LVL: { verplicht: altijd },
  CD_PREV_SPINE_SURG_OTH_LVL: { verplicht: altijd },
  CD_DUR_SYMP_TREAT: { verplicht: altijd },
  CD_MAIN_PATH: {
    verplicht: altijd,
    bij: (w, nieuw) => {
      if (nieuw !== "10") wis(w, "TX_MAIN_PATH");
      if (nieuw !== "1") wis(w, "CD_PRM_DEGNRTN", "TX_PRM_DEGNRTN", "CD_SEC_DEGNRTN", "TX_SEC_DEGNRTN", "CD_CLINICAL_PRESENTATION", "TX_CLINICAL_PRESENTATION");
      if (nieuw !== "8") wis(w, "CD_LOC_TUMOR", "TX_LOC_TUMOR");
      if (nieuw !== "7") wis(w, "CD_INFECT_SPEC", "TX_INFECT_SPEC");
      if (nieuw !== "9") wis(w, "CD_REAS_REPEAT_SURGE", "TX_REAS_REPEAT_SURGE");
    },
    fout: (w) => {
      const main: Record<string, string> = { "1": "degenerative_disease", "2": "non_degen_deformity", "3": "fracturetrauma", "4": "pathological_fracture", "5": "spondylolisthesis_non_degen", "6": "chiari", "7": "infection", "8": "tumor", "9": "repeat_surgery", "10": ANDER };
      return bevat(w, "CD_ADD_PATHO", main[hoofd(w)]) ? "De belangrijkste en de additionele pathologie mogen niet gelijk zijn." : undefined;
    },
  },
  TX_MAIN_PATH: alsActief((w) => hoofd(w) === "10"),
  CD_PRM_DEGNRTN: {
    ...alsActief((w) => hoofd(w) === "1"),
    bij: (w, nieuw) => { if (nieuw !== "13") wis(w, "TX_PRM_DEGNRTN"); },
    fout: (w) => {
      const prm: Record<string, string> = { "1": "disc_hernia", "2": "central_stenosis", "3": "lateral_stenosis", "4": "foraminal_stenosis", "5": "degen_disc_disease", "6": "degen_deformity", "7": "degen_spondylolisthesis", "8": "other_instability", "9": "myelopathy", "10": "facet_joint_arthrosis", "11": "synovial_cyst", "12": "si_joint", "13": ANDER };
      return bevat(w, "CD_SEC_DEGNRTN", prm[tekst(w, "CD_PRM_DEGNRTN")]) ? "De primaire en de secundaire degeneratie mogen niet gelijk zijn." : undefined;
    },
  },
  TX_PRM_DEGNRTN: { uit: (w) => hoofd(w) !== "1" || tekst(w, "CD_PRM_DEGNRTN") !== "13", verplicht: altijd },
  CD_SEC_DEGNRTN: { ...alsActief((w) => hoofd(w) === "1"), bij: wisAnder("TX_SEC_DEGNRTN") },
  TX_SEC_DEGNRTN: alsAnder("CD_SEC_DEGNRTN", (w) => hoofd(w) === "1"),
  CD_LOC_TUMOR: { ...alsActief((w) => hoofd(w) === "8"), bij: wisAnder("TX_LOC_TUMOR") },
  TX_LOC_TUMOR: alsAnder("CD_LOC_TUMOR", (w) => hoofd(w) === "8"),
  CD_INFECT_SPEC: { ...alsActief((w) => hoofd(w) === "7"), bij: wisAnder("TX_INFECT_SPEC") },
  TX_INFECT_SPEC: alsAnder("CD_INFECT_SPEC", (w) => hoofd(w) === "7"),
  CD_REAS_REPEAT_SURGE: { ...alsActief((w) => hoofd(w) === "9"), bij: wisAnder("TX_REAS_REPEAT_SURGE") },
  TX_REAS_REPEAT_SURGE: alsAnder("CD_REAS_REPEAT_SURGE", (w) => hoofd(w) === "9"),
  CD_ADD_PATHO: { verplicht: altijd, bij: wisAnder("TX_ADD_PATHO") },
  TX_ADD_PATHO: alsAnder("CD_ADD_PATHO"),
  CD_SPL: { ...alsActief(spl) },
  CD_DEFRMY: { ...alsActief(deformiteit), bij: wisAnder("TX_DEFRMY") },
  TX_DEFRMY: alsAnder("CD_DEFRMY", deformiteit),
  CD_CLINICAL_PRESENTATION: { ...alsActief((w) => hoofd(w) === "1"), bij: wisAnder("TX_CLINICAL_PRESENTATION") },
  TX_CLINICAL_PRESENTATION: alsAnder("CD_CLINICAL_PRESENTATION", (w) => hoofd(w) === "1"),

  // 3.2
  CD_SPINE_LEVEL: {
    verplicht: altijd,
    bij: (w, nieuw) => {
      const n = nieuw as string[];
      if (!n.includes(CERVICAAL)) wis(w, "SPINEcervicaal", "CD_FIXATION_CERV", "TX_FIXATION_CERV_OTHER");
      if (!n.includes(DORSAAL)) wis(w, "SPINEdorsaal");
      if (!n.includes(LUMBAAL)) wis(w, "SPINElumbaal", "CD_FIXATION_LUMB", "TX_FIXATION_LUMB_OTHER", "CD_SPINE_LUMB_CAGE_COUNT", "CD_SPINE_LUMB_FIXATION_COMPONENTS");
      if (!n.includes(SACRAAL)) wis(w, "SPINEsacraal");
    },
  },
  SPINEcervicaal: segmenten(CERVICAAL),
  SPINEdorsaal: segmenten(DORSAAL),
  SPINElumbaal: segmenten(LUMBAAL),
  SPINEsacraal: segmenten(SACRAAL),
  CD_Techniek: { verplicht: altijd, bij: (w, nieuw) => { if (nieuw === "open") wis(w, "CD_HERNIA_TECHN"); } },
  CD_HERNIA_TECHN: { uit: (w) => tekst(w, "CD_Techniek") === "open" },
  CD_FSN_MAT: { verplicht: altijd, bij: wisAnder("TX_FSN_MAT") },
  TX_FSN_MAT: alsAnder("CD_FSN_MAT"),

  // 3.3
  CD_IMPLANT_USE: {
    verplicht: altijd,
    bij: (w, nieuw) => {
      if (nieuw !== "1") wis(w, "CD_SPINE_FIRM", "TX_SPINE_FIRM_OTHER", "CD_FIXATION_LUMB", "TX_FIXATION_LUMB_OTHER", "CD_FIXATION_CERV", "TX_FIXATION_CERV_OTHER", "CD_SPINE_LUMB_CAGE_COUNT", "CD_SPINE_LUMB_FIXATION_COMPONENTS", "CD_SCREWS");
    },
  },
  CD_SPINE_FIRM: { ...alsActief(implant), bij: wisAnder("TX_SPINE_FIRM_OTHER") },
  TX_SPINE_FIRM_OTHER: alsAnder("CD_SPINE_FIRM", implant),
  CD_FIXATION_LUMB: { uit: (w) => !implant(w) || !niveau(w, LUMBAAL), bij: wisAnder("TX_FIXATION_LUMB_OTHER") },
  TX_FIXATION_LUMB_OTHER: { uit: (w) => !implant(w) || !niveau(w, LUMBAAL) || tekst(w, "CD_FIXATION_LUMB") !== ANDER },
  CD_FIXATION_CERV: { uit: (w) => !implant(w) || !niveau(w, CERVICAAL), bij: wisAnder("TX_FIXATION_CERV_OTHER") },
  TX_FIXATION_CERV_OTHER: { uit: (w) => !implant(w) || !niveau(w, CERVICAAL) || tekst(w, "CD_FIXATION_CERV") !== ANDER },
  CD_SPINE_LUMB_CAGE_COUNT: { uit: (w) => !implant(w) || !niveau(w, LUMBAAL) },
  CD_SPINE_LUMB_FIXATION_COMPONENTS: { uit: (w) => !implant(w) || !niveau(w, LUMBAAL) },
  CD_SCREWS: { uit: (w) => !implant(w) },

  // 3.4: allemaal optioneel
  CD_POSTOP_GEN_COMPLIC: { bij: wisAnder("TX_POSTOP_GEN_COMPLIC") },
  TX_POSTOP_GEN_COMPLIC: { uit: (w) => !hoofdAnder(w, "CD_POSTOP_GEN_COMPLIC") },
  CD_POSTOP_SURG_COMPLIC: {
    bij: (w, nieuw) => {
      if (!(nieuw as string[]).includes(ANDER)) wis(w, "TX_POSTOP_SURG_COMPLIC");
      if ((nieuw as string[]).includes("none")) wis(w, "CD_STA_SURG_COMPLIC");
    },
  },
  TX_POSTOP_SURG_COMPLIC: { uit: (w) => !hoofdAnder(w, "CD_POSTOP_SURG_COMPLIC") },
  CD_STA_SURG_COMPLIC: { uit: (w) => bevat(w, "CD_POSTOP_SURG_COMPLIC", "none") },
  CD_REINTVENT_IDX_SURG: { bij: wisAnder("TX_REINTVENT_IDX_SURG") },
  TX_REINTVENT_IDX_SURG: { uit: (w) => !hoofdAnder(w, "CD_REINTVENT_IDX_SURG") },
};

export const RUG: FormulierConfig = {
  naam: "_3Rug",
  titel: "Registratie rugchirurgie",
  voorvoegsel: "_3Spine_",
  secties: SECTIES,
  labels: LABELS,
  soorten: SOORTEN,
  regels: REGELS,
  verplichteSecties: 3,
  // Het operatienummer is een voorstel uit de tarificatie (hoogste N-waarde); niet verplicht en aanpasbaar door de arts.
  beginwaarden: (data): Waarden => (data.operatienummer ? { CD_BILL: data.operatienummer } : ({} as Waarden)),
  optiesVan: { CD_SPINE_LUMB_FIXATION_COMPONENTS: "CD_SPINE_LUMB_IMPLANT_COMPONENTS" },
  // CD_Techniek staat niet in de database.
  opties: (c) => (c === "CD_Techniek" ? [{ label: "Open operatie", waarde: "open" }, { label: "Endoscopisch", waarde: "endoscopisch" }] : undefined),
};
