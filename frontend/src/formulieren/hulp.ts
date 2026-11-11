// Bouwstenen voor de regels van de detailformulieren.
import type { Regel, Waarde, Waarden } from "./types";

export const ANDERS = "74964007";
export const GEEN = "260413007";

export const tekst = (w: Waarden, c: string) => (typeof w[c] === "string" ? (w[c] as string) : "");
export const lijst = (w: Waarden, c: string) => (Array.isArray(w[c]) ? (w[c] as string[]) : []);
export const isLeeg = (v: Waarde | undefined) => v === undefined || v === "" || (Array.isArray(v) && v.length === 0);
// Vandaag als `YYYY-MM-DD`, in de tijdzone van de ziekenhuizen (niet die van de browser).
export const vandaag = () => new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Brussels" });
export const wis = (w: Waarden, ...codes: string[]) => codes.forEach((c) => delete w[c]);

export const altijd = () => true;
// Veld dat enkel meedoet (en dan verplicht is) als `actief`.
export const alsActief = (actief: (w: Waarden) => boolean): Regel => ({ uit: (w) => !actief(w), verplicht: altijd });
// Een "Andere …"-tekstveld hoort bij een keuzeveld en wordt gewist zodra 'anders' niet meer gekozen is.
export const wisAlsNietAnders = (tekstveld: string, anders = ANDERS): Regel["bij"] => (w, nieuw) => {
  const gekozen = Array.isArray(nieuw) ? nieuw.includes(anders) : nieuw === anders;
  if (!gekozen) wis(w, tekstveld);
};
// 'Geen' sluit andere keuzes uit: de laatst gekozen optie wint.
export const geenIsExclusief = (code: string, geen = GEEN): Regel["bij"] => (w, nieuw, oud) => {
  const n = nieuw as string[];
  if (n.includes(geen) && n.length > 1) w[code] = lijst(oud, code).includes(geen) ? n.filter((v) => v !== geen) : [geen];
};

export const CEMENT_MET_AB = "CE0001";
export const CEMENT_ZONDER_AB = "356498006";
export const CEMENT_AUTO_AB = "CN0020";

type Onderdeel = string; // "FEMO", "TIB", "PTR", "ACETAB", …

// Maat met een "Andere maat"-veld (`TX_<onderdeel>_SIZE_OTH`, of `tekstveld`); `uit` geldt voor beide.
export function maatRegels(voor: Onderdeel, uit: (w: Waarden) => boolean, tekstveld = `TX_${voor}_SIZE_OTH`): Record<string, Regel> {
  return {
    [`CD_${voor}_SIZE`]: { uit, bij: wisAlsNietAnders(tekstveld) },
    [tekstveld]: { uit: (w) => uit(w) || tekst(w, `CD_${voor}_SIZE`) !== ANDERS },
  };
}

// Cement per onderdeel: met antibiotica (CE0001) of zonder (356498006) bepaalt welke cementnaam gekozen moet worden.
export function cementRegels(voor: Onderdeel, actief: (w: Waarden) => boolean): Record<string, Regel> {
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

// Keuzeveld (radio, checkbox of lijst) met een bijbehorend "Ander …"-tekstveld: het tekstveld is enkel actief als 'Andere' gekozen is.
// Niet verplicht; wordt gewist zodra 'Andere' niet meer gekozen is.
export function andersRegels(keuze: string, tekstveld: string, anders = ANDERS): Record<string, Regel> {
  const gekozen = (w: Waarden) => (Array.isArray(w[keuze]) ? lijst(w, keuze) : [tekst(w, keuze)]).includes(anders);
  return { [keuze]: { bij: wisAlsNietAnders(tekstveld, anders) }, [tekstveld]: { uit: (w) => !gekozen(w) } };
}
