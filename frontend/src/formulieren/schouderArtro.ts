// Schouderartroscopie (`_3SchouderArtro`): velden uit curated_form_fields.schouder. Het peroperatieve en postoperatieve blok zijn gedeeld.
import { altijd, alsActief, tekst } from "./hulp";
import { PEROP_LABELS, PEROP_REGELS, PEROP_SOORTEN, isPerop, peroperatieveSectie } from "./perop";
import { POSTOP_LABELS, POSTOP_REGELS, POSTOP_SOORTEN, postopSectie, isPostop } from "./postop";
import type { FormulierConfig, Regel, Sectie, Soort, Waarden } from "./types";

const NORMAAL = "11163003"; // intact / normaal
const ANDERE_PROCEDURE = "other_procedure";
const GEEN_HERSTEL = ["260413007", "no_repair_debridement_only", "debridement", "calcificaties"]; // rotator cuff zonder herstel
const GEEN_HERSTEL_STRIKT = ["260413007", "no_repair_debridement_only"];

const SOORTEN: Record<string, Soort> = {
  CD_CART_HUM_TREAT: "select", CD_CART_GLEN_TREAT: "select", CD_CUFF_FIX_SUT: "check", CD_CUFF_FIX_LAT_ANKERAT: "tekst", CD_CUFF_FIX_MED_ANKERAT: "tekst",
  CD_EXTRA_INFO_GLENOHUMERAAL: "tekst", CD_EXTRA_INFO_ROTATOR_CUFF: "tekst", CD_EXTRA_INFO_ROTATOR_CUFF_TREATMENT: "tekst", CD_EXTRA_INFO_SUBACROMIAAL: "tekst",
  ...PEROP_SOORTEN, ...POSTOP_SOORTEN,
};

const LABELS: Record<string, string> = {
  TX_CART_HUM_TREAT_OTH: "Andere behandeling humeraal kraakbeenletsel", TX_SHOU_CART_GLEN_TREAT_OTH: "Andere behandeling glenoied",
  CD_EXTRA_INFO_GLENOHUMERAAL: "Extra info glenohumerale inspectie", CD_EXTRA_INFO_ROTATOR_CUFF: "Extra info rotator cuff",
  TX_CUFF_FIX_LAT_ANKER_OTHER: "Ander fixatie materiaal voor laterale cuff", TX_CUFF_FOX_MED_ANKER_OTHER: "Ander fixatie materiaal voor mediale cuff",
  CD_CUFF_FIX_LAT_ANKERAT: "Aantal ankers lateraal", CD_CUFF_FIX_MED_ANKERAT: "Aantal ankers mediaal",
  CD_EXTRA_INFO_ROTATOR_CUFF_TREATMENT: "Extra info rotator cuff behandeling", CD_EXTRA_INFO_SUBACROMIAAL: "Extra info subacromiaal",
  ...PEROP_LABELS, ...POSTOP_LABELS,
};

