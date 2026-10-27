// Regels van het knie-TKP-detailformulier (codes zoals in curated_form_fields.thptkp).
// Alles draait in de browser, zodat de arts tijdens het invullen meteen ziet wat nog ontbreekt.
// Sleutels zijn de technische namen zonder `_3KnieTKP_`; dat voorvoegsel blijft enkel in de opslag.
// Per veld staat op één plaats: wanneer het uitgeschakeld of verplicht is en wat een wijziging automatisch aanpast.

import { KOP, SECTIE_CODES } from "./knieTkpIndeling";

export type Waarde = string | string[];
export type Waarden = Record<string, Waarde>;
export type VeldStatus = { disabled: boolean; verplicht: boolean; fout?: string };

export const VOORVOEGSEL = "_3KnieTKP_";

const ANDERS = "74964007";
const GEEN = "260413007";
const ROBOT_JA = "711364006";
const IMPLANT_TOTAAL = "313062001";
const IMPLANT_UNI = "466873001";
const GEEN_TIBIA = ["303722003", "701730002"]; // implantaten zonder tibiaal onderdeel
const INSERT_VERPLICHT = [IMPLANT_UNI, IMPLANT_TOTAAL, "466936000", "303722003"];
const CEMENT_MET_AB = "CE0001";
const CEMENT_ZONDER_AB = "356498006";
const CEMENT_AUTO_AB = "CN0020";

const tekst = (w: Waarden, c: string) => (typeof w[c] === "string" ? (w[c] as string) : "");
const lijst = (w: Waarden, c: string) => (Array.isArray(w[c]) ? (w[c] as string[]) : []);
export const isLeeg = (v: Waarde | undefined) => v === undefined || v === "" || (Array.isArray(v) && v.length === 0);
const wis = (w: Waarden, ...codes: string[]) => codes.forEach((c) => delete w[c]);

type Regel = {
  uit?: (w: Waarden) => boolean; // uitgeschakeld
  verplicht?: (w: Waarden) => boolean; // enkel van belang als het veld niet uitgeschakeld is
  fout?: (w: Waarden) => string | undefined;
  bij?: (w: Waarden, nieuw: Waarde, oud: Waarden) => void; // pas `w` (al bijgewerkt) aan na een wijziging
};

const altijd = () => true;
// Veld dat enkel meedoet (en dan verplicht is) als `actief`.
const alsActief = (actief: (w: Waarden) => boolean): Regel => ({ uit: (w) => !actief(w), verplicht: altijd });
// Een "Andere …"-tekstveld hoort bij een keuzeveld en wordt gewist zodra 'anders' niet meer gekozen is.
const wisAlsNietAnders = (tekstveld: string): Regel["bij"] => (w, nieuw) => {
  const gekozen = Array.isArray(nieuw) ? nieuw.includes(ANDERS) : nieuw === ANDERS;
  if (!gekozen) wis(w, tekstveld);
};
// 'Geen' sluit andere keuzes uit (navigatie, augmented reality): de laatst gekozen optie wint.
const geenIsExclusief = (code: string): Regel["bij"] => (w, nieuw, oud) => {
  const n = nieuw as string[];
  if (n.includes(GEEN) && n.length > 1) w[code] = lijst(oud, code).includes(GEEN) ? n.filter((v) => v !== GEEN) : [GEEN];
};

const robot = (w: Waarden) => tekst(w, "CD_USE_ROBOT") === ROBOT_JA;
const instrument = (w: Waarden) => tekst(w, "CD_INSTRU_USE") === "1";
const implant = (w: Waarden) => tekst(w, "CD_IMPLANT");
const uni = (w: Waarden) => implant(w) === IMPLANT_UNI;
const zonderTibia = (w: Waarden) => GEEN_TIBIA.includes(implant(w));
const patella = (w: Waarden) => tekst(w, "CD_PTR") === "1";

// Maat met een "Andere maat"-veld; `uit` geldt voor beide.
function maat(voor: "FEMO" | "TIB" | "PTR", uit: (w: Waarden) => boolean): Record<string, Regel> {
  return {
    [`CD_${voor}_SIZE`]: { uit, bij: wisAlsNietAnders(`TX_${voor}_SIZE_OTH`) },
    [`TX_${voor}_SIZE_OTH`]: { uit: (w) => uit(w) || tekst(w, `CD_${voor}_SIZE`) !== ANDERS },
  };
}

