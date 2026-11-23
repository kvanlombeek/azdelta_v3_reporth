# Reporth v3

Reporth is een Belgisch platform voor orthopedisch chirurgen: chirurgisch logboek, AI-ondersteunde operatieverslagen en brieven, opvolging van uitkomsten (PROM's) en RIZIV-facturatie. Productie draait vandaag op **Retool + PostgreSQL (Cloud SQL, België)** bij AZ Delta Roeselare. AZ Maria Middelares is in onboarding.

**v3** is de herschrijving in eigen code, los van Retool, met SSO via Microsoft Entra ID. Doel: binnen ±6 maanden (vanaf okt 2026) Retool vervangen, met Maria Middelares als eerste nieuw ziekenhuis.

## Registratieflow

De arts start op een landingspagina met de geplande ingrepen van de week per operatiezaal en klikt een ingreep aan. Registratie in drie stappen:
1. **Tarificatie**: tijd, ziekenhuis, arts, assistent (meestal uit de planning) en 1 of meer onderhouden procedures, elk gekoppeld aan RIZIV-nomenclatuurcodes.
2. **Detailformulier** per procedure (bv. TKP: toegangsweg, implantaat, anesthesie, voor Sciensano).
3. **Brief**: alle info gaat naar een LLM (Gemini); de arts leest de brief na en bewaart ze.

**Huidige stand:** Entra-login (multi-tenant, OIDC code flow), weekoverzicht, tarificatie (nieuw en bestaand), historiek (`/ingrepen`) en opslaan van de tarificatie en van de detailformulieren (alle `_3…`-formulieren behalve Heringreep, Generic*, HeupArtroIngreep2, Ontslag, Infectie, Luxatie) met automatische navigatie ertussen, prefills, en de AI-brief (genereren, nalezen, bewaren, met inspectie van de prompt; enkel selfLearning). De groep komt uit de gebruiker (`app/groep.py`, zie Structuur); `ORTHO_GROUP = "AZDelta"` (`app/config.py`) is enkel nog de terugval.

Taal: code, commentaar, UI, logs en docs in het **Nederlands**, ook domein-identifiers (`geplande_ingrepen`, `gerapporteerd`). Gebruik Belgisch-Nederlandse vaktermen (ingreep, tarificatie, lateraliteit, nomenclatuur, arts).

## Architectuurprincipes (niet wijzigen zonder overleg)

1. **Cloud multi-tenant, geen on-premises.** Eén deployment voor alle ziekenhuizen.
2. **Isolatie per ziekenhuis/groep.** Vóór een tweede ziekenhuis live gaat: groep afleiden uit de aangemelde gebruiker (`tid`) in plaats van de constante, en elke query erop filteren. Geen endpoint geeft data van een ander ziekenhuis terug; test dit expliciet. Alle gasten hebben nu hetzelfde `tid` (de Reporth-tenant), dus `tid` scheidt ziekenhuizen niet; een door ons beheerd Entra-attribuut als `ortho_group` (claim in het token) kan dat wel, als controle bovenop `artsen`/`assistenten` en niet in de plaats ervan.
3. **Frontendkeuze en deploymentmodel zijn twee aparte assen.** Hou ze gescheiden.
4. **Data blijft in België/EU**: Cloud SQL en Cloud Run in `europe-west1`.
5. **Incrementeel.** v3 draait naast Retool op dezelfde database. Breek het schema niet zonder migratieplan; **Metabase** leest dezelfde tabellen, dus kolommen hernoemen of verwijderen breekt dashboards.

## Stack

- Python 3.12, FastAPI + Starlette, uvicorn. Auth: Authlib + joserfc, sessie via `SessionMiddleware` (gesigneerde cookie).
- DB: PostgreSQL (Cloud SQL, pgvector) via `psycopg` 3 async + `psycopg_pool`. Geen ORM, ruwe SQL. Schema `procedures_production` (en `curated_form_fields`).
- Front-end: React 18 + TypeScript + Vite in `frontend/`, Tailwind 3.4.17; huisstijl als CSS-variabelen in `frontend/src/index.css`. Gewone `fetch`, geen router- of data-bibliotheek. Python is **enkel API** (`/api`, `/auth`, `/health`) en kent de frontend niet.
- Hosting: Cloud Run (`europe-west1`), Cloud Build, secrets in Secret Manager.
- Gemini in v3: procedures zoeken (embeddings) en de AI-brief. Nog niet: PROM-formulieren, heringreep- en ontslagbrieven, Postmark Inbound, Metabase-integratie.
- Contentful (Content Delivery API, enkel lezen): medische voorbeeldbrieven (`voorbeeldBrief`), beheerd door de hoofdarts. Space/environment in `app/config.py`, token in `CONTENTFUL_ACCESS_TOKEN`. DNS van reporth.be bij Vercel (reporth.com staat niet bij Vercel).

## Structuur

| Pad | Inhoud |
|---|---|
| `app/main.py` | App, `/health`, security headers, middleware, serveert `app/web` |
| `app/auth.py` | Login, callback, logout, dev-login, issuer-validatie, `LoginRequiredMiddleware` |
| `app/api.py` | JSON-API: `/api/planning`, `/api/tarificatie/{nieuw/{patient_id}/{hash} \| berekenen \| ingreep/{id}}`, `/api/ingrepen`, `/api/procedures`, `/api/detailformulier/{formulier}/{id}` (GET en POST; één generiek endpoint, 404 voor een onbekend formulier), `POST /api/tarificatie/opslaan`, `PUT /api/tarificatie/ingreep/{id}`, `DELETE /api/ingrepen/{id}` (harde delete; kindrijen en brieven verdwijnen via ON DELETE CASCADE), `GET /api/patienten/{patient_id}` (Zoek patiënt: kaart, alle ingrepen van de groep, planning die nog getarificeerd moet worden; `patient` is null als hij niet bestaat) en `POST /api/patienten` (spoedpatiënt aanmaken, zie `patient_zoek.py`) en `POST /api/patienten/{id}/nieuwe-ingreep` (bestaande patiënt zonder openstaande planning: planning op vandaag zetten; 409 als er al een te tarificeren planning is); alle drie 404 in de demo, `GET /api/brieven-overzicht` (50 recentste AI-brieven van de groep met de correcties van de artsen, diff als segmenten), `GET /api/brief/{id}` (bestaande brief + volledige prompt, roept Gemini niet aan), `GET /api/brief/{id}/tekst` (enkel de bewaarde tekst, licht; voor de brief inline in Zoek patiënt), `POST /api/brief/{id}/genereren`, `PUT /api/brief/{id}` |
| `app/groep.py` | De ortho_group per aanvraag, in een `ContextVar` (`groep.huidig.get()`; router-afhankelijkheid `groep.kies`). Gewone gebruiker: de groep waar zijn e-mail staat (`artsen`, of actieve `assistenten`; 5 min gecachet; geen resultaat of DB-fout = `ORTHO_GROUP`, waarna `api._groep` 403 geeft). Admin (`ADMIN_EMAILS`): de keuze in de sessie (`admin_groep`) of `ORTHO_GROUP`; keuze via `GET /api/groepen` en `PUT /api/groep` (403 voor niet-admins; dropdown `Groepskeuze` in `Kader.tsx`, `/auth/me` geeft `admin`). Een admin kan in de gekozen groep ook schrijven. Geen `tid`-controle op de groep (bewust, nov 2026). Demo: altijd `ORTHO_GROUP` |
| `app/planning.py` | Weekplanning: queries, groepering per dag en zaal; `ontbrekende()` = geplande ingrepen van 1 jan 2026 tot gisteren zonder ingreep (zelfde "gerapporteerd"-regel, geen vlag), als `ontbrekend` in `/api/planning` (frontend `OntbrekendeRapportages.tsx`; annuleren via `app/annulatie.py`). **Jaargrafiek** (`Jaarkalender.tsx`, onder de weekplanning: ingrepen per dag sinds 1 januari, gemiddelde per week, verdeling per regio) via `GET /api/jaaroverzicht` (`ingrepen_per_dag`, `jaaroverzicht`). **Bewuste uitzondering op de groepsregel (Kasper, nov 2026): de totalen zijn persoonlijk**: een arts ziet enkel de eigen grafiek (de planning van een collega blijft wel zichtbaar, de grafiek niet), een admin die van elke arts van de groep (één tegelijk), een assistent nooit (403; `mag_jaaroverzicht`, `jaaroverzicht_toegestaan` in `/api/planning` stuurt de frontend). De ingrepen zelf blijven in `/ingrepen` voor de hele groep zichtbaar. Geen grafiek in de demo (404) |
| `app/annulatie.py` | Knop "Annulatie" bij een geplande ingreep (`Annulatie.tsx`, in het dagpaneel en bij de ontbrekende ingrepen; bevestiging met verplichte reden in de pagina). `POST /api/planning/annuleren` (`patient_id`, `planning_hash`, `reden` = `niet_opgedaagd`/`geannuleerd`/`andere`): in één transactie `INSERT` in `procedures_production.verwijderde_planningen` (zoals Retool, plus de kolommen `reden` en `geannuleerd_door` = e-mail; `date_entry` is tekst en komt uit `NOW()`) en `geplande_procedure = '{}'` op `patient`. 404 voor een patiënt buiten de groep, 409 als de hash niet meer klopt, 404 in de demo; alle artsen van de groep mogen (geen restrictie per arts). **Eerst `migraties/verwijderde_planningen_kolommen.sql` draaien, dan pas deployen.** De oude planning (omschrijving, zaal) wordt niet bewaard, zoals in Retool |
| `app/patient_zoek.py` | Zoek patiënt (`/patienten`, `ZoekPatient.tsx`). Niet gevonden = vermoedelijk spoedopname: de arts geeft geslacht, geboortedatum, lengte en gewicht in; `maak_aan()` doet een INSERT in `patient` en `zet_planning()` een UPDATE van `geplande_procedure` (de enige schrijfacties op die tabel buiten de demo) met een minimale planning (vandaag, plus de ingelogde gebruiker als die een arts is; assistenten en admins laten `arts_email` leeg en de arts kiest in het tarificatieformulier, waarvoor `nieuwe_tarificatie` en opslaan een planning zonder arts accepteren), daarna loopt de gewone flow via `/tarificatie/nieuw/{id}/{hash}`. Bestaat het nummer al (ook in een andere groep): 409. Een nieuw patiëntnummer moet aan `PATIENT_ID_REGELS` van de groep voldoen (AZDelta: 10 cijfers, MM: enkel cijfers; 422, en de frontend toont dan geen formulier); zoeken blijft tolerant omdat ±65 oude nummers afwijken (8 cijfers, letter O i.p.v. nul). In `patient` zijn enkel `patient_id` NOT NULL, `gewicht`/`lengte` bigint (hele getallen, optioneel), `geslacht` kleine letters (`man`/`vrouw`), `asa_klasse` tekst (`ASA klasse I`…`V`). Planning wordt enkel getoond als er geen ingreep binnen 1 dag van de datum is |
| `app/tarificatie.py` | Queries en voorinvulling van de tarificatie (stap 1) |
| `app/tarificatie_codes.py` | Voorstel RIZIV-codes (hoofdcode, extra, gips, A/H-partner). Bewaart niets |
| `app/patienten.py` | Kaart `1. Patiëntgegevens` bij de tarificatie (`PatientKaart.tsx`; de popup via het patiëntnummer, `PatientPopup.tsx`, is alleen-lezen): geboortedatum, lengte, gewicht, BMI, ASA (uit `patient`, niet te wijzigen) en de comorbiditeit. **Comorbiditeit hoort bij de ingreep**, niet bij de patiënt (`patient` heeft er geen kolommen voor): `ingrepen.cd_comorb`/`comorbiditeiten`/`tx_comorb_oth` (codes en labels met `\|` gescheiden; opties uit `curated_form_fields.thptkp` `CD_COMORB`, 24 u gecachet) plus de momentopname `ingrepen.patient_gegevens` (jsonb). De arts kiest ze in de kaart; ze gaat als `comorbiditeit` mee met `POST /api/tarificatie/opslaan` en `PUT …/ingreep/{id}`, server-side gevalideerd (`valideer`). Een nieuwe ingreep start met de waarde van de laatste ingreep van de patiënt (`laatste_comorbiditeit`; in de demo uit `demo.COMORBIDITEIT`, want bezoekers zien elkaars ingrepen niet); een ingreep verwijderen zet het voorstel dus terug. Bij een geplande gehospitaliseerde nieuwe ingreep zonder comorbiditeit staat de kaart open en is er geen volgende kaart; de server weigert (422) een nieuwe gehospitaliseerde ingreep zonder comorbiditeit, en ook een nieuwe ingreep (ook ambulant) met een procedure van een Sciensano-formulier (`app/sciensano.py`: knie-TKP, revisie en spacer, heup-THP, revisie en spacer, rug); bestaande ingrepen nooit. De catalogus geeft per procedure `comorbiditeit_verplicht`; kiest de arts zo'n procedure terwijl de comorbiditeit leeg is, dan springt `TarificatieFormulier.tsx` terug naar de patiëntkaart en blokkeert het opslaan. Een update zonder `comorbiditeit` laat de bestaande waarden staan. Postcode wordt niet gebruikt |
| `app/markers.py` | Kwalitatieve markers (stap 6 van de tarificatie, na de tarificatietabel en vóór de knop "Ingreep opslaan", `KwalitatieveMarkers.tsx`): revisie, infectie (types uit de vaste lijst `INFECTIE_TYPES`, vrije tekst), amyloidose biopsie, algemene markering (memo). Bewaard zoals Retool: `ingrepen.revisie`/`infectie` tekst `'true'`/`'false'`, `amyloidose_biopsie`/`markering` boolean, `infectie_informatie` labels met `\|`, `infectie_extra_tekst`, `markering_tekst`. "Geen van bovenstaande" wordt niet bewaard (enkel een controle in het scherm; een bestaande ingreep zonder enige marker opent met Geen aangevinkt). Optioneel blok `markers` in `POST /api/tarificatie/opslaan` en `PUT …/ingreep/{id}`, server-side gevalideerd (`valideer`: infectie vraagt een type, een niet-actief veld wordt leeg bewaard); zonder blok blijft een bestaande ingreep zoals ze was (nieuw: alles uit). Een procedure met `revisie` in de catalogus vinkt Revisie één keer vooraf aan. De markers gaan al naar de brief via het blok `ingreep_informatie` (`brief_parsers.ingreep_rijen` neemt alle ingreepkolommen met een waarde mee: `infectie: ja`, `infectie_informatie: A|B`, `markering_tekst: …`; `false` en leeg vallen weg, zoals in Retool). De bestaande data is opgekuist (nov 2026); de brief negeert `infectie_informatie`/`infectie_extra_tekst` zonder `infectie` en `markering_tekst` zonder `markering`. |
| `app/opslag.py` | Opslaan: `voorbereiden()` (controle, rijen uit de database) en `bewaar()` (één transactie). Nieuwe ingreep krijgt `imported = true` (dev-registraties later makkelijk te verwijderen); updates raken `imported` niet aan. **Assistent**: bij een nieuwe ingreep is een assistent of collega arts verplicht als de hoogste N-waarde van de hoofdcodes van de gekozen procedures hoger is dan `ASSISTENT_VERPLICHT_BOVEN_N` (200; 422, bestaande ingrepen niet, niet in de demo omdat die geen assistenten heeft); `opties.assistent_verplicht_boven_n` geeft de drempel aan de frontend, die terugspringt naar de algemene gegevens |
| `app/procedures.py` | Procedures zoeken (Gemini-embedding + trigram + RIZIV-code). Omschrijving, N-waarde en partner (A <-> H) per code komen uit `curated_form_fields.nomenclatuur_paar_latest` (één rij per paar; de oude tabellen `nomenclatuur` en `gips_nomenclatuur` worden niet meer gelezen). De keuzelijsten radioscopie en gips komen uit `curated_form_fields.gips_radioscopie_nummers` (één rij per paar: `riziv_gehospitaliseerd` PK + FK naar de paartabel, `categorie` Gips/Radioscopie, `domein`, `zeldzaam`) |
| `app/nomenclatuur_zoek.py` | `GET /api/nomenclatuur/zoeken?q=&verblijf=`: RIZIV-nummers zoeken (nummer of tekst) in `nomenclatuur_paar_latest` voor "Manueel RIZIV-nummer toevoegen" in de tarificatie (`RizivZoeken.tsx`, popup via een rij onderaan de tabel). Het verblijf volgt uit de ingreep; enkel actieve codes, max. 25 |
| `app/ingrepen.py` | Historiek met filters. Alle artsen van de groep zien elkaars ingrepen (filter op arts optioneel; een arts opent met zijn eigen ingrepen (`arts` leeg), `arts=alle` toont de hele groep, wie geen arts van de groep is opent met alle artsen) |
| `app/brief.py` | AI-brief: prompt als lijst blokken (`bouw_blokken`, `bouw_prompt`), Gemini-aanroep, bewaren in `aibrieven_ingrepen`. Dezelfde blokken gaan naar het model én naar het inspectiescherm |
| `app/brief_parsers.py` | Zuivere functies die codes uit `ingrepen.details` vertalen naar tekst; elke rij heeft status `ok`/`onvertaald`/`onbekend`; alles wat ingevuld is gaat naar het model, de status toont enkel waar de vertaling ontbreekt |
| `app/brieven_overzicht.py` | Overzicht van de recente AI-brieven met de correcties van de artsen (diff via `diff_match_patch`, als segmenten `gelijk`/`toegevoegd`/`verwijderd`; de frontend rendert ze als tekst) |
| `app/brief_voorbeelden.py` | Stijlbrief, recente brieven en correcties van de arts (SQL, gefilterd op arts en groep, enkel `ingreep_id > 4917`), Contentful-referentiebrieven |
| `app/brief_instructies.py` | Instructies voor het model en standaardstijlbrief, letterlijk uit Retool |
| `app/generic_formulier.py` | Generiek detailformulier `_3GenericDetailForm`: velden en keuzelijsten per `procedure_key` uit `curated_form_fields.generic_proc` en `generic_options`, genormaliseerd (`required`, `field_type`, `default_value`, opties) en gecachet; bij opslaan `valideer()` (types, onbekende sleutels, verplicht, verborgen velden en niet-toegelaten keuzes weglaten). `GET`/`POST /api/generic-formulier/{ingreep_id}`. Rijen met `email_adres` worden overgeslagen |
| `app/generic_regels.py` | Zuivere parser voor `visible_if`/`required_if` (meerdere schrijfwijzen, haakjes, AND/OR) naar een boom, en `is_waar` om hem te evalueren. Geen `eval` |
| `app/detailformulier.py` | Register `FORMULIEREN` (per formulier: voorvoegsel, bronnentabellen in `curated_form_fields`, algemeen domein, cementen, postop), ingreep + opgeslagen `details` en gecachte keuzelijsten |
| `app/formulier_override.py` | Tijdelijke koppeling procedure -> detailformulier in code (duimprothese: `_3DuimCMC`), voorrang op `procedures.detail_formulier` in `procedures.py` (catalogus, navigatie) en `detailformulier.hoort_bij_formulier`. Weg te halen zodra de database dezelfde waarden heeft |
| `app/demo.py`, `demo/seed_patienten.sql` | Demo-modus (zie "Demo" hieronder): acht fictieve patiënten, start van de flow, sessiefilter, limieten, seed-SQL (door Kasper te draaien) |
| `app/config.py`, `app/db.py` | Env vars, `TENANT_NAMES`, `ORTHO_GROUP`; async pool (app start ook zonder DB) |
| `frontend/` | `npm run dev` lokaal; `npm run build` bouwt naar `app/web` (gitignored) |
| `tests/` | pytest; `conftest.py` zet test-env vóór import van `app.config` |
| `deploy.sh`, `cloudbuild.yaml`, `Dockerfile` | Build en deploy |

Navigatie: `MENU` in `frontend/src/Kader.tsx` (losse links en uitklapmenu's, bv. Tabellen > AI-brieven).

Frontend-routes: `/`, `/aanmelden`, `/afgemeld`, `/fout`, `/ingrepen`, `/patienten`, `/tarificatie/nieuw/...`, `/tarificatie/ingreep/{id}`, `/detailformulier/{formulier}/{id}`, `/brief/{id}`, `/brieven-overzicht`. Auth-endpoints: `/auth/login`, `/auth/callback`, `/auth/me`, `/auth/logout`, `/auth/logged-out`, `/auth/dev` (enkel lokaal).

## Frontend

Businesslogica die de server moet afdwingen (groeperen, autorisatie) blijft in Python. **Formulierlogica die de arts live feedback geeft** (verplicht, uitgeschakeld, automatische waarden) staat bewust in de frontend. De bestanden van de frontend zijn publiek, de data (`/api`) niet.

**Kernregel over heel de app: een niet-actief veld heeft nooit een waarde.** Een veld dat uitgeschakeld is (`uit` in `regels`, of een verborgen sectie) mag nooit een prefill krijgen, nooit bewaard worden en dus nooit naar de AI-brief gaan. Voorbeeld: is het merk niet Touch, dan blijft "Maat van de steel (Touch)" leeg, ook al koos de arts dat veld vroeger vaak bij andere ingrepen. Borging in de frontend (`formulieren/engine.ts`): `metVoorstellen` vult geen uitgeschakeld veld in en verwijdert achteraf voorstellen in velden die door een latere keuze uitgeschakeld werden, en `naarDetails` bewaart enkel niet-uitgeschakelde velden. Houd je aan twee dingen bij elk formulier: (1) wat afhangt van een keuze krijgt een `uit`-regel, (2) de volgorde van velden in de secties zodat het sturende veld (merk, revisie) vóór de afhankelijke velden komt. Nieuw formulier of nieuwe regel = test dat een voorstel in een uitgeschakeld veld niet blijft staan. Een voorstel bevat enkel waarden die een keuze van het veld zijn (`metVoorstellen` krijgt de opties mee): een verouderde code uit de historiek (bv. een optie die uit `algemene_velden` verdween) wordt niet ingevuld, want de arts ziet ze niet maar ze zou wel bewaard worden en naar de AI-brief gaan. Dezelfde keuzecontrole geldt voor al bewaarde waarden bij het openen (`metGeldigeKeuzes`): een waarde die geen keuze meer is van haar veld wordt weggelaten en dus bij het opslaan niet meer bewaard. Datums worden nooit voorgesteld; de ontslagdatum (`DT_DISCHARGE`) start in elk nieuw detailformulier met het postoperatieve blok op vandaag (`Europe/Brussels`). Ook bij het openen van een bestaande ingreep geldt WYSIWYG: `uitDetails` neemt enkel velden uit de indeling van het formulier mee, dus wat er niet (meer) in staat verdwijnt bij het opslaan. Een veld uit een formulier halen is dus genoeg om het ook uit de bewaarde data te krijgen. Velden die de arts altijd zelf moet invullen (maten per merk in `duimCMC.ts`) krijgen nooit een voorstel: `geenVoorstel` in de config. Wisselt het sturende veld (merk), dan worden de velden van het vorige merk gewist (`bij`), zodat ze niet blijven hangen of terugkomen. Met `verbergUit: true` in de config verdwijnen niet-actieve velden ook uit het scherm (compacter; gebruikt in `duimCMC.ts`).

**Detailformulier knie-TKP**: `knieTkpIndeling.ts` (secties, labels, veldtypes), `knieTkpRegels.ts` (per veld `uit`/`verplicht`/`fout`/`bij`), `KnieTkpFormulier.tsx` en `KnieTkpVeld.tsx`.
- Opslagsleutels blijven `_3KnieTKP_<TECHNISCHE_NAAM>` (compatibel met Retool en Metabase); in de frontend zonder voorvoegsel.
- `details` is een plat jsonb-object; checkboxgroepen zijn arrays van strings.
- Opties komen uit `curated_form_fields.thptkp` (`domein='knieprothese'`, veld = `technical_names`), `algemene_velden` (anesthesie) en `cementen` (hoofdlettercolommen; `CEMENT_NAME_81` met antibiotica, `CEMENT_NAME_83` zonder).
- Secties 3.1 t/m 3.5 moeten in orde zijn om te kunnen opslaan; sectie N+1 verschijnt pas als N in orde is.

**Afbeeldingen en maten in vaste formulieren**: `FormulierConfig.afbeeldingen` toont een classificatieschema boven een veld (enkel als het veld actief is; bestanden in `frontend/public/classificaties/`, geen externe links; ontbreekt het bestand, dan blijft de plaats leeg). Schouderartroscopie: Lafosse, Habermeyer, Goutallier (veld `CD_CUFF_GOUTALLIER`, niet verplicht, uit zonder cufflesie); Patte (`CD_CUFF_RETRAC`). Knie-TKP: de maten (`CD_FEMO_SIZE`, `CD_TIB_SIZE`, `CD_PTR_SIZE`) volgen de gekozen prothese via `maten` in het antwoord (`generic_options`, procedures 609588000/90827004/27748003, zoals Retool `GetTKPFilteredSizes`); een prothese zonder eigen lijst valt terug op de algemene lijst, `tkp_persona_zimmer` hoort bij `persona_zimmer`, en een andere prothese wist de gekozen maten. `FormulierConfig.opties` krijgt daarvoor de huidige waarden mee. Generiek formulier: externe `image_url`'s uit `generic_options` die we zelf hosten (geen externe links) staan in `generic_formulier.LOKALE_AFBEELDINGEN`.

**Open bij `_3SchouderTSPR`**: de componentenlijsten zijn enkel Lima en niet per merk (`CD_FIRM`), net als in Retool; andere merken komen wel voor in de data. Het blok Schroeven (`CD_TSP_SCREWS_*`) van Retool ontbreekt nog.

**Generiek formulier** (`frontend/src/GeneriekFormulier.tsx`, `formulieren/generiek.ts`): geen config per formulier, de velden komen van `/api/generic-formulier/{id}`. `generiek.ts` is de spiegel van `generic_formulier.py`/`generic_regels.py` (live feedback; de server is doorslaggevend): pas je het ene aan, pas het andere aan. Opslagsleutels zijn de kale `technical_names`; waarden van verborgen velden worden bij opslaan weggelaten; `required`/`required_if` worden afgedwongen. Wat NIET werkt: persoonlijke aanpassingen (`email_adres`) en de brief-vertaling (volgt).

Een nieuw detailformulier = één config in `frontend/src/formulieren/<naam>.ts` (secties, labels, soorten, regels; engine in `engine.ts`, gedeelde blokken `postop.ts`/`perop.ts`), registratie in `formulieren/index.ts` en één `Formulier(...)` in `app/detailformulier.py`. Het postoperatieve en peroperatieve blok zijn afgeleid uit de opgeslagen data omdat de Retool-modules ontbreken in de export. `_3IngreepDetails` bevat enkel het gemeenschappelijke deel (peroperatief, beschrijving, postop); de domeinmodules (fractuur, voorvoet, enkelartroscopie) zijn niet nagebouwd. Duim CMC is wel gebouwd als eigen formulier `_3DuimCMC` (`formulieren/duimCMC.ts`; velden uit `curated_form_fields.handpols`; sleutels `_3DuimCMC_<naam>`, peroperatief en postoperatief kaal zoals in Retool; niets verplicht, geen vaste beginwaarden behalve de revisie uit de ingreep). Snelknoppen bij het postoperatieve blok (Retool-module `modulePostoperatief`: 6 voor schouder, "Vlot verloop THP" enkel bij `_3HeupTHP`) staan als data in `formulieren/postopKnoppen.ts`; `postopSectie(domein)` hangt ze aan het blok, `snelInvullen` slaat ongeldige codes stil over (controleer waarden na een wijziging tegen `algemene_velden`). Later komen de waarden uit een beheerpagina voor de hoofdarts. Het peroperatieve blok (`perop.ts`) bewaart kaal (`CA_ANESTESIE`, …); `Formulier.algemeen_per_procedure` laat de algemene opties het domein en de `procedure_key` van de ingreep volgen (zoals Retool). Historische Retool-ingrepen hebben `detailformulier = 'Algemeen'`: v3 opent ze pas na aanpassing van die waarde (en van `procedures.detail_formulier`) in de database.

## AI-brief

- Flow: tarificatie, dan detailformulier, dan `/brief/{id}`. In `/ingrepen` staat "Brief" (er is een bewaarde brief) of "Brief maken". Genereren gebeurt pas na een klik; de prompt is vooraf te inspecteren (tabs Gegevens, Stijl en voorbeelden, Instructies, Volledige prompt).
- Opslaan van de brief (`Brief.tsx`): de tekst gaat enkel naar het klembord als het opslaan geslaagd is (de brief wordt in het patiëntendossier geplakt; een `ClipboardItem` met een belofte start vanuit de klik en levert de tekst pas na het opslaan, zonder aparte Kopieer-knop) en daarna toont een popup "opgeslagen en gekopieerd" met de hoofdknop "Terug naar planning". Het opslaan is idempotent: `bewaarBrief` (`api.ts`) probeert bij een tijdelijke fout (geen verbinding, 5xx) tot 3 keer; een verlopen sessie (401) stuurt niet naar het aanmeldscherm maar toont een foutblok, zodat de ingetikte tekst niet verloren gaat. De serverlog bevat bij een mislukte poging het ingreepnummer en de SQLSTATE.
- De prompt wordt altijd op de server opgebouwd, nooit van de client overgenomen. "Willekeurige" Contentful-brieven zijn vast per ingreep (zaad = `ingreep_id`), zodat preview en verzonden prompt gelijk zijn.
- Zonder bereikbaar Contentful wordt niet gegenereerd. Contentful-`domein` is een lijst.
- Opslag in `procedures_production.aibrieven_ingrepen`: `aibrief` (bewerkt), `aibrief_origineel` (AI), `type_ai_brief = 'selfLearning'`. Een nieuwe generatie stuurt `origineel` mee; anders blijft het bestaande origineel staan. Schema ongewijzigd (Retool en Metabase lezen mee).
- Vertaling: alle formulieren uit het register `FORMULIEREN` (`app/detailformulier.py`) lopen door dezelfde `detail_rijen` (voorvoegsels en keuzelijsten uit het register; tag = `parsers.tag_van`, knie-TKP behoudt `knie_tkp_details`) en `_3GenericDetailForm` door `generic_rijen`; voor formulieren buiten het register (Heringreep, Ontslag, …) toont het scherm een waarschuwing. Labels die in `curated_form_fields` ontbreken staan `onvertaald` op het inspectiescherm (technische naam naar het model). Het generieke formulier gaat in de tag `<generic_form_details>` met regels `sectie label: waarde` (labels uit `generic_proc`/`generic_options`, ook uitgeschakelde opties, zodat oude waarden vertaalbaar blijven) en de vrije tekst `_3GenericDetail_T_ExtraInfo` ongewijzigd als `Extra info: …`. Bewaarde sleutels zonder veld bij de procedure (en onbekende `CA_*`-velden) gaan toch mee, met hun technische naam en de ruwe waarde, en staan `onbekend` op het inspectiescherm (bewuste keuze van Kasper: liever een code dan niets; Retool liet ze weg). `CA_*` blijft via de algemene vertaling lopen. Oude `CA_*`-codes (kine, wondzorg, DVT) zijn soms onvertaald: dat is echte data en staat rood in het scherm.
- Model via `GEMINI_BRIEF_MODEL` (standaard `gemini-3-flash-preview`; het Retool-model is onbekend). `topP 0.1`, `thinkingLevel low`, 3 pogingen.
- **Open**: de geboortedatum wordt nog niet gemaskeerd vóór de Gemini-call (TODO in `app/brief.py`). Doen vóór een tweede ziekenhuis of bredere uitrol.

## Demo (demo.reporth.be)

Aparte Cloud Run-service met dezelfde image en `DEMO_MODE=true`; zelfde database, groep `AZDemo` (`ORTHO_GROUP` volgt de modus). Geen login: de middleware zet elke bezoeker meteen als demo-arts (`DEMO_ARTS_EMAIL`, een arts uit groep AZDemo) in zijn eigen sessie. Campussen komen uit `curated_form_fields.ziekenhuizen_campussen` gefilterd op `ortho_group` (AZDemo: 8887 AZ Demo Noord, 8888 AZ Demo Zuid); `ingrepen.ziekenhuis` komt uit de campusrij. Het opnamenummer van alle demopatiënten is `11111111`. Env vars: `DEMO_MODE`, `DEMO_ARTS_EMAIL`, `DEMO_CAMPUS_CODE` (een van die campuscodes, optioneel), `SESSION_SECRET`, `DATABASE_URL` (+ Gemini/Contentful); `config.py` weigert te starten als `ENTRA_CLIENT_SECRET`, `ADMIN_EMAILS` of `DEV_LOGIN_EMAIL` ook gezet zijn. Lokaal testen: `DOTENV_PATH=.env.demo` (eigen bestand, zodat de Entra-instellingen van `.env` niet meekomen).
- Landing `/` toont acht kaarten (`Demo.tsx`, grijze silhouetten, tekst uit `demo.PROFIELEN`). Een klik doet `POST /api/demo/start/{nr}`: de server zet `geplande_procedure` van die demopatiënt (`DEMO-P01…08`, groep AZDemo) op vandaag en geeft `patient_id` + `planning_hash`; daarna loopt de gewone flow. Dit is de enige schrijfactie buiten het gewone opslaan, en raakt enkel die acht rijen.
- Bezoekers zien niets van elkaar: de ingreep-id's die ze zelf bewaren staan in de sessiecookie (`demo.onthoud`); elk endpoint met `{ingreep_id}` geeft 404 voor andere (router-afhankelijkheid `demo.controleer_ingreep`), `/api/ingrepen` filtert erop, `/api/brieven-overzicht` bestaat niet. De brief gebruikt in de demo geen persoonlijke stijl, eerdere brieven of correcties (de demo-arts is gedeeld).
- **Prefills (bewuste uitzondering op de groepsisolatie, Kasper okt 2026)**: in de demo gebruikt de voorinvulling van de detailformulieren de gewoontes van de artsen van `AZDelta` (`demo.PREFILL_GROEP`; enkel geaggregeerde waarden, ≥3 keer en >50%, geen patiënt- of artsgegevens). Bij een nog leeg formulier met voorstellen (`prefills_vraag` in het antwoord) vraagt een popup in `Detailformulier.tsx` of de bezoeker ze gebruikt of blanco start. Geen sessievlag of knop meer.
- Deelvoorbeeld (WhatsApp e.d.): in de demo vervangt `main.demo_html` de `<title>` in `index.html` door `demo.head_tags()` (titel "Demo Reporth", tagline, Open Graph/Twitter, `noindex` + `X-Robots-Tag`); afbeelding `frontend/public/og-demo.png` (1200×630, vierkant logo op accentkleur). Productie houdt de gewone `<title>`. Crawlers voeren geen JavaScript uit, dus dit staat niet in React.
- Het menu van de demo bevat enkel "Patiënten" (geen Ingrepen, Zoek patiënt of Rapporten).
- Gemini is publiek bereikbaar: limiet per sessie en per dag (`demo.LIMIETEN`, 429) op brief genereren en procedures zoeken met tekst.
- Opruiming: `demo.opruimen()` verwijdert bij het starten van een demopatiënt (hoogstens eens per 10 minuten per instantie) de `imported`-ingrepen van `DEMO-P…`-patiënten in groep AZDemo ouder dan 24 uur. Zonder bezoekers blijven oude ingrepen dus staan tot de volgende bezoeker (Metabase ziet ze zolang).
- Deploy: `deploy_demo.sh` (aparte service, eigen sessiesecret `reporth-demo-session-secret`, zelfde database-URL/Gemini/Contentful); domain mapping en CNAME in README.
- **Open**: `procedure_keys` van de demopatiënten (nu leeg, de arts zoekt zelf); eigen databasegebruiker met beperkte rechten voor de demo-service (nu dezelfde `DATABASE_URL` als productie).

## Open bij de go-live (Retool uitgefaseerd)

- **Tijdelijk: `EMAIL_ALIASSEN`** (`app/config.py`, toegepast bij het aanmelden in `app/auth.py`): zet het Entra-adres van een gebruiker om naar het adres in `artsen`/`assistenten` (nu Pieter Vandenabeele: azdelta.be -> hotmail). Weg te halen (tabel, import en regel in `auth.py`) zodra Kasper de adressen in de database heeft aangepast.

De databasewijzigingen die niet eerder mogen (Retool leest dezelfde tabellen) staan klaar in `migraties/go_live_database.sql`: procedurelijst en `ingrepen.detailformulier` voor de duimprothese (`_3DuimCMC`), de overige `Algemeen`-ingrepen, optioneel de ontslagdatum zonder tijd, en de open beslissingen over verouderde codes. Daarna `app/formulier_override.py` en zijn verwijzingen (`procedures.py`, `detailformulier.py`) weghalen. Controleer bij de go-live ook de open punten onder "Open" bij AI-brief en Demo.

## Commando's

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env                       # invullen: ENTRA_CLIENT_SECRET, SESSION_SECRET, DATABASE_URL
cloud-sql-proxy orthopediereportingproject:europe-west1:orthopedie-reporting-db   # DB op 127.0.0.1:5432 (= productie!)
uvicorn app.main:app --reload --port 8000
(cd frontend && npm install && npm run dev)  # http://localhost:5173 (proxy naar 8000)
# Zonder Microsoft-login: zet DEV_LOGIN_EMAIL in .env en open http://localhost:8000/auth/dev
python -m pytest
(cd frontend && npm run build)             # typecheck + build
./deploy.sh                                # bouwt en deployt naar Cloud Run
```

## Conventies en valkuilen

- **SQL haalt op, Python verwerkt.** Simpele, altijd geparametriseerde queries. Waarden die de *structuur* bepalen (kolomnamen, sortering) via een whitelist.
- **Kleine stappen**: liever meerdere kleine testbare functies dan één grote.
- **Geen `COALESCE`, `CASE` of `IS NULL` met parameters in SQL** (PostgreSQL kan het type dan niet afleiden: `AmbiguousParameter`, 503); kies de waarde of de variant in Python en stuur gewone parameters naar een kolom. De tests mocken de database en zien dit niet; `python scripts/controleer_sql.py` (proxy aan) laat elke SQL-constante met `EXPLAIN` in een read-only transactie door de echte database controleren (optioneel, geen vast onderdeel van de deploy). Bij een databasefout logt `db.fout_tekst` de SQLSTATE en, voor fouten in de query zelf (klasse 42), de Postgres-melding.
- **Geen HTML in Python**: loginfouten zijn redirects naar `/fout?reden=<code>` (enkel codes). Nooit `dangerouslySetInnerHTML`.
- **Toegang**: `/api/*` geeft 401 zonder sessie; nieuwe data hoort altijd onder `/api`. De frontend stuurt bij een 401 naar `/aanmelden`.
- **Middleware-volgorde** (`main.py`): de laatst toegevoegde draait eerst. `SessionMiddleware` moet als laatste worden toegevoegd. Uitvoering: Session → SecurityHeaders → LoginRequired → routes (frontend-mount laatst).
- **Issuer-validatie** is eigen code (`is_valid_issuer`): `iss` moet exact `https://login.microsoftonline.com/{tid}/v2.0` zijn én `tid` in `ENTRA_ALLOWED_TENANTS`. Niet vervangen door de Authlib-standaard.
- **Identiteit** op `tid` + `oid`, niet op e-mail. **`SameSite=lax`** op de sessiecookie is nodig (top-level navigatie terug van Microsoft).
- **Toegang = enkel de `ortho_group` (bewuste beslissing van Kasper, okt 2026)**: alle artsen binnen dezelfde ortho_group mogen elkaars ingrepen, tarificatie, detailformulieren en brieven zien én bewerken (ook verwijderen). Er is **géén** restrictie per arts: bouw er geen (geen "enkel eigen ingrepen", geen 404 voor andermans ingrepen binnen de groep). De enige grens is de groep: `api._groep()` geeft de artsen van de groep terug en geeft 403 aan wie er niet toe hoort (geen arts, geen actieve assistent, geen admin); een ingreep van een arts buiten de groep geeft 404. Dit geldt ook voor nieuwe endpoints. Verfijning per ziekenhuis volgt pas via principe 2.
- **Datumfilter in SQL** vergelijkt de ISO-tekst (`geplande_procedure->>'date_procedure'`) zodat `idx_patient_date_procedure` bruikbaar blijft. Niet casten in de `WHERE`.
- **Cache** (`app/cache.py`): `@gecached(seconden)` enkel op referentiedata zonder `ingreep_id`/`patient_id` in de argumenten (Contentful, keuzelijsten, artsenlijst, campussen, assistenten, procedurecatalogus). Gedeeld over gebruikers per serverinstantie; bij een fout krijg je het oude resultaat. **Admins (`ADMIN_EMAILS`) omzeilen de cache** (`api.cache_modus`) en zien wijzigingen meteen; hun resultaten verversen de cache voor iedereen. Resultaten zijn gedeeld: niet wijzigen. Nooit cachen: planning, historiek, ingreepdetails, brieven, eigen brieven/correcties/stijlbrief van de arts. Tests starten met een lege cache (`conftest.py`).
- **Gerapporteerd** = er bestaat een ingreep voor die patiënt tot 1 dag voor of na de geplande datum. Tijdzone `Europe/Brussels` (`planning.TZ`).
- Bij DB-problemen geeft de API een 503 (JSON) en toont de frontend "Opnieuw proberen".
- **Dev-login** (`DEV_LOGIN_EMAIL`) enkel lokaal: `config.py` weigert te starten als die op Cloud Run (`K_SERVICE`) staat. Nooit in `deploy.sh`.
- **Planning-links** dragen `patient_id` en `planning_hash` (12 tekens, md5 van `geplande_procedure`) als versiecontrole; de server leest de planning altijd opnieuw.

## Tests

- pytest + FastAPI `TestClient`. Tests raken nooit de echte database (`DATABASE_URL` wijst naar een dode poort) en doen geen netwerkcalls naar Microsoft of Gemini: mocken.
- Verplicht: issuer-validatie, 401 zonder sessie op `/api/*`, groepstoegang (403 buiten de groep, 404 voor ingrepen van een andere groep), en zodra van toepassing isolatie tussen ziekenhuizen, anonimisering vóór AI-calls, Transfile golden files.
- Frontend heeft geen testrunner: gebruik `npm run build`.
- Draai de tests tot ze slagen voordat je een taak afrondt.

## Privacy, GDPR en logging

- De data is **gepseudonimiseerde persoonsgegevens** (GDPR art. 4(5)), niet anoniem; GDPR blijft volledig van toepassing. Het ziekenhuis beheert de heridentificatiesleutel en wie toegang heeft (zie "Toegang van artsen" onder Secrets en config; MFA en Conditional Access gelden automatisch). Dit is een eis van de DPO's.
- **Vóór elke call naar een externe AI-API** (Gemini) worden gegevens verder geanonimiseerd (o.a. geboortedatum gerandomiseerd), via één centrale functie. Stuur nooit veldcombinaties of documentbeelden door zonder die stap.
- **Brieven**: de volledige prompt bevat voorlopig de echte geboortedatum (bewust uitgesteld, zie AI-brief). Log nooit de prompt of de brieftekst.
- **Uitzondering**: procedures zoeken (`app/procedures.py`) stuurt enkel de zoektekst naar Gemini, nooit patiëntgegevens; die tekst wordt niet gelogd. `GEMINI_API_KEY` is optioneel (zonder sleutel blijft zoeken op tekst en code werken).
- Sessie bevat enkel `name`, `email`, `oid`, `tid` (geen tokens), cookie `reporth_session`, 8 uur geldig.
- Log (stdout → Cloud Logging) enkel technische gegevens (`login ok` / `login geweigerd reden=…` met `tid` en `oid`, foutklassen). **Nooit** namen, e-mailadressen, tokens, verslagtekst of patiëntgegevens.
- Links zonder login (bv. verslag openen vanuit een mail) enkel met tijdsgebonden tokens, audit-logging en lichte verificatie.
- Geen analytics, externe scripts of CDN's.

## Domein

- **Ingreep**: wat de chirurg uitvoerde; 1 of meer procedures. Classificatie deels op keywords en codebereiken.
- **Tarificatie / nomenclatuur**: officiële RIZIV-codes en honoraria. **Lateraliteit**: links/rechts/bilateraal; beïnvloedt facturatie.
- **Arts / chirurg / assistent**: rollen; assistenten registreren vaak voor een supervisor.
- **Procedurelijst**: onderhouden door Paul; lijsten van andere ziekenhuizen worden via embeddings gemapt.
- **PROM's**: patient-reported outcome measures, soms als gescande formulieren.

## Secrets en config

- `.env` staat in `.gitignore`: nooit committen, tonen of uitlezen. `.env.example` bevat enkel placeholders.
- Productie-secrets (`reporth-v3-entra-client-secret`, `reporth-v3-session-secret`, `reporth-v3-database-url`) staan in Secret Manager; `deploy.sh` bevat er geen. `reporth-v3-contentful-token` en `reporth-v3-gemini-api-key` bestaan en zijn gekoppeld in `deploy.sh`. De demo (`deploy_demo.sh`) hergebruikt die en de database-URL, en heeft een eigen `reporth-demo-session-secret`.
- Op Cloud Run wijst `DATABASE_URL` naar de Unix-socket `/cloudsql/<instance>`; enkel de URL verschilt.
- Nieuw ziekenhuis: admin consent door hun beheerder, tenant-ID in `ENTRA_ALLOWED_TENANTS` (`deploy.sh`), leesbare naam in `TENANT_NAMES` (`app/config.py`).
- **Toegang van artsen**: ze komen als **gast** (B2B) binnen in de Reporth-tenant (`ENTRA_AUTHORITY` in `deploy.sh`). Uitnodigen: Entra, Users, New user, Invite external user met hun werkadres (exact het adres in `artsen`; invite redirect URL `https://v3.reporth.be`). **Niet** aan de app toewijzen: dat gebeurt in de praktijk niet (Paul en Alexander zijn ook enkel gast, 0 apps) en is niet nodig. Zonder rij in `artsen` of actieve `assistenten` geeft de app 403.
- Redirect-URI's in Entra: `callback` en `logged-out` voor `https://v3.reporth.be` en `http://localhost:8000`.
- De Retool-export (`2026-10-27_Reporth_versie_Retool/`) is een lokale referentie en hoort **niet** in git (kan secrets of resource-ID's bevatten).

Zie `README.md` voor deploy, secrets en domeinen.

## Werkwijze

1. **Toon eerst een kort plan** voor elke niet-triviale wijziging en wacht op akkoord.
2. **Geen `gcloud`-commando's die resources aanmaken, wijzigen of verwijderen** (en geen `./deploy.sh`) zonder expliciete toestemming. Lezen (`describe`, `list`) mag.
3. **Geen schrijfoperaties op de productiedatabase** zonder expliciete toestemming. De proxy is productie: behandel hem als read-only.
4. Nooit de waarde van een secret printen, loggen of committen.
5. Bij twijfel over facturatieregels, RIZIV-codes of medische betekenis: vraag het, verzin niets.
6. Sluit een taak af met een korte checklist van wat Kasper zelf nog moet doen (Entra, secrets, DNS bij Vercel, enz.).

## Git

Repo: `kvanlombeek/azdelta_v3_reporth` (privé), branch `main`. Commit enkel op verzoek.
