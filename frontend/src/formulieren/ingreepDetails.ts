// Algemeen detailformulier (`_3IngreepDetails`) voor ingrepen zonder eigen formulier. In Retool bestond het uit domeinmodules (fractuur, rug,
// duim CMC, voorvoet, enkelartroscopie, peroperatief, postoperatief) waarvan de bron niet in de export staat. Hier enkel het gemeenschappelijke
// deel: peroperatief (`_3Algemeen_…`), een vrije beschrijving en het gedeelde postoperatieve blok. De domeinmodules zijn niet nagebouwd.
import { andersRegels } from "./hulp";
import { PEROP_LABELS, PEROP_SOORTEN } from "./perop";
import { POSTOP_LABELS, POSTOP_REGELS, POSTOP_SECTIE, POSTOP_SOORTEN, isPostop } from "./postop";
import type { FormulierConfig, Sectie, Soort } from "./types";

const SOORTEN: Record<string, Soort> = { ...PEROP_SOORTEN, CA_PROCEDURE_DETAILS: "vrij", ...POSTOP_SOORTEN };
const LABELS: Record<string, string> = { ...PEROP_LABELS, CA_PROCEDURE_DETAILS: "Beschrijving van de ingreep", ...POSTOP_LABELS };

const SECTIES: Sectie[] = [
  { titel: "3.1 Peroperatief", rijen: [
    { kolommen: [
      ["CA_ANESTESIE", "CA_ANESTESIE_OTH", "CA_DECUBITUS", "CA_DECUBITUS_OTH"],
      ["CA_GARROT", "CA_GARROT_OTH", "CA_INCISIE", "CA_INCISIE_OTH"]] },
    { kolommen: [["CA_PROCEDURE_DETAILS"]] }] },
  POSTOP_SECTIE,
];

export const INGREEP_DETAILS: FormulierConfig = {
  naam: "_3IngreepDetails",
  titel: "Detail ingreep",
  voorvoegsel: "_3Algemeen_",
  zonderVoorvoegsel: isPostop,
  secties: SECTIES,
  labels: LABELS,
  soorten: SOORTEN,
  regels: {
    ...POSTOP_REGELS,
    ...andersRegels("CA_ANESTESIE", "CA_ANESTESIE_OTH"), ...andersRegels("CA_DECUBITUS", "CA_DECUBITUS_OTH"),
    ...andersRegels("CA_GARROT", "CA_GARROT_OTH"), ...andersRegels("CA_INCISIE", "CA_INCISIE_OTH"),
  },
  verplichteSecties: 0,
};
