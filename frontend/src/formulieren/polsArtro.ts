// Pols-artroscopie (`_3PolsArtro`): velden uit curated_form_fields.handpols en (portals, anesthesie) algemene_velden. Niets is verplicht.
import { ANDERS, lijst, tekst } from "./hulp";
import { POSTOP_LABELS, POSTOP_REGELS, POSTOP_SECTIE, POSTOP_SOORTEN, isPostop } from "./postop";
import type { FormulierConfig, Regel, Sectie, Soort, Waarden } from "./types";

const SOORTEN: Record<string, Soort> = {
  CA_ARTRO_PORTALS: "check", CA_ANESTESIE: "check", CD_WRIST_ARTRO_DIAGNOSIS: "check", CD_WRIST_ARTRO_RADIOCARPAL_LESION: "check",
  CD_WRIST_ARTRO_CARTILAGE_LOC_RADIOCARPAL: "check", CD_WRIST_ARTRO_SYNOVITIS_RADIOCARPAL: "check", CD_WRIST_ARTRO_SYNOVITIS_MIDCARPAL: "check",
  CD_WRIST_ARTRO_MIDCARPAL_LESION: "check", CD_WRIST_ARTRO_CARTILAGE_LOC_MIDCARPAL: "check", CD_WRIST_ARTRO_DRUJ_LESION: "check",
  CD_WRIST_ARTRO_TFCC_REINSERT: "check", CD_WRIST_ARTRO_TREAT_OPTIONS: "check", CD_WRIST_ARTRO_DIC_REINSERT: "check",
  CD_WRIST_ARTRO_SCAFOID_NONUNION_TREAT: "check", CD_WRIST_ARTRO_SCAPHOLUNAR_TREAT: "check", ExtraInfo: "vrij", ...POSTOP_SOORTEN,
};

const LABELS: Record<string, string> = {
  CA_ARTRO_PORTALS: "Portals", CA_ARTRO_PORTALS_OTH: "Andere portals - niet in de lijst", CA_ANESTESIE: "Anestesie type",
  CA_ANESTESIE_OTH: "Andere anestesie - niet in de lijst", CD_WRIST_ARTRO_DIAGNOSIS_OTH: "Andere diagnose", ExtraInfo: "Extra informatie",
  ...POSTOP_LABELS,
};

const SECTIES: Sectie[] = [
  { titel: "3.1 Pols inspectie", rijen: [
    { kolommen: [["CA_ANESTESIE", "CA_ANESTESIE_OTH", "CA_ARTRO_PORTALS", "CA_ARTRO_PORTALS_OTH"], ["CD_WRIST_ARTRO_DIAGNOSIS", "CD_WRIST_ARTRO_DIAGNOSIS_OTH"]] },
    { kolommen: [
      ["# Radio-carpaal compartiment", "CD_WRIST_ARTRO_RADIOCARPAL_LESION", "CD_WRIST_ARTRO_CARTILAGE_LOC_RADIOCARPAL", "CD_WRIST_ARTRO_SYNOVITIS_RADIOCARPAL", "CD_WRIST_ARTRO_TFCC_CLAS"],
      ["# Mid-carpaal compartiment", "CD_WRIST_ARTRO_MIDCARPAL_LESION", "CD_WRIST_ARTRO_CARTILAGE_LOC_MIDCARPAL", "CD_WRIST_ARTRO_SYNOVITIS_MIDCARPAL", "CD_WRIST_ARTRO_EWAS_CLAS"],
      ["# Distaal radio-ulnair compartiment (DRUJ)", "CD_WRIST_ARTRO_DRUJ_LESION"]] }] },
  { titel: "3.2 Behandeling", rijen: [{ kolommen: [
    ["CD_WRIST_ARTRO_TREAT_OPTIONS"],
    ["CD_WRIST_ARTRO_TFCC_REINSERT", "CD_WRIST_ARTRO_DIC_REINSERT", "CD_WRIST_ARTRO_SCAFOID_NONUNION_TREAT", "CD_WRIST_ARTRO_SCAPHOLUNAR_TREAT"]] }] },
  { titel: "3.3 Extra informatie ingreep", rijen: [{ kolommen: [["ExtraInfo"]] }] },
  POSTOP_SECTIE,
];