const SECTIES: Sectie[] = [
  peroperatieveSectie({ garrot: false }),
  // Eén blok per onderdeel onder elkaar (zoals in Retool); enkel kraakbeen en bicepsregio hebben kolommen voor de naast elkaar horende velden.
  { titel: "3.2 Glenohumerale inspectie/behandeling", rijen: [
    { kop: "Kraakbeen", kolommen: [["CD_CART_HUM", "CD_CART_HUM_TREAT", "TX_CART_HUM_TREAT_OTH"], ["CD_CART_GLEN", "CD_CART_GLEN_TREAT", "TX_SHOU_CART_GLEN_TREAT_OTH"]] },
    { kop: "Labrum", kolommen: [["CD_LABRUM", "CD_LABRUM_FIXATION"]] },
    { kop: "Subscapularis", kolommen: [["CD_SUBSCAP", "CD_SUBSCAP_LAFOSSE", "CD_SUBSCAP_TREAT"]] },
    { kop: "Capsulitis", kolommen: [["CD_CAPS", "CD_CAPS_RELEA"]] },
    { kop: "Bicepsregio", kolommen: [["CD_BIC_QUAL"], ["CD_BIC_PULLEY", "CD_BIC_PULLEY_CLASS"], ["CD_BIC_ANKER"]] },
    { kolommen: [["CD_BIC_TREAT"]] },
    { kolommen: [["CD_EXTRA_INFO_GLENOHUMERAAL"]] }] },
  { titel: "3.3A Rotator cuff inspectie", rijen: [
    { kop: "Anatomische inspectie", kolommen: [["CD_SUPRA_LESION"], ["CD_INFRA_LESION"]] },
    { kop: "Evaluatie van scheur en peeskwaliteit", kolommen: [["CD_CUFF_MS", "CD_CUFF_GOUTALLIER"], ["CD_RC_TEAR_TYPE"], ["CD_CUFF_QUAL"], ["CD_CUFF_RETRAC"]] },
    { lijn: true, kolommen: [["CD_EXTRA_INFO_ROTATOR_CUFF"]] }] },
  { titel: "3.3B Rotator cuff behandeling", rijen: [
    { kolommen: [["CD_CUFF_TREAT"], ["CD_RC_AUGMENTATION"]] },
    { lijn: true, kolommen: [["CD_CUFF_FIX_MED_ANKER", "TX_CUFF_FOX_MED_ANKER_OTHER", "CD_CUFF_FIX_MED_ANKERAT"], ["CD_CUFF_FIX_LAT_ANKER", "TX_CUFF_FIX_LAT_ANKER_OTHER", "CD_CUFF_FIX_LAT_ANKERAT"]] },
    { kolommen: [["CD_CUFF_FIX_SUT", "CD_CUFF_TREAT_RESULT"]] },
    { lijn: true, kolommen: [["CD_EXTRA_INFO_ROTATOR_CUFF_TREATMENT"]] }] },
  { titel: "3.4 Subacromiale evaluatie/behandeling", rijen: [
    { kolommen: [["CD_BURSA", "CD_RC_SUPERFIC"], ["CD_ACG"]] },
    { lijn: true, kolommen: [["CD_ACROMIO"], ["CD_RC_TREAT"]] },
    { lijn: true, kolommen: [["CD_EXTRA_INFO_SUBACROMIAAL"]] }] },
  postopSectie("Schouder", "3.5 Postoperatief beleid"),
];

const behandeld = (w: Waarden) => !GEEN_HERSTEL.includes(tekst(w, "CD_CUFF_TREAT")) && tekst(w, "CD_CUFF_TREAT") !== "";
const geenLesie = (w: Waarden) => tekst(w, "CD_SUPRA_LESION") === NORMAAL && tekst(w, "CD_INFRA_LESION") === NORMAAL;
const herstel = (w: Waarden) => !geenLesie(w) && behandeld(w);
// Een behandeling hoort enkel bij een afwijking.
const metBehandeling = (letsel: string, behandelingsveld: string, anderVeld: string): Record<string, Regel> => ({
  [behandelingsveld]: { ...alsActief((w) => tekst(w, letsel) !== NORMAAL), bij: (w, nieuw) => { if (nieuw !== ANDERE_PROCEDURE) delete w[anderVeld]; } },
  [anderVeld]: { uit: (w) => tekst(w, letsel) === NORMAAL || tekst(w, behandelingsveld) !== ANDERE_PROCEDURE },
});

