// Vorm van het API-antwoord (zie app/api.py). Alle bronnen (planning, bestaande ingreep, blanco)
// geven dezelfde vorm terug; het formulier weet niet waar de beginwaarden vandaan komen.
export type Voorinvulling = {
  datum: string | null;
  campus_code: string | null;
  opname_id: string | null;
  ambulant_gehospitaliseerd: string | null;
  arts_email: string | null;
  regio: string | null;
  lateraliteit: string | null; // SNOMED-code
  beschrijving: string | null; // omschrijving uit de planning, startpunt voor het zoeken
  assistent?: string | null; // internnummer van de assistent (enkel bij een opgeslagen ingreep)
};

export type Opties = {
  campussen: { campus_code: string; campus_naam: string }[];
  artsen: { email: string; naam: string }[];
  assistenten: { internnummer: string; naam: string }[];
  regios: string[];
  ambulant_gehospitaliseerd: string[];
  lateraliteiten: { code: string; naam: string }[];
  comorbiditeiten: { code: string; label: string }[];
  assistent_verplicht_boven_n: number | null; // N-waarde waarboven een assistent of collega arts verplicht is (null = geen regel, bv. in de demo)
  infectie_types: { waarde: string; ouder: string | null }[]; // type infectie (de waarde is ook het label); `ouder` groepeert enkel in het scherm
};

// Kwalitatieve markers (zie app/markers.py). "Geen van bovenstaande" is enkel een controle in het scherm en wordt niet bewaard.
export type Markers = {
  revisie: boolean;
  infectie: boolean;
  infectie_types: string[];
  infectie_tekst: string;
  amyloidose: boolean;
  markering: boolean;
  markering_tekst: string;
};

export type PatientGegevens = {
  geslacht: string | null;
  geboortedatum: string | null; // ISO
  lengte: number | string | null;
  gewicht: number | string | null;
  bmi: number | string | null;
  asa_klasse: string | null;
  comorbiditeit: { codes: string[]; andere: string | null }; // voorstel: de waarde van de laatste ingreep van de patiënt
};

export type TarificatieAntwoord = {
  patient_id: string;
  patient: PatientGegevens;
  gematchte_procedures: Procedure[]; // in de planning vooraf gematcht; staan bovenaan de procedurelijst
  planning_hash?: string; // enkel bij een nieuwe ingreep vanuit de planning
  voorinvulling: Voorinvulling;
  opties: Opties;
  opgeslagen?: Opgeslagen; // enkel bij een bestaande ingreep
};

// Wat voor een bestaande ingreep in de database staat (zie GET /api/tarificatie/ingreep/{id}); niet opnieuw berekend.
export type Opgeslagen = {
  ingreep_id: number;
  procedure_key: string | null;
  procedures: { procedure: Procedure; selecties: Selectie[] }[];
  procedure_details: ProcedureDetails[]; // detailformulier en snelle notitie per (procedure, zijde)
  rijen: Rij[];
  markers: Markers;
};

export type PlanningIngreep = {
  tijd: string;
  beschrijving: string | null;
  geslacht: string | null;
  geboortedatum: string | null;
  patient_id: string;
  planning_hash: string;
};
export type PlanningDag = {
  datum: string;
  aantal_open: number;
  zalen: { zaal: string | null; ingrepen: PlanningIngreep[] }[];
};
export type OntbrekendeIngreep = Omit<PlanningIngreep, "tijd"> & { tijd: string; datum: string };
export type PlanningAntwoord = {
  vandaag: string;
  maandag: string;
  weeknummer: number;
  artsen: { email: string; naam: string }[];
  arts_email: string | null;
  jaaroverzicht_toegestaan: boolean; // de jaargrafiek is persoonlijk: eigen grafiek voor een arts, alle artsen voor een admin, nooit voor een assistent
  dag_index: number;
  overzicht: { totaal: number; gerapporteerd: number; dagen: PlanningDag[] } | null;
  ontbrekend: OntbrekendeIngreep[];
};

export type Jaaroverzicht = {
  van: string;
  tot: string;
  totaal: number;
  dagen: { datum: string; aantal: number }[]; // enkel dagen met ingrepen
  regios: { regio: string; aantal: number }[]; // grootste eerst, "Overig" laatst
};

export type JaarDagIngreep = { ingreep_id: number; naam: string; geslacht: string; leeftijd: number | null };

