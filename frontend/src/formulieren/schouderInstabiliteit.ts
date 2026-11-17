// Schouderinstabiliteit (`_3SchouderInstabiliteit`): velden uit curated_form_fields.schouder. Artroscopische en open ingreep (Latarjet) hebben elk
// een eigen sectie; welke zichtbaar is, hangt af van het type ingreep. Het peroperatieve en postoperatieve blok zijn gedeeld.
import { altijd, tekst } from "./hulp";
import { PEROP_LABELS, PEROP_REGELS, PEROP_SOORTEN, isPerop, peroperatieveSectie } from "./perop";
import { POSTOP_LABELS, POSTOP_REGELS, POSTOP_SOORTEN, postopSectie, isPostop } from "./postop";
import type { FormulierConfig, Regel, Sectie, Soort, Waarden } from "./types";

const ARTROSCOPIE = "artroscopie";
const OPEN = "open_ingreep";
// Open ingreep (Latarjet) bij deze procedures, anders artroscopie.
const OPEN_PROCEDURES = ["699244005_E1", "699244005_E0"];

const SOORTEN: Record<string, Soort> = {
  CD_BANKART_LESION: "check", CD_BANKART_REPAIR: "check", Open_CD_BANKART_LESION: "check",
  CD_LABRUM_LOC_FROM: "select", CD_LABRUM_LOC_TO: "select", TX_LABRUM_ANCHOR_POS: "select", Open_CD_TSP_SCREWS_ANT: "select", Open_CD_TSP_SCREWS_INF: "select",
  MS_GLENO_CHOND_SIZE: "tekst", MS_LABRUM_ANCHORS_NR: "tekst", ...PEROP_SOORTEN, ...POSTOP_SOORTEN,
};

const LABELS: Record<string, string> = {
  CD_INGREEP_TYPE: "Type ingreep", CD_FIXATION: "Type labrumanker", MS_GLENO_CHOND_SIZE: "Grootte glenoïdaal kraakbeenletsel (mm)",
  MS_LABRUM_ANCHORS_NR: "Aantal labrumankers", ...PEROP_LABELS, ...POSTOP_LABELS,
};

const SECTIES: Sectie[] = [
  peroperatieveSectie({ garrot: false }),
  { titel: "Type ingreep", rijen: [{ kolommen: [["CD_INGREEP_TYPE"]] }] },
  { titel: "3A Arthroscopische ingreep", toon: (w: Waarden) => tekst(w, "CD_INGREEP_TYPE") === ARTROSCOPIE, rijen: [
    { kolommen: [["CD_BANKART_LESION", "CD_BANKART_REPAIR"], ["# Instabiliteitsonderzoek", "CD_INSTAB_UON_ANT_SHIFT", "CD_INSTAB_UON_POST_SHIFT", "CD_INSTAB_UON_SULCUS", "CD_INSTAB_UON_SULCUS_GRAD"]] },
    { kolommen: [
      ["# Arthroscopische inspectie", "CD_LABRUM_LOC_FROM", "CD_LABRUM_LOC_TO", "CD_LABRUM_DIR", "CD_SLAP_LESION", "MS_GLENO_CHOND_SIZE", "CD_GLENO_CHOND_LAESION"],
      ["CD_HILL_SACHS", "CD_REMPLISSAGE_IND", "CD_HILL_SACHS_TRACK", "CD_REMPLISSAGE_IMPLANT", "CD_ROTATOR_CUFF"],
      ["# Herstel", "MS_LABRUM_ANCHORS_NR", "TX_LABRUM_ANCHOR_POS", "CD_FIXATION"]] }] },
  { titel: "3B Open ingreep (Latarjet)", toon: (w: Waarden) => tekst(w, "CD_INGREEP_TYPE") === OPEN, rijen: [
    { kolommen: [["Open_CD_BANKART_LESION"], ["# Instabiliteitsonderzoek", "Open_CD_INSTAB_UON_ANT_SHIFT", "Open_CD_INSTAB_UON_POST_SHIFT", "Open_CD_INSTAB_UON_SULCUS", "Open_CD_INSTAB_UON_SULCUS_GRAD"]] },
    { kolommen: [["# Gebruikte componenten", "Open_CD_TSP_SCREWS_ANT", "Open_CD_TSP_SCREWS_INF", "Open_CD_LATARJET_FIXATION"]] }] },
  postopSectie("Schouder", "Postoperatief beleid"),
];

const hillSachs = (w: Waarden) => tekst(w, "CD_HILL_SACHS") === "1";

const REGELS: Record<string, Regel> = {
  CD_INGREEP_TYPE: { verplicht: altijd },
  CD_BANKART_LESION: { verplicht: altijd },
  CD_BANKART_REPAIR: { verplicht: altijd },
  Open_CD_BANKART_LESION: { verplicht: altijd },
  CD_REMPLISSAGE_IND: { uit: (w) => !hillSachs(w) },
  CD_HILL_SACHS_TRACK: { uit: (w) => !hillSachs(w) },
  CD_REMPLISSAGE_IMPLANT: { uit: (w) => !hillSachs(w) },
};

export const SCHOUDER_INSTABILITEIT: FormulierConfig = {
  naam: "_3SchouderInstabiliteit",
  titel: "Registratie schouder instabiliteit",
  voorvoegsel: "_3SchouderInstabiliteit_",
  // Drie velden staan in Retool historisch onder `_SchouderInstabiliteit_` (zonder 3).
  sleutels: {
    CD_LABRUM_LOC_FROM: "_SchouderInstabiliteit_CD_LABRUM_LOC_FROM",
    CD_LABRUM_LOC_TO: "_SchouderInstabiliteit_CD_LABRUM_LOC_TO",
    TX_LABRUM_ANCHOR_POS: "_SchouderInstabiliteit_TX_LABRUM_ANCHOR_POS",
  },
  zonderVoorvoegsel: (c) => isPostop(c) || isPerop(c),
  optiesVan: {
    CD_FIXATION: "CD_LABRUM_ANCHOR", Open_CD_BANKART_LESION: "CD_BANKART_LESION", Open_CD_INSTAB_UON_ANT_SHIFT: "CD_INSTAB_UON_ANT_SHIFT",
    Open_CD_INSTAB_UON_POST_SHIFT: "CD_INSTAB_UON_POST_SHIFT", Open_CD_INSTAB_UON_SULCUS: "CD_INSTAB_UON_SULCUS",
    Open_CD_INSTAB_UON_SULCUS_GRAD: "CD_INSTAB_UON_SULCUS_GRAD", Open_CD_TSP_SCREWS_ANT: "CD_TSP_SCREWS_ANT", Open_CD_TSP_SCREWS_INF: "CD_TSP_SCREWS_INF",
    Open_CD_LATARJET_FIXATION: "CD_LATARJET_FIXATION",
  },
  secties: SECTIES,
  labels: LABELS,
  soorten: SOORTEN,
  regels: { ...PEROP_REGELS, ...POSTOP_REGELS, ...REGELS },
  verplichteSecties: 4,
  beginwaarden: (data) => ({ CD_INGREEP_TYPE: data.procedures.some((p) => OPEN_PROCEDURES.includes(p.procedure_key)) ? OPEN : ARTROSCOPIE }),
  opties: (c) => (c === "CD_INGREEP_TYPE" ? [{ label: "Artroscopie", waarde: ARTROSCOPIE }, { label: "Open ingreep", waarde: OPEN }] : undefined),
};