// Cement per onderdeel: met antibiotica (CE0001) of zonder (356498006) bepaalt welke cementnaam gekozen moet worden.
function cement(voor: "FEMO" | "TIB" | "PTR", actief: (w: Waarden) => boolean): Record<string, Regel> {
  const cem = (w: Waarden) => tekst(w, `CD_${voor}_CEM`);
  return {
    [`CD_${voor}_CEM`]: {
      ...alsActief(actief),
      bij: (w, nieuw) => {
        if (nieuw === CEMENT_MET_AB) {
          w[`CD_${voor}_CEM_AB`] = CEMENT_AUTO_AB;
          wis(w, `CD_${voor}_CEM_NO_AB`);
        } else if (nieuw === CEMENT_ZONDER_AB) {
          wis(w, `CD_${voor}_CEM_AB`);
        } else {
          wis(w, `CD_${voor}_CEM_AB`, `CD_${voor}_CEM_NO_AB`);
        }
      },
    },
    [`CD_${voor}_CEM_AB`]: alsActief((w) => actief(w) && cem(w) === CEMENT_MET_AB),
    [`CD_${voor}_CEM_NO_AB`]: alsActief((w) => actief(w) && cem(w) === CEMENT_ZONDER_AB),
  };
}

const REGELS: Record<string, Regel> = {
  // 3.1 Diagnose
  CD_DIAGS: { verplicht: altijd, bij: wisAlsNietAnders("TX_DIAGS_OTH") },
  TX_DIAGS_OTH: alsActief((w) => tekst(w, "CD_DIAGS") === ANDERS),
  CD_PREO_PROC_KNEE: {
    verplicht: altijd,
    bij: wisAlsNietAnders("TX_PREO_PROC_KNEE_OTH"),
    fout: (w) =>
      lijst(w, "CD_PREO_PROC_KNEE").includes(GEEN) && lijst(w, "CD_PREO_PROC_KNEE").length > 1
        ? "‘Geen’ kan niet gecombineerd worden met andere opties."
        : undefined,
  },
  TX_PREO_PROC_KNEE_OTH: alsActief((w) => lijst(w, "CD_PREO_PROC_KNEE").includes(ANDERS)),
  CD_DRCT_ALIGN: { verplicht: altijd },

  // 3.2 Ingreep details
  CA_ANESTESIE: { verplicht: altijd },
  CD_SURGL_APPR: { verplicht: altijd },
  CD_TBRST_OSTEO: { verplicht: altijd },
  CD_QUADR_SNIP: { verplicht: altijd },
  CD_USE_NAV: { verplicht: altijd, bij: geenIsExclusief("CD_USE_NAV") },
  CD_USE_AR: { verplicht: altijd, bij: geenIsExclusief("CD_USE_AR") },
  CD_USE_ROBOT: {
    verplicht: altijd,
    bij: (w, nieuw) => {
      if (nieuw === ROBOT_JA) {
        w.CD_TPE_ROBOT = "TR0002";
        w.TX_MODEL_ROBOT = "MAKO";
      } else {
        wis(w, "CD_TPE_ROBOT", "TX_TPE_ROBOT_OTH", "TX_MODEL_ROBOT");
      }
    },
  },
  CD_TPE_ROBOT: {
    ...alsActief(robot),
    bij: (w, nieuw) => {
      if (nieuw === "TR8002") {
        w.TX_MODEL_ROBOT = "MAKO";
        w.CD_KNEE_TKP_NAME = "triathlon_stryker";
      } else if (nieuw === ANDERS) {
        w.CD_KNEE_TKP_NAME = "unity_corin";
      }
      if (nieuw !== ANDERS) wis(w, "TX_TPE_ROBOT_OTH");
    },
  },
  TX_TPE_ROBOT_OTH: alsActief((w) => robot(w) && tekst(w, "CD_TPE_ROBOT") === ANDERS),
  TX_MODEL_ROBOT: alsActief(robot),
  CD_INSTRU_USE: {
    verplicht: altijd,
    bij: (w, nieuw) => {
      if (nieuw !== "1") wis(w, "TX_INSTRU_MANU", "TX_TPE_INSTRU");
    },
  },
  TX_INSTRU_MANU: alsActief(instrument),
  TX_TPE_INSTRU: alsActief(instrument),

  // 3.3 Implantaat
  CD_IMPLANT: {
    verplicht: altijd,
    bij: (w, nieuw, oud) => {
      if (nieuw !== IMPLANT_TOTAAL) wis(w, "CD_IMPLANT_KNEE_TOT_PROST");
      if (nieuw === IMPLANT_UNI) {
        w.CD_PTR = "nvt";
        wis(w, "CD_PTR_CEM", "CD_PTR_CEM_AB", "CD_PTR_CEM_NO_AB");
      } else {
        wis(w, "CD_IMPLANT_KNEE_UNICND");
        if (oud.CD_PTR === "nvt") wis(w, "CD_PTR");
      }
    },
  },
  CD_IMPLANT_KNEE_TOT_PROST: alsActief((w) => implant(w) === IMPLANT_TOTAAL),
  CD_IMPLANT_KNEE_UNICND: alsActief(uni),
  CD_IMPLANT_INS: { verplicht: (w) => INSERT_VERPLICHT.includes(implant(w)) },
  CD_TPE_CONSTRAINED: { uit: (w) => uni(w) || lijst(w, "CD_IMPLANT_INS").includes(GEEN) },
  CD_INS_THICKNESS: { uit: zonderTibia },
  CD_PTR: {
    uit: uni,
    verplicht: altijd,
    bij: (w, nieuw) => {
      if (nieuw === "1") {
        w.CD_PTR_CEM = CEMENT_MET_AB;
        w.CD_PTR_CEM_AB = CEMENT_AUTO_AB;
        wis(w, "CD_PTR_CEM_NO_AB");
      } else {
        wis(w, "CD_PTR_CEM", "CD_PTR_CEM_AB", "CD_PTR_CEM_NO_AB", "CD_PTR_SIZE", "TX_PTR_SIZE_OTH");
      }
    },
  },

  // 3.4 Maten
  CD_KNEE_TKP_NAME: { bij: wisAlsNietAnders("TX_KNEE_TKP_NAME_OTH") },
  TX_KNEE_TKP_NAME_OTH: { uit: (w) => tekst(w, "CD_KNEE_TKP_NAME") !== ANDERS },
  ...maat("FEMO", () => false),
  ...maat("TIB", zonderTibia),
  ...maat("PTR", (w) => !patella(w)),

  // 3.5 Fixatie
  ...cement("FEMO", () => true),
  ...cement("TIB", (w) => !zonderTibia(w)),
  ...cement("PTR", patella),
};