export type Procedure = {
  procedure_key: string;
  procedure_name: string | null;
  domein: string | null;
  nc_main_a: string | null;
  nc_main_h: string | null;
  label_A: string | null; // korte RIZIV-omschrijving (label_short_nl) bij de ambulante code
  label_H: string | null;
  n_waarde_A: string | null; // N-waarde van de ambulante code
  n_waarde_H: string | null;
  verschillende_stralen: boolean; // de arts geeft aan op welke stralen (1-5) de procedure gebeurde
  straalkeuze: boolean; // de tarificatie toont de straalkeuze (enkel knipmesvinger en hamerteen/klauwteen)
  code_match: string[];
  frequentie: number | null; // hoe vaak al uitgevoerd
};
export type ProcedureAntwoord = { totaal: number; resultaten: Procedure[]; waarschuwingen: string[] };

// Alle procedures met hun RIZIV-codes (zie app/procedures.py, catalogus()).
export type CatalogusProcedure = {
  procedure_key: string;
  procedure_name: string | null;
  domein: string | null;
  nc_main_a: string | null;
  nc_main_h: string | null;
  nc_extra: string[];
  nc_gips: string[];
  nc_beeldvorming: string[];
  infiltratie: boolean;
  courant: boolean;
  revisie: boolean;
  detail_formulier: string | null;
  comorbiditeit_verplicht: boolean; // Sciensano-formulier: de comorbiditeit is altijd verplicht
  verschillende_stralen: boolean;
  straalkeuze: boolean;
  detail_verplicht: boolean; // het detailformulier moet bij een nieuwe ingreep ingevuld zijn (Sciensano en enkele andere)
};
export type RizivResultaat = {
  code: string; // de code van het verblijf van de ingreep
  andere_code: string; // de partnercode (andere variant)
  label: string;
  n_waarde: string | null;
  groep: string | null;
};

export type Codeinfo = {
  label: string | null;
  n_waarde: string | null;
  verblijf: string | null; // "ambulant" | "gehospitaliseerd"
  partner: string | null; // dezelfde dienst in de andere variant (A <-> H)
};
export type Catalogus = {
  procedures: CatalogusProcedure[];
  nomenclatuur: Record<string, Codeinfo>; // per RIZIV-code
  radioscopie: { nc_main: string; label: string | null; n_waarde: string | null; verblijf: string }[];
  infiltratie: { nc_main: string; label: string };
  gips: { nc_main: string; n_waarde: string | null; verblijf: string; beschrijving: string | null; zeldzaam: boolean; domeinen: string[] }[];
};

// Antwoord van POST /api/tarificatie/berekenen (zie app/tarificatie_codes.py): een voorstel, nog niets bewaard.
export type Rij = {
  id: string; // stabiel: blijft gelijk als het voorstel opnieuw berekend wordt (nodig voor de afwijkingen van de arts)
  code: string;
  soort: string; // Procedure | Extra | Beeldvorming | Gips | Radioscopie | Infiltratie
  label: string | null;
  n_waarde: string | null;
  procedure: string | null;
  zijde: "Links" | "Rechts" | null;
  straal: number | null;
};
export type Voorstel = { rijen: Rij[]; aangepast: string[]; weggelaten: string[]; ingreep_procedure_key: string | null };
export type Selectie = { zijde: "Links" | "Rechts" | "Geen"; straal: number | null };
export type BerekenVerzoek = {
  ambulant_gehospitaliseerd: string;
  procedures: { procedure_key: string; selecties: Selectie[] }[];
};

// Verzoek voor het opslaan van de tarificatie (zie app/api.py, TarificatieOpslaan).
// Het detailformulier (plat object, sleutels van het formulier) en de snelle notitie van één gekozen rij (procedure + zijde).
export type ProcedureDetails = {
  procedure_key: string;
  zijde: "Links" | "Rechts" | "Geen";
  formulier: string | null;
  details: Record<string, string | string[] | boolean | number> | null;
  notitie: string | null;
};
export type OpslagVerzoek = {
  datum: string;
  campus_code: string;
  opname_id: string;
  ambulant_gehospitaliseerd: string;
  arts_email: string;
  hulp: "geen" | "assistent" | "collega";
  hulp_id: string | null;
  regio: string;
  lateraliteit: string; // SNOMED-code
  procedures: BerekenVerzoek["procedures"];
  rijen: { code: string; zijde: "Links" | "Rechts" | null; straal: number | null }[];
  comorbiditeit?: { codes: string[]; andere: string | null }; // de keuze in de kaart Patiëntgegevens
  markers?: Markers; // de kaart Kwalitatieve markers
  procedure_details: ProcedureDetails[]; // details en notitie per rij; altijd meesturen: wat ontbreekt wordt bij een bestaande ingreep gewist
};

