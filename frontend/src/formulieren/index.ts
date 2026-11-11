// Alle formulieren waarvoor v3 een detailformulier heeft, op naam (= `ingrepen.detailformulier`).
import { DUIM_CMC } from "./duimCMC";
import { HEUP_ARTRO } from "./heupArtro";
import { HEUP_THP } from "./heupTHP";
import { HEUP_THPR } from "./heupTHPR";
import { HEUP_THPR_SPACER } from "./heupTHPRSpacer";
import { INGREEP_DETAILS } from "./ingreepDetails";
import { RUG } from "./rug";
import { POLS_ARTRO } from "./polsArtro";
import { SCHOUDER_ARTRO } from "./schouderArtro";
import { SCHOUDER_INSTABILITEIT } from "./schouderInstabiliteit";
import { SCHOUDER_TSP } from "./schouderTSP";
import { SCHOUDER_TSPR } from "./schouderTSPR";
import { KNIE_ARTRO } from "./knieArtro";
import { KNIE_TKP } from "./knieTkp";
import { KNIE_TKP_R_SPACER } from "./knieTkpRSpacer";
import { KNIE_TKP_REVISIE } from "./knieTkpRevisie";
import { GENERIEK } from "./generiek";
import type { FormulierConfig } from "./types";

export const FORMULIEREN: Record<string, FormulierConfig> = Object.fromEntries([KNIE_TKP, KNIE_TKP_REVISIE, KNIE_TKP_R_SPACER, HEUP_THP, HEUP_THPR, HEUP_THPR_SPACER, HEUP_ARTRO, KNIE_ARTRO, POLS_ARTRO, SCHOUDER_ARTRO, SCHOUDER_INSTABILITEIT, SCHOUDER_TSP, SCHOUDER_TSPR, RUG, DUIM_CMC, INGREEP_DETAILS].map((f) => [f.naam, f]));

export const heeftFormulier = (naam: string | null | undefined): naam is string => !!naam && (naam in FORMULIEREN || naam === GENERIEK);
export const formulierPad = (naam: string, ingreepId: number) => `/detailformulier/${naam}/${ingreepId}`;
