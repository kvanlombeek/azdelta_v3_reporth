// Gedeelde types van de detailformulieren. Per formulier staat een `FormulierConfig` in deze map; de engine en de pagina zijn generiek.

export type Waarde = string | string[];
export type Waarden = Record<string, Waarde>;
export type VeldStatus = { disabled: boolean; verplicht: boolean; fout?: string };
export type Soort = "radio" | "check" | "select" | "tekst" | "vrij" | "datum" | "getal";

export type Regel = {
  uit?: (w: Waarden) => boolean; // uitgeschakeld
  verplicht?: (w: Waarden) => boolean; // enkel van belang als het veld niet uitgeschakeld is
  fout?: (w: Waarden) => string | undefined;
  bij?: (w: Waarden, nieuw: Waarde, oud: Waarden) => void; // pas `w` (al bijgewerkt) aan na een wijziging
};

// Een code die met "# " begint is een groepskop binnen een kolom.
export const KOP = "# ";
// `kop`: titel over de volle breedte boven de rij; `koppen`: een titel per kolom.
// `lijn`: scheidingslijn boven de rij (ook als er een `kop` is).
export type Rij = { kop?: string; lijn?: boolean; koppen?: string[]; kolommen: string[][] };
// `toon`: de sectie (en al haar velden) bestaat enkel in bepaalde gevallen, bv. per type ingreep; verborgen velden worden niet bewaard.
// `knoppen`: snelknoppen bovenaan de sectie die de opgegeven waarden in één keer invullen (bv. "Vlot verloop" bij het postoperatieve blok).
export type Snelknop = { tekst: string; waarden: () => Waarden };
export type Sectie = { titel: string; rijen: Rij[]; toon?: (w: Waarden) => boolean; knoppen?: Snelknop[] };

export type Keuze = { label: string | null; waarde: string | null };
export type Antwoord = {
  ingreep: { ingreep_id: number; patient_id: string; datum: string; arts: string | null; revisie: boolean };
  procedures: { procedure_key: string; naam: string | null }[];
  details: Record<string, unknown>;
  prefills: Record<string, { waarde: string | string[]; bron: "arts" | "groep" }>; // sleutels zoals in `details`; enkel bij een nog leeg formulier
  operatienummer?: string | null; // enkel rug: "ambulante code - gehospitaliseerde code" van de hoogste N-waarde (voorstel voor CD_BILL)
  prefills_vraag?: boolean; // demo: vraag de bezoeker of hij de voorstellen wil gebruiken of blanco wil starten
  velden: Record<string, { label: string | null; verplicht: string | null; opties: Keuze[] }>;
  algemeen: Record<string, Keuze[]>;
  algemene_labels: Record<string, string>; // labels van de algemene velden (postoperatief, anesthesie, …)
  cementen: Record<string, Keuze[]>;
  maten?: Record<string, Record<string, Keuze[]>>; // knie-TKP: {veld: {prothese: maten}}
};

export type FormulierConfig = {
  naam: string; // waarde van `ingrepen.detailformulier`, ook in de API-url
  titel: string;
  voorvoegsel: string; // opslagsleutels: `<voorvoegsel><code>`
  secties: Sectie[];
  labels: Record<string, string>; // anders het label uit de database, anders de code
  soorten?: Record<string, Soort>; // standaard: `TX_…` is tekst, de rest een keuzerondje
  regels: Record<string, Regel>;
  rijen?: Record<string, number>; // hoogte (aantal regels) van tekstvakken, standaard 2
  // De eerste N secties moeten in orde zijn om op te slaan; een volgende sectie verschijnt pas als de vorige in orde is.
  verplichteSecties: number;
  // Velden die nooit een voorstel uit eerdere ingrepen krijgen (bv. maten per merk): ze blijven blanco tot de arts ze invult.
  geenVoorstel?: (code: string) => boolean;
  // Niet-actieve velden verdwijnen uit het scherm in plaats van uitgegrijsd te blijven (compacter bij veel afhankelijke velden).
  verbergUit?: boolean;
  // Codes die zonder voorvoegsel bewaard worden (het postoperatieve blok van Retool).
  zonderVoorvoegsel?: (code: string) => boolean;
  // Uitzonderingen op `<voorvoegsel><code>`: code -> volledige opslagsleutel (zoals Retool ze historisch bewaarde).
  sleutels?: Record<string, string>;
  // Code waarvan de opties en het label in de database onder een andere technische naam staan.
  optiesVan?: Record<string, string>;
  // Vaste volgorde van de keuzes van een veld (optiecodes, in deze volgorde, bv. klein, medium, groot, massief); codes die er niet in staan volgen daarna.
  // Zonder volgorde geldt de standaardsortering (zie `sorteerOpties` in velden.tsx). Later komt dit uit een beheerpagina.
  volgorde?: Record<string, string[]>;
  // Beginwaarden voor een nieuw formulier (bv. afgeleid van de getarificeerde procedure); voorstellen uit eerdere ingrepen gaan voor.
  beginwaarden?: (data: Antwoord) => Waarden;
  // Verklarende afbeelding (bv. een classificatieschema) boven een veld; enkel zichtbaar als het veld actief is en `toon` (indien opgegeven) waar is.
  // De bestanden staan in `frontend/public` (geen externe links); ontbreekt het bestand dan blijft de plaats leeg.
  afbeeldingen?: { voor: string; src: string; alt: string; toon?: (w: Waarden) => boolean }[];
  // Opties die niet uit `velden` komen (bv. cementen); `undefined` = standaard (algemeen, dan velden).
  opties?: (code: string, data: Antwoord, w: Waarden) => Keuze[] | undefined;
};
