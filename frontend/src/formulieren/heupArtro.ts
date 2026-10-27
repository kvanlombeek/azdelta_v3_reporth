// Heupartroscopie (`_3HeupArtro`): velden uit curated_form_fields.heup. Niets is verplicht, zoals in Retool.
import { POSTOP_LABELS, POSTOP_REGELS, POSTOP_SECTIE, POSTOP_SOORTEN, isPostop } from "./postop";
import type { FormulierConfig, Sectie, Soort } from "./types";

const SOORTEN: Record<string, Soort> = {
  CD_DIAGNOSE: "check", CD_HIP_WIT_ZONE: "check", CD_HIP_LABRUM_LESIONS: "check", CD_HIP_LABRUM_LESION_LOCA: "check", CD_HIP_HAS_TREAT: "check",
  CD_HIP_ARTRO_TIME: "tekst", ...POSTOP_SOORTEN,
};

const SECTIES: Sectie[] = [
  { titel: "3.1 Heup inspectie", rijen: [{ kolommen: [
    ["CD_DIAGNOSE", "# Centraal compartiment", "CD_HIP_FEMO_CART", "CD_HIP_ACETAB_CART", "CD_HIP_CART_GRADE", "CD_HIP_WIT_ZONE"],
    ["CD_HIP_LABRUM_LESIONS", "CD_HIP_LABRUM_LESION_LOCA", "CD_HIP_LIG_TERES", "CD_HIP_HAS_TREAT", "CD_HIP_CAPSULE_SUT", "CD_HIP_ARTRO_TIME"]] }] },
  POSTOP_SECTIE,
];

export const HEUP_ARTRO: FormulierConfig = {
  naam: "_3HeupArtro",
  titel: "Registratie heup artroscopie",
  voorvoegsel: "_3HeupArtro_",
  zonderVoorvoegsel: isPostop,
  secties: SECTIES,
  labels: POSTOP_LABELS,
  soorten: SOORTEN,
  regels: POSTOP_REGELS,
  verplichteSecties: 0,
};