// Antwoord van GET /api/ingrepen (zie app/ingrepen.py): de reeds geregistreerde ingrepen.
export type IngreepProcedure = { procedure_key: string; naam: string | null; zijden: string[]; stralen: number[] };
export type HistorischeIngreep = {
  ingreep_id: number;
  datum: string | null;
  patient_id: string;
  geslacht: string | null;
  geboortedatum: string | null;
  arts: string | null;
  regio: string | null;
  lateraliteit: string | null;
  campus: string | null;
  verblijf: string | null;
  detailformulier: string | null;
  heeft_brief: boolean; // er is een brief bewaard
  hoofd_key: string | null; // de hoofdprocedure van de ingreep
  hoofd_naam: string | null;
  procedures: IngreepProcedure[];
};
export type IngrepenAntwoord = {
  totaal: number;
  pagina: number;
  per_pagina: number;
  artsen: { email: string; naam: string }[];
  eigen_arts: string | null; // de ingelogde arts: de standaardfilter
  regios: string[];
  ingrepen: HistorischeIngreep[];
};

export type { Antwoord as DetailformulierAntwoord, Keuze } from "./formulieren/types";

// AI-brief: wat het model krijgt (blokken van de prompt) en de bestaande brief.
export type BriefRij = { veld: string; label: string; ruw: string; ai: string; status: "ok" | "onvertaald" | "onbekend" };
export type BriefItem = { ingreep_id?: number; datum?: string | null; titel?: string | null; reden?: string; tekst?: string; vervangen?: string; door?: string };
export type BriefBlok = { sleutel: string; titel: string; tag: string; tekst: string; rijen?: BriefRij[]; items?: BriefItem[]; info?: string };
export type BriefAntwoord = {
  ingreep: { ingreep_id: number; patient_id: string; datum: string; arts: string | null; domein: string | null; detailformulier: string | null };
  blokken: BriefBlok[];
  prompt: string;
  tekens: number;
  waarschuwingen: string[];
  kan_genereren: boolean;
  bestaande_brief: { tekst: string; origineel: string | null; datum: string } | null;
};

export type DiffSegment = { soort: "gelijk" | "toegevoegd" | "verwijderd"; tekst: string };
export type OverzichtBrief = {
  ingreep_id: number;
  patient_id: string | null;
  procedure_key: string | null;
  procedure_naam: string | null;
  domein: string | null;
  arts_email: string | null;
  arts: string | null;
  datum: string | null;
  user: string | null;
  type_ai_brief: string | null;
  detailformulier: string | null;
  bewaarde_brief: string;
  diff: DiffSegment[];
  aantal_correcties: number;
};
export type BrievenOverzichtAntwoord = { artsen: { email: string; naam: string }[]; domeinen: string[]; brieven: OverzichtBrief[] };

export interface DemoPatient {
  nr: number;
  geslacht: string;
  leeftijd: number;
  comorbiditeiten: string[];
  planning: string;
}

// Zoek patiënt (GET /api/patienten/{id}, zie app/patient_zoek.py). `patient` is null als de patiënt niet bestaat (spoedopname).
export type PatientZoekAntwoord = {
  patient_id: string;
  patient: PatientGegevens | null;
  ingrepen: HistorischeIngreep[];
  patient_id_regel: { patroon: string; uitleg: string } | null; // wat een nieuw patiëntnummer van de groep moet zijn
  planning: { datum: string; planning_hash: string; beschrijving: string | null; regio: string | null; arts_email: string; arts: string | null } | null;
};
export type NieuwePatientVerzoek = { patient_id: string; geslacht: "man" | "vrouw"; geboortedatum: string; asa_klasse?: string; lengte?: number; gewicht?: number };

// Chat met je data (zie app/chat*.py). `ChatFilters` is de vorm van `app/chat_data.ChatFilters`; een bewaard cohort is een filterdefinitie.
export type ChatFilters = {
  van?: string | null; tot?: string | null; domeinen?: string[]; procedure_keys?: string[]; arts_emails?: string[];
  lateraliteit?: string | null; verblijf?: string | null; geslacht?: string | null; leeftijd_min?: number | null; leeftijd_max?: number | null;
  revisie?: boolean | null; infectie?: boolean | null; comorbiditeit?: string | null; met_brief?: boolean | null;
};
export type ChatRij = { groep: string | number | null; aantal_ingrepen: number; waarde?: number | null; aantal_met_waarde?: number };
export type ChatIngreep = {
  ingreep_id: number; datum: string | null; arts: string | null; domein: string | null; procedures: string | null; zijde: string | null;
  verblijf: string | null; geslacht: string | null; leeftijd: number | null; heeft_brief: boolean;
};
export type ChatBron = {
  naam: string; titel: string; regels: string[]; filters?: ChatFilters; aantal?: number; rijen?: ChatRij[]; metriek?: string; variabele?: string | null;
  groepeer_per?: string | null; ingrepen?: ChatIngreep[]; ingreep_ids?: number[];
  brieven?: { ingreep_id: number; datum: string | null; procedures: string | null; score: number }[];
  procedures?: { procedure_key: string; naam: string; domein: string }[];
};
export type ChatEvent =
  | { type: "status"; tekst: string } | { type: "tekst"; delta: string } | { type: "wis" } | { type: "bron"; bron: ChatBron }
  | { type: "fout"; tekst: string } | { type: "klaar"; id: number | null };
