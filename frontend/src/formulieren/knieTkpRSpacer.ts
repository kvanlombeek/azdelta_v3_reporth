// Spacer bij revisie knie-TKP (`_3KnieTKPRSpacer`): velden uit curated_form_fields.thptkp, domein 'knieprothese'.
import { ANDERS, altijd, alsActief, lijst, tekst, wisAlsNietAnders } from "./hulp";
import type { FormulierConfig, Regel, Sectie, Soort } from "./types";

const SOORTEN: Record<string, Soort> = { CD_DIAGS_REV: "check", EXTRA_INFO_DIAGNOSE: "vrij", EXTRA_INFO_PROCEDURE: "vrij" };

const LABELS: Record<string, string> = {
  CD_DIAGS_REV: "Diagnose revisie", TX_DIAGS_OTH: "Andere diagnose", EXTRA_INFO_DIAGNOSE: "Extra informatie diagnose",
  CD_SURGL_APPR: "Approach", CD_QERMID_TPE_IMPLANT: "Implanttype", EXTRA_INFO_PROCEDURE: "Extra informatie over de ingreep",
};

const SECTIES: Sectie[] = [
  { titel: "3.1 Diagnose", rijen: [{ kolommen: [["CD_DIAGS_REV", "TX_DIAGS_OTH"], ["CD_NR_REV"]] }, { kolommen: [["EXTRA_INFO_DIAGNOSE"]] }] },
  { titel: "3.2 Ingreep details", rijen: [
    { kolommen: [["CD_TPE_RSCT", "CD_QERMID_TPE_IMPLANT"], ["CD_SURGL_APPR"]] }, { kolommen: [["EXTRA_INFO_PROCEDURE"]] }] },
];

const REGELS: Record<string, Regel> = {
  CD_DIAGS_REV: { verplicht: altijd, bij: wisAlsNietAnders("TX_DIAGS_OTH") },
  TX_DIAGS_OTH: alsActief((w) => lijst(w, "CD_DIAGS_REV").includes(ANDERS)),
  CD_NR_REV: { verplicht: altijd },
  CD_TPE_RSCT: { verplicht: altijd },
  CD_SURGL_APPR: { verplicht: altijd },
  // Bij een resectie zonder spacer (TR0002) is er geen implantaat en verdwijnt het veld.
  CD_QERMID_TPE_IMPLANT: alsActief((w) => tekst(w, "CD_TPE_RSCT") !== "TR0002"),
};

export const KNIE_TKP_R_SPACER: FormulierConfig = {
  naam: "_3KnieTKPRSpacer",
  titel: "Registratie spacer knie TKP",
  voorvoegsel: "_3KnieTKPRSpacer_",
  secties: SECTIES,
  labels: LABELS,
  soorten: SOORTEN,
  regels: REGELS,
  verplichteSecties: 2,
};
