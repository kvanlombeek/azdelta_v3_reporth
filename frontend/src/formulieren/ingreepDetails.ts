// Algemeen detailformulier (`_3IngreepDetails`) voor ingrepen zonder eigen formulier. In Retool bestond het uit domeinmodules (fractuur, rug,
// duim CMC, voorvoet, enkelartroscopie, peroperatief, postoperatief) waarvan de bron niet in de export staat. Hier enkel het gemeenschappelijke
// deel: peroperatief (kale `CA_*`-sleutels zoals in Retool, zie perop.ts), een vrije beschrijving (`_3Algemeen_CA_PROCEDURE_DETAILS`) en het gedeelde postoperatieve blok. De domeinmodules zijn niet nagebouwd.
import { PEROP_LABELS, PEROP_REGELS, PEROP_SECTIE, PEROP_SOORTEN, isPerop } from "./perop";
import { POSTOP_LABELS, POSTOP_REGELS, POSTOP_SECTIE, POSTOP_SOORTEN, isPostop } from "./postop";
import type { FormulierConfig, Sectie, Soort } from "./types";

const SOORTEN: Record<string, Soort> = { ...PEROP_SOORTEN, CA_PROCEDURE_DETAILS: "vrij", ...POSTOP_SOORTEN };
const LABELS: Record<string, string> = { ...PEROP_LABELS, CA_PROCEDURE_DETAILS: "Beschrijving van de ingreep", ...POSTOP_LABELS };

const SECTIES: Sectie[] = [
  PEROP_SECTIE,
  { titel: "3.2 Beschrijving", rijen: [{ kolommen: [["CA_PROCEDURE_DETAILS"]] }] },
  POSTOP_SECTIE,
];

export const INGREEP_DETAILS: FormulierConfig = {
  naam: "_3IngreepDetails",
  titel: "Detail ingreep",
  voorvoegsel: "_3Algemeen_",
  zonderVoorvoegsel: (c) => isPostop(c) || isPerop(c),
  secties: SECTIES,
  labels: LABELS,
  soorten: SOORTEN,
  regels: { ...PEROP_REGELS, ...POSTOP_REGELS },
  verplichteSecties: 0,
};
