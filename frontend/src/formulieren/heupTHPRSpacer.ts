// Spacer bij revisie heupprothese (`_3HeupTHPRSpacer`): velden uit curated_form_fields.thptkp, domein 'heupprothese'.
import { ANDERS, altijd, alsActief, lijst, tekst, wis, wisAlsNietAnders } from "./hulp";
import type { FormulierConfig, Regel, Sectie, Soort } from "./types";

const SOORTEN: Record<string, Soort> = {
  CD_DIAGS_REV: "check", EXTRA_INFO_DIAGNOSE: "vrij", EXTRA_INFO_PROCEDURE: "vrij",
  CD_CEM_AB: "tekst", TX_CEM_AB_ADDED: "tekst", CD_CEM_NO_AB: "tekst",
};

const LABELS: Record<string, string> = {
  CD_DIAGS_REV: "Diagnose revisie", CD_DIAGS_OTH: "Andere diagnose", EXTRA_INFO_DIAGNOSE: "Extra informatie diagnose",
  CD_SURGL_APPR: "Approach", EXTRA_INFO_PROCEDURE: "Extra informatie over de ingreep",
};

const SECTIES: Sectie[] = [
  { titel: "3.1 Diagnose", rijen: [{ kolommen: [["CD_DIAGS_REV", "CD_DIAGS_OTH"], ["CD_NR_REV"]] }, { kolommen: [["EXTRA_INFO_DIAGNOSE"]] }] },
  { titel: "3.2 Ingreep details", rijen: [
    { kolommen: [["CD_TPE_RSCT", "CD_SURGL_APPR"], ["CD_SURGL_APPR_FEMO", "CD_SURGL_APPR_TROCHA"]] }, { kolommen: [["EXTRA_INFO_PROCEDURE"]] }] },
  { titel: "3.3 Details spacer / fixatie", rijen: [{ kolommen: [
    ["CD_TPE_SPACER", "CD_QERMID_TPE_IMPLANT"], ["CD_CEM_PRMX", "CD_CEM_AB", "TX_CEM_AB_ADDED", "CD_CEM_NO_AB"]] }] },
];

const resectie = (w: Parameters<typeof tekst>[0]) => tekst(w, "CD_TPE_RSCT");
const prmx = (w: Parameters<typeof tekst>[0]) => tekst(w, "CD_CEM_PRMX");

const REGELS: Record<string, Regel> = {
  CD_DIAGS_REV: { verplicht: altijd, bij: wisAlsNietAnders("CD_DIAGS_OTH") },
  CD_DIAGS_OTH: alsActief((w) => lijst(w, "CD_DIAGS_REV").includes(ANDERS)),
  CD_NR_REV: { verplicht: altijd },
  CD_TPE_RSCT: {
    verplicht: altijd,
    bij: (w, nieuw) => {
      if (nieuw !== "705864000") wis(w, "CD_TPE_SPACER", "CD_CEM_PRMX", "CD_CEM_AB", "TX_CEM_AB_ADDED", "CD_CEM_NO_AB");
      if (nieuw !== "705864000" && nieuw !== "TR0001") wis(w, "CD_QERMID_TPE_IMPLANT");
    },
  },
  CD_SURGL_APPR: { verplicht: altijd },
  CD_SURGL_APPR_FEMO: { verplicht: altijd },
  CD_SURGL_APPR_TROCHA: { verplicht: altijd },
  // Het type spacer hoort enkel bij een resectie met spacer (705864000); het implantaattype bij een spacer of antibioticaparels (TR0001).
  CD_TPE_SPACER: { ...alsActief((w) => resectie(w) === "705864000"), bij: (w, nieuw) => { if (!["TS0001", "TS0002"].includes(nieuw as string)) wis(w, "CD_CEM_PRMX", "CD_CEM_AB", "TX_CEM_AB_ADDED", "CD_CEM_NO_AB"); } },
  CD_QERMID_TPE_IMPLANT: alsActief((w) => ["705864000", "TR0001"].includes(resectie(w))),
  CD_CEM_PRMX: {
    ...alsActief((w) => resectie(w) === "705864000" && ["TS0001", "TS0002"].includes(tekst(w, "CD_TPE_SPACER"))),
    bij: (w, nieuw) => { if (nieuw !== "1") wis(w, "CD_CEM_AB", "TX_CEM_AB_ADDED"); if (nieuw !== "0") wis(w, "CD_CEM_NO_AB"); },
  },
  CD_CEM_AB: alsActief((w) => prmx(w) === "1"),
  TX_CEM_AB_ADDED: alsActief((w) => prmx(w) === "1"),
  CD_CEM_NO_AB: alsActief((w) => prmx(w) === "0"),
};

export const HEUP_THPR_SPACER: FormulierConfig = {
  naam: "_3HeupTHPRSpacer",
  titel: "Registratie spacer heup prothese",
  voorvoegsel: "_3HeupTHPRSpacer_",
  secties: SECTIES,
  labels: LABELS,
  soorten: SOORTEN,
  regels: REGELS,
  verplichteSecties: 3,
};
