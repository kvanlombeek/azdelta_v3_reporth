// Sortering van keuzelijsten. Zuivere functies (geen React), zodat ze los te testen zijn.
//
// Standaard alfabetisch (cijfers numeriek), met "Niet van toepassing", "Geen" en "Intact" bovenaan en "Andere" onderaan.
// Herkent de lijst een schaal, dan volgt ze die in plaats van het alfabet. Dit gebeurt enkel als ALLE opties (de randen niet
// meegerekend) in de schaal passen; anders blijft het alfabetisch. Zo hoeft er niets per veld ingesteld te worden:
//   1. Maten: xsmall < small/short < standard/normal < medium < large/long < xlarge/xlong/extra long (ook S, M, L, XL; klein/groot).
//      Volgorde: tekst vóór het maatwoord, dan de maat, dan de rest ("Offset medium" blijft bij "Offset long", "+2" komt vóór "+4").
//   2. Getallen met eenheid: "graad 1", "9 constrained", "controle na 2 weken" vóór "na 3 maanden" (weken en maanden worden omgerekend).

const eerste = (l: string) => /^(niet van toepassing|geen|intact)\b/i.test(l.trim());
const laatste = (l: string) => /^(andere?|anders)\b/i.test(l.trim());
export const rand = (o: { label: string }) => (eerste(o.label) ? 0 : laatste(o.label) ? 2 : 1);

const NL = (a: string, b: string) => a.localeCompare(b, "nl", { numeric: true, sensitivity: "base" });

const MATEN: Record<string, number> = {
  xxsmall: 0, xsmall: 1, xs: 1,
  small: 2, s: 2, short: 2, klein: 2,
  standard: 3, standaard: 3, std: 3, normal: 3, normaal: 3,
  medium: 4, m: 4, middel: 4, matig: 4,
  large: 5, l: 5, long: 5, groot: 5,
  xlarge: 6, xl: 6, xlong: 6, massief: 6, massive: 6,
};

type Maat = { voor: string; rang: number; rest: string };

/** Zoekt het eerste maatwoord in het label. "extra long" en "smallR" worden eerst genormaliseerd. */
export function leesMaat(label: string): Maat | null {
  const tekst = label.toLowerCase().replace(/extra[\s-]*(long|large)/g, "x$1").replace(/x[\s-]+(small|large|long)/g, "x$1").replace(/small(r)\b/g, "small $1");
  const delen = [...tekst.matchAll(/[\p{L}]+/gu)];
  for (const d of delen) {
    const rang = MATEN[d[0]];
    if (rang === undefined) continue;
    const voor = tekst.slice(0, d.index).replace(/[^\p{L}]+/gu, " ").trim();
    const rest = tekst.slice((d.index ?? 0) + d[0].length).replace(/^[\s,:;()-]+/, "");
    return { voor, rang, rest };
  }
  return null;
}

type Getal = { voor: string; waarde: number };
const EENHEID: Record<string, number> = { dag: 1 / 7, dagen: 1 / 7, week: 1, weken: 1, maand: 4.345, maanden: 4.345, jaar: 52, jaren: 52 };

/** Eerste getal van het label (met eenheid omgerekend naar weken), plus de woorden ervoor. */
export function leesGetal(label: string): Getal | null {
  label = label.trim();
  const m = /(\d+(?:[.,]\d+)?)\s*([\p{L}]+)?/u.exec(label);
  if (!m) return null;
  const eenheid = EENHEID[(m[2] ?? "").toLowerCase()] ?? 1;
  const voor = label.slice(0, m.index).replace(/[^\p{L}]+/gu, " ").trim().toLowerCase();
  const teken = /([<>≥≤])\s*$/.exec(label.slice(0, m.index))?.[1]; // "> 15" komt na 15, "< 3" vóór 3
  const marge = teken === ">" ? 0.01 : teken === "<" ? -0.01 : 0;
  return { voor, waarde: parseFloat(m[1].replace(",", ".")) * eenheid + marge };
}

function opMaat<T extends { label: string }>(opties: T[]): T[] | null {
  const maten = opties.map((o) => leesMaat(o.label));
  if (maten.some((m) => !m)) return null;
  const sleutel = new Map(opties.map((o, i) => [o, maten[i] as Maat]));
  return [...opties].sort((a, b) => {
    const x = sleutel.get(a)!, y = sleutel.get(b)!;
    return NL(x.voor, y.voor) || x.rang - y.rang || NL(x.rest, y.rest) || NL(a.label, b.label);
  });
}

function opGetal<T extends { label: string }>(opties: T[]): T[] | null {
  const getallen = opties.map((o) => leesGetal(o.label));
  if (getallen.some((g) => !g)) return null;
  const sleutel = new Map(opties.map((o, i) => [o, getallen[i] as Getal]));
  return [...opties].sort((a, b) => {
    const x = sleutel.get(a)!, y = sleutel.get(b)!;
    return NL(x.voor, y.voor) || x.waarde - y.waarde || NL(a.label, b.label);
  });
}

export function sorteerOpties<T extends { label: string }>(opties: T[]): T[] {
  const boven = opties.filter((o) => rand(o) === 0), midden = opties.filter((o) => rand(o) === 1), onder = opties.filter((o) => rand(o) === 2);
  const alfabetisch = () => [...midden].sort((a, b) => NL(a.label, b.label));
  const gesorteerd = midden.length > 1 ? (opMaat(midden) ?? opGetal(midden) ?? alfabetisch()) : midden;
  return [...[...boven].sort((a, b) => NL(a.label, b.label)), ...gesorteerd, ...[...onder].sort((a, b) => NL(a.label, b.label))];
}
