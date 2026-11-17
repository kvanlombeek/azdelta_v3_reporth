// Snelknoppen bij het postoperatieve blok (in Retool: de knoppen van de module `modulePostoperatief`). Eén klik vult de velden hieronder in
// en overschrijft enkel die velden; ontslagdatum, pijnstilling en de rest blijven staan. De arts kan daarna alles aanpassen.
//
// Aanpassen: een waarde wijzigen of een knop toevoegen kan hier, het is gewone data. Elke waarde moet een bestaande optiecode zijn
// (`curated_form_fields.algemene_velden`, kolom `optionvalue`, voor het domein van het formulier). Een code die geen keuze is van haar veld
// wordt bij een klik stil overgeslagen (`snelInvullen`): controleer na een wijziging dus of het veld echt invult.
// Later komt hier een beheerpagina voor de hoofdarts; dan komen de waarden uit de database in plaats van uit dit bestand.
import type { Snelknop, Waarden } from "./types";

export type PostopKnop = { domein: "Schouder" | "Heup"; tekst: string; waarden: Waarden };

export const POSTOP_KNOPPEN: PostopKnop[] = [
  {
    domein: "Schouder", tekst: "Acromioplastie",
    waarden: {
      CA_POSTOP_BANDAGE: ["shou_immo"],
      CA_POSTOP_HUISARTS: "huisarts_na_2_dagen", // Retool had hier `huisarts_na_2_dag`: die optie bestaat niet, dus het veld bleef leeg
      CA_POSTOP_WOUND_CARE: ["wound_care_gp_1d", "wound_care_wound_plasters", "wound_care_analgesie", "wound_sut_out_2w"],
      CA_POSTOP_CHECK_PO: ["183623000"],
      CA_POSTOP_KINESIST: "kine_na_2_dagen",
      CA_POSTOP_KINESIST_INSTRUCTIES: ["kine_pendelen", "72628009"],
      CA_POSTOP_KINESIST_URL: "kine_url_acromioplastie",
    },
  },
  {
    domein: "Schouder", tekst: "RC mobilisatie",
    waarden: {
      CA_POSTOP_BANDAGE: ["shou_abductie_kussen"],
      CA_POSTOP_HUISARTS: "huisarts_na_1_dag",
      CA_POSTOP_WOUND_CARE: ["wound_care_gp_1d", "wound_care_wound_plasters", "wound_care_analgesie", "wound_sut_out_2w"],
      CA_POSTOP_CHECK_PO: ["183623000"],
      CA_POSTOP_KINESIST: "kine_na_1_week",
      CA_POSTOP_KINESIST_INSTRUCTIES: ["schou_no_exo", "kine_pendelen"],
      CA_POSTOP_KINESIST_URL: "kine_url_mobilisatie",
    },
  },
  {
    domein: "Schouder", tekst: "RC immobilisatie",
    waarden: {
      CA_POSTOP_BANDAGE: ["shou_abductie_kussen"],
      CA_POSTOP_HUISARTS: "huisarts_na_1_dag",
      CA_POSTOP_WOUND_CARE: ["wound_care_gp_1d", "wound_care_wound_plasters", "wound_care_analgesie", "wound_sut_out_2w"],
      CA_POSTOP_CHECK_PO: ["183623000"],
      CA_POSTOP_KINESIST: "kine_na_6_weken",
      CA_POSTOP_KINESIST_INSTRUCTIES: ["schou_no_exo"],
      CA_POSTOP_KINESIST_URL: "kine_url_rotator_cuff_herstel_-_immo",
    },
  },
  {
    domein: "Schouder", tekst: "TSP Anatomisch",
    waarden: {
      CA_POSTOP_BANDAGE: ["shou_immo"],
      CA_POSTOP_HUISARTS: "huisarts_na_2_dagen",
      CA_POSTOP_WOUND_CARE: ["wound_care_wound_plasters", "wound_care_analgesie", "wound_sut_out_2w"],
      CA_POSTOP_CHECK_PO: ["183623000"],
      CA_POSTOP_KINESIST: "kine_na_4_weken",
      CA_POSTOP_KINESIST_INSTRUCTIES: ["kine_intermittent_pendelen"],
      CA_POSTOP_KINESIST_URL: "kine_url_anatomische_schouderprothese",
    },
  },
  {
    domein: "Schouder", tekst: "TSP Reversed",
    waarden: {
      CA_POSTOP_BANDAGE: ["shou_immo"],
      CA_POSTOP_HUISARTS: "huisarts_na_2_dagen",
      CA_POSTOP_WOUND_CARE: ["wound_care_wound_plasters", "wound_care_analgesie", "wound_sut_out_2w"],
      CA_POSTOP_CHECK_PO: ["183623000"],
      CA_POSTOP_KINESIST: "kine_na_2_dagen",
      CA_POSTOP_KINESIST_INSTRUCTIES: ["72628009", "kine_pendelen"],
      CA_POSTOP_KINESIST_URL: "kine_url_reversed_schouderprothese",
    },
  },
  {
    domein: "Schouder", tekst: "Instabiliteit",
    waarden: {
      CA_POSTOP_BANDAGE: ["shou_immo"],
      CA_POSTOP_HUISARTS: "huisarts_na_2_dagen",
      CA_POSTOP_WOUND_CARE: ["wound_care_wound_plasters", "wound_sut_out_2w"],
      CA_POSTOP_CHECK_PO: ["183623000"],
      CA_POSTOP_KINESIST: "kine_na_4_weken",
      CA_POSTOP_KINESIST_INSTRUCTIES: [],
      CA_POSTOP_KINESIST_URL: "kine_url_bankart_-_latarjet",
    },
  },
  {
    domein: "Heup", tekst: "Vlot verloop THP",
    waarden: {
      CA_POSTOP_BANDAGE: ["dry_asceptic"],
      CA_POSTOP_WB: ["I_WB"],
      CA_POSTOP_DVT_PREVENTION: ["custom_double_asaflow"],
      CA_POSTOP_HUISARTS: "huisarts_na_1_dag",
      CA_POSTOP_CHECK_PO: ["183628009"],
      CA_POSTOP_KINESIST: "kine_na_1_dag",
      CA_POSTOP_KINESIST_URL: "kine_url_thp",
    },
  },
];

export const knoppenVoor = (domein: PostopKnop["domein"]): Snelknop[] =>
  POSTOP_KNOPPEN.filter((k) => k.domein === domein).map((k) => ({ tekst: k.tekst, waarden: () => k.waarden }));