export type ChatBericht = {
  rol: "gebruiker" | "assistent"; tekst: string; bronnen?: ChatBron[]; logId?: number | null; beoordeling?: -1 | 0 | 1; fout?: boolean;
};
export type Cohort = { id: string; naam: string; filters: ChatFilters; aantal: number; regels: string[]; datum: string };

export type ChatLogRij = {
  id: number; tijdstip: string; gebruiker_email: string; vraag: string; antwoord: string | null;
  gereedschappen: { naam: string; regels: string[]; aantal: number | null }[] | null;
  model: string | null; duur_ms: number | null; tokens_in: number | null; tokens_uit: number | null; fout: string | null; beoordeling: number | null;
};
export type ChatLogboekAntwoord = {
  samenvatting: { vragen: number; fouten: number; tokens_in: number; tokens_uit: number; positief: number; negatief: number; gebruikers: number; gemiddelde_duur_ms: number };
  rijen: ChatLogRij[]; per_pagina: number; gebruikers: { email: string; naam: string | null }[]; namen: Record<string, string>;
};
export type ChatIndex = { brieven: number; geindexeerd: number; te_doen: number; model: string };

// GET /api/dagoverzicht: vier secties (zie app/dagoverzicht.py).
export type DagPlanning = { tijd: string; domein: string | null; lateraliteit: string | null; beschrijving: string | null };
export type DagGeregistreerd = {
  ingreep_id: number;
  domein: string | null;
  lateraliteit: string | null;
  procedures: string[];
  getarificeerd_door: string | null; // user_retool van de ingreep
  heeft_details: boolean; // detailformulier ingevuld
  heeft_notitie: boolean; // snelle notitie bij minstens één procedure
  heeft_brief: boolean; // brief bewaard
  in_v3: boolean; // geregistreerd met de nieuwe versie (ingrepen.imported)
};
export type DagGeannuleerd = { reden: string | null; door: string | null; tijdstip: string | null };
export type DagGeregistreerdSectie = { aantal: number; campussen: { campus: string; aantal: number; artsen: { arts: string; ingrepen: DagGeregistreerd[] }[] }[] };
export type DagOverzicht = {
  datum: string;
  vandaag: string;
  open: {
    aantal: number;
    campussen: { campus: string; aantal: number; zalen: { zaal: string; aantal: number; artsen: { arts: string; ingrepen: DagPlanning[] }[] }[] }[];
  };
  geannuleerd: { aantal: number; rijen: DagGeannuleerd[] };
  gepland: DagGeregistreerdSectie;
  ongepland: DagGeregistreerdSectie;
};

// GET /api/gemarkeerde-ingrepen: persoonlijk (een arts enkel de eigen ingrepen); `artsen` enkel voor een admin.
export type GemarkeerdeIngreep = {
  ingreep_id: number;
  datum: string | null;
  patient_id: string;
  geboortedatum: string | null;
  geslacht: string | null;
  procedures: string[];
  markering_tekst: string;
  heeft_brief: boolean;
};
export type GemarkeerdeIngrepenAntwoord = {
  arts_email: string;
  artsen: { email: string; naam: string }[];
  ingrepen: GemarkeerdeIngreep[];
};

// Ontslagformulier per opname (rug), zie app/ontslag.py.
export type OntslagOpname = {
  opname_id: string;
  patient_id: string;
  geslacht: string | null;
  geboortedatum: string | null;
  eerste_ingreep: string | null;
  arts: string;
  assistent: string | null;
  ontslag_datum: string | null;
  ingrepen: { ingreep_id: number; datum: string | null; procedures: string[] }[];
};

export type OntslagenAntwoord = {
  artsen: { email: string; naam: string }[];
  eigen_arts: string | null;
  arts: string;
  opnames: OntslagOpname[];
};

export type OntslagWaarden = Record<string, string | string[]>;

export type OntslagAntwoord = {
  opname_id: string;
  patient_id: string;
  bewaard: boolean;
  ontslag_datum: string | null;
  details: OntslagWaarden;
  velden: Record<string, { label: string; opties: { label: string; waarde: string }[] }>;
  vandaag: string;
  ingrepen: { ingreep_id: number; datum: string | null; arts: string; assistent: string | null; procedures: string[]; brief: string | null }[];
};