const REGELS: Record<string, Regel> = {
  // 3.2 Glenohumeraal
  CD_CART_HUM: { verplicht: altijd },
  CD_CART_GLEN: { verplicht: altijd },
  ...metBehandeling("CD_CART_HUM", "CD_CART_HUM_TREAT", "TX_CART_HUM_TREAT_OTH"),
  ...metBehandeling("CD_CART_GLEN", "CD_CART_GLEN_TREAT", "TX_SHOU_CART_GLEN_TREAT_OTH"),
  CD_LABRUM: { verplicht: altijd },
  CD_LABRUM_FIXATION: alsActief((w) => tekst(w, "CD_LABRUM") !== NORMAAL),
  CD_SUBSCAP: { verplicht: altijd },
  CD_SUBSCAP_LAFOSSE: alsActief((w) => tekst(w, "CD_SUBSCAP") !== NORMAAL),
  CD_SUBSCAP_TREAT: { verplicht: altijd },
  CD_CAPS: { verplicht: altijd },
  CD_CAPS_RELEA: alsActief((w) => tekst(w, "CD_CAPS") !== "260413007"),
  CD_BIC_PULLEY: { verplicht: altijd },
  CD_BIC_PULLEY_CLASS: alsActief((w) => tekst(w, "CD_BIC_PULLEY") === "125671007"),
  CD_BIC_ANKER: { verplicht: altijd },
  CD_BIC_QUAL: { verplicht: altijd },
  CD_BIC_TREAT: { verplicht: altijd },

  // 3.3A Rotator cuff inspectie
  CD_SUPRA_LESION: { verplicht: altijd },
  CD_INFRA_LESION: { verplicht: altijd },
  CD_CUFF_QUAL: { uit: geenLesie },
  CD_CUFF_RETRAC: { uit: geenLesie },
  CD_CUFF_MS: { uit: geenLesie },
  CD_RC_TEAR_TYPE: { uit: geenLesie },
  CD_CUFF_GOUTALLIER: { uit: geenLesie }, // niet verplicht: niet elke arts neemt vooraf een MRI

  // 3.3B Rotator cuff behandeling: zonder afwijking vervalt alles, zonder herstel vervallen de details van het herstel
  CD_CUFF_TREAT: { ...alsActief((w) => !geenLesie(w)), bij: (w, nieuw) => { if (nieuw === "single_row_repair") delete w.CD_CUFF_FIX_LAT_ANKER; } },
  CD_RC_AUGMENTATION: alsActief(herstel),
  CD_CUFF_FIX_LAT_ANKER: { ...alsActief((w) => herstel(w) && tekst(w, "CD_CUFF_TREAT") !== "single_row_repair"), bij: (w, nieuw) => { if (nieuw !== "74964007") delete w.TX_CUFF_FIX_LAT_ANKER_OTHER; } },
  TX_CUFF_FIX_LAT_ANKER_OTHER: { uit: (w) => !herstel(w) || tekst(w, "CD_CUFF_FIX_LAT_ANKER") !== "74964007" },
  CD_CUFF_FIX_MED_ANKER: { ...alsActief(herstel), bij: (w, nieuw) => { if (nieuw !== "74964007") delete w.TX_CUFF_FOX_MED_ANKER_OTHER; } },
  TX_CUFF_FOX_MED_ANKER_OTHER: { uit: (w) => !herstel(w) || tekst(w, "CD_CUFF_FIX_MED_ANKER") !== "74964007" },
  CD_CUFF_FIX_LAT_ANKERAT: alsActief((w) => herstel(w) && tekst(w, "CD_CUFF_TREAT") !== "single_row_repair"),
  CD_CUFF_FIX_MED_ANKERAT: alsActief(herstel),
  CD_CUFF_FIX_SUT: alsActief(herstel),
  CD_CUFF_TREAT_RESULT: alsActief(herstel),

  // 3.4 Subacromiaal
  CD_BURSA: { verplicht: altijd },
  CD_ACG: { verplicht: altijd },
  CD_RC_SUPERFIC: { uit: (w) => !GEEN_HERSTEL_STRIKT.includes(tekst(w, "CD_CUFF_TREAT")) },
  CD_RC_TREAT: { uit: (w) => !GEEN_HERSTEL_STRIKT.includes(tekst(w, "CD_CUFF_TREAT")) },
};

export const SCHOUDER_ARTRO: FormulierConfig = {
  naam: "_3SchouderArtro",
  titel: "Registratie schouder artroscopie",
  voorvoegsel: "_3SchouderArtro_",
  zonderVoorvoegsel: (c) => isPostop(c) || isPerop(c),
  secties: SECTIES,
  labels: LABELS,
  soorten: SOORTEN,
  regels: { ...PEROP_REGELS, ...POSTOP_REGELS, ...REGELS },
  // Scheurgrootte van klein naar massief (anders alfabetisch: Groot, Klein, Massief, Medium).
  volgorde: { CD_CUFF_MS: ["small_lt1cm", "medium_1to3cm", "large_3to5cm", "massive_gt5cm"] },
  verplichteSecties: 5,
  afbeeldingen: [
    { voor: "CD_SUBSCAP_LAFOSSE", src: "/classificaties/lafosse.png", alt: "Lafosse-classificatie van de subscapularis" },
    { voor: "CD_BIC_PULLEY_CLASS", src: "/classificaties/habermeyer.png", alt: "Habermeyer-classificatie van de biceps pulley" },
    { voor: "CD_CUFF_RETRAC", src: "/classificaties/patte.png", alt: "Patte-classificatie van de retractie van de peesrand" },
    { voor: "CD_CUFF_GOUTALLIER", src: "/classificaties/goutallier.png", alt: "Goutallier-classificatie van de vetinfiltratie" },
  ],
};