// Een detailveld is enkel actief als het gekozen onderdeel (een checkboxgroep) de waarde bevat.
const als = (bron: string, waarde: string) => (w: Waarden) => !lijst(w, bron).includes(waarde);
const uitTenzij = (bron: string, waarde: string): Regel => ({ uit: als(bron, waarde) });
const behandeling = (waarde: string) => uitTenzij("CD_WRIST_ARTRO_TREAT_OPTIONS", waarde);

const REGELS: Record<string, Regel> = {
  CA_ANESTESIE: { bij: (w, nieuw) => { if (!(nieuw as string[]).includes(ANDERS)) delete w.CA_ANESTESIE_OTH; } },
  CA_ANESTESIE_OTH: uitTenzij("CA_ANESTESIE", ANDERS),
  CA_ARTRO_PORTALS: { bij: (w, nieuw) => { if (!(nieuw as string[]).includes(ANDERS)) delete w.CA_ARTRO_PORTALS_OTH; } },
  CA_ARTRO_PORTALS_OTH: uitTenzij("CA_ARTRO_PORTALS", ANDERS),
  CD_WRIST_ARTRO_DIAGNOSIS: { bij: (w, nieuw) => { if (!(nieuw as string[]).includes(ANDERS)) delete w.CD_WRIST_ARTRO_DIAGNOSIS_OTH; } },
  CD_WRIST_ARTRO_DIAGNOSIS_OTH: uitTenzij("CD_WRIST_ARTRO_DIAGNOSIS", ANDERS),

  CD_WRIST_ARTRO_CARTILAGE_LOC_RADIOCARPAL: uitTenzij("CD_WRIST_ARTRO_RADIOCARPAL_LESION", "429052003"),
  CD_WRIST_ARTRO_SYNOVITIS_RADIOCARPAL: uitTenzij("CD_WRIST_ARTRO_RADIOCARPAL_LESION", "1255982007"),
  CD_WRIST_ARTRO_TFCC_CLAS: uitTenzij("CD_WRIST_ARTRO_RADIOCARPAL_LESION", "281524009"),
  CD_WRIST_ARTRO_SYNOVITIS_MIDCARPAL: uitTenzij("CD_WRIST_ARTRO_MIDCARPAL_LESION", "1255982007"),
  CD_WRIST_ARTRO_CARTILAGE_LOC_MIDCARPAL: uitTenzij("CD_WRIST_ARTRO_MIDCARPAL_LESION", "429052003"),
  CD_WRIST_ARTRO_EWAS_CLAS: uitTenzij("CD_WRIST_ARTRO_MIDCARPAL_LESION", "430892004"),

  CD_WRIST_ARTRO_TFCC_REINSERT: behandeling("450676000_TFCC"),
  CD_WRIST_ARTRO_DIC_REINSERT: behandeling("450676000_DIC"),
  CD_WRIST_ARTRO_SCAFOID_NONUNION_TREAT: behandeling("29923002_SCAF_PSEU"),
  // Scapholunair: bij die behandeling, of zodra een EWAS-classificatie gekozen is.
  CD_WRIST_ARTRO_SCAPHOLUNAR_TREAT: {
    uit: (w) => als("CD_WRIST_ARTRO_TREAT_OPTIONS", "450676000_SCAFLUN")(w) && tekst(w, "CD_WRIST_ARTRO_EWAS_CLAS") === "",
  },
};

export const POLS_ARTRO: FormulierConfig = {
  naam: "_3PolsArtro",
  titel: "Registratie pols artroscopie",
  voorvoegsel: "_3PolsArtro_",
  zonderVoorvoegsel: isPostop,
  secties: SECTIES,
  labels: LABELS,
  soorten: SOORTEN,
  regels: { ...POSTOP_REGELS, ...REGELS },
  verplichteSecties: 0,
};