// Per veld uitgeschakeld/verplicht/fout. Velden zonder regel zijn vrij en ontbreken in het resultaat.
export function velden(w: Waarden): Record<string, VeldStatus> {
  return Object.fromEntries(
    Object.entries(REGELS).map(([code, r]) => {
      const uit = r.uit?.(w) ?? false;
      return [code, { disabled: uit, verplicht: !uit && (r.verplicht?.(w) ?? false), fout: r.fout?.(w) }];
    }),
  );
}

// Per sectie (volgorde van SECTIES): zijn alle actieve verplichte velden ingevuld en is er geen fout?
export function sectiesOk(w: Waarden, status = velden(w)): boolean[] {
  return SECTIE_CODES.map((codes) =>
    codes.every((c) => {
      const s = status[c];
      return !s || s.disabled || (!s.fout && !(s.verplicht && isLeeg(w[c])));
    }),
  );
}

// Een wijziging doorvoeren met de automatische gevolgen voor andere velden. Geeft een nieuw object terug.
export function wijzig(oud: Waarden, code: string, waarde: Waarde): Waarden {
  const w: Waarden = { ...oud, [code]: waarde };
  REGELS[code]?.bij?.(w, waarde, oud);
  return w;
}

// De opgeslagen details (plat object met `_3KnieTKP_*`-sleutels) naar formulierwaarden. Onbekende vormen worden genegeerd.
export function uitDetails(details: Record<string, unknown>): Waarden {
  const w: Waarden = {};
  for (const [sleutel, v] of Object.entries(details)) {
    if (!sleutel.startsWith(VOORVOEGSEL)) continue;
    if (typeof v === "string") w[sleutel.slice(VOORVOEGSEL.length)] = v;
    else if (Array.isArray(v)) w[sleutel.slice(VOORVOEGSEL.length)] = v.filter((x): x is string => typeof x === "string");
  }
  return w;
}

// Formulierwaarden naar de op te slaan details: enkel ingevulde, niet-uitgeschakelde velden, met het voorvoegsel `_3KnieTKP_`.
export function naarDetails(w: Waarden, status = velden(w)): Record<string, Waarde> {
  return Object.fromEntries(
    Object.entries(w)
      .filter(([c, v]) => !status[c]?.disabled && !isLeeg(v))
      .map(([c, v]) => [VOORVOEGSEL + c, v]),
  );
}

export type Voorstellen = Record<string, { waarde: Waarde; bron: "arts" | "groep" }>;

// Voorstellen uit eerdere ingrepen invullen in de volgorde van het formulier, via dezelfde regels als bij een handmatige keuze
// (zo ontstaan geen uitgeschakelde of tegenstrijdige velden). `voorgesteld`: de velden die zo ingevuld zijn en nog zo staan.
export function metVoorstellen(voorstellen: Voorstellen): { waarden: Waarden; voorgesteld: Record<string, "arts" | "groep"> } {
  let w: Waarden = {};
  const gekozen: Record<string, "arts" | "groep"> = {};
  for (const code of SECTIE_CODES.flat()) {
    const v = voorstellen[VOORVOEGSEL + code];
    if (!v || code.startsWith(KOP) || velden(w)[code]?.disabled) continue;
    w = wijzig(w, code, v.waarde);
    gekozen[code] = v.bron;
  }
  const voorgesteld = Object.fromEntries(
    Object.entries(gekozen).filter(([c]) => JSON.stringify(w[c]) === JSON.stringify(voorstellen[VOORVOEGSEL + c].waarde)),
  );
  return { waarden: w, voorgesteld };
}
