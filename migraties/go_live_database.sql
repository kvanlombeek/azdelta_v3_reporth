-- Databasewijzigingen die pas bij de go-live van v3 horen (Retool wordt uitgefaseerd). Niet eerder uitvoeren: Retool leest dezelfde
-- tabellen en kolommen. Elke stap: eerst de telling, dan de update in een transactie (BEGIN; ... COMMIT of ROLLBACK).
-- Na stap 1 en 2 kan `app/formulier_override.py` weg (en de verwijzingen in `app/procedures.py` en `app/detailformulier.py`).

-- ===== 1. Procedurelijst: de duimprothese krijgt het formulier `_3DuimCMC` (navigatie na de tarificatie) =====
SELECT procedure_key, detail_formulier FROM curated_form_fields.procedures
WHERE procedure_key IN ('239478005','609176006_THUMB_1','609176006_THUMB_INSERT','609176006_THUMB_TOT');

UPDATE curated_form_fields.procedures SET detail_formulier = '_3DuimCMC'
WHERE procedure_key IN ('239478005','609176006_THUMB_1','609176006_THUMB_INSERT','609176006_THUMB_TOT');

-- ===== 2. Historische duimingrepen: `Algemeen` (Retool) wordt `_3DuimCMC` =====
SELECT procedure_key, count(*) FROM procedures_production.ingrepen
WHERE detailformulier = 'Algemeen' AND procedure_key IN ('239478005','609176006_THUMB_1','609176006_THUMB_INSERT','609176006_THUMB_TOT')
GROUP BY 1;                                                                     -- verwacht ±321

UPDATE procedures_production.ingrepen SET detailformulier = '_3DuimCMC'
WHERE detailformulier = 'Algemeen' AND procedure_key IN ('239478005','609176006_THUMB_1','609176006_THUMB_INSERT','609176006_THUMB_TOT');

-- ===== 3. Overige `Algemeen`-ingrepen (±3000): v3 opent ze pas als `detailformulier` een formulier is dat v3 kent =====
-- Alleen ingrepen waarvan de procedure in de procedurelijst een formulier heeft (na stap 1), met de waarde uit die lijst.
SELECT c.detail_formulier, count(*)
FROM procedures_production.ingrepen i JOIN curated_form_fields.procedures c ON c.procedure_key = i.procedure_key
WHERE i.detailformulier = 'Algemeen' AND c.detail_formulier IS NOT NULL
GROUP BY 1 ORDER BY 2 DESC;

UPDATE procedures_production.ingrepen i SET detailformulier = c.detail_formulier
FROM curated_form_fields.procedures c
WHERE c.procedure_key = i.procedure_key AND i.detailformulier = 'Algemeen' AND c.detail_formulier IS NOT NULL;

-- ===== 4. Optioneel: ontslagdatum zonder tijd (Retool bewaarde datum + tijd; v3 bewaart enkel de datum) =====
SELECT count(*) FROM procedures_production.ingrepen WHERE length(details->>'DT_DISCHARGE') > 10;     -- ±5800

UPDATE procedures_production.ingrepen
SET details = jsonb_set(details, '{DT_DISCHARGE}', to_jsonb(left(details->>'DT_DISCHARGE', 10)))
WHERE length(details->>'DT_DISCHARGE') > 10;

-- ===== 5. Open: verouderde codes zonder vervangende optie (beslissing van Kasper) =====
-- CA_INCISIE `inc_lazyS` (9 duimingrepen) en `inc_ip` (4): nieuwe optie in curated_form_fields.algemene_velden, of laten vervallen.
-- CD_DIAGS_REV `DI00017` (5), CD_REV_IMPLANT_PARTS `64234005` (5): idem. Kine-codes staan in het verkeerde veld (CA_POSTOP_KINESIST, ±17).

-- ===== Al uitgevoerd op 2026-11-11 =====
-- algemene_velden: CA_DIAGNOSE `RHIZARTROSE` -> `37895003`; ingrepen: CA_DIAGNOSE `RHIZARTROSE` -> `37895003`;
-- ingrepen: CA_POSTOP_WOUND_CARE `sut_out_2w` -> `wound_sut_out_2w`; CA_INCISIE `moberg_gedda` -> `INC_MOBERG_GEDDA`.

-- ===== 6. Eén brief per ingreep afdwingen (pas na het uitfaseren van Retool; de dubbele rijen zijn al opgeruimd) =====
-- Nu is `aibrieven_ingrepen` uniek op (patient_id, ingreep_id, procedure_key). Verandert een van die drie na het bewaren, dan ontstaat een tweede
-- rij voor dezelfde ingreep. v3 houdt sinds nov 2026 zelf één rij per ingreep bij; Retool niet, en met deze index zou een Retool-opslag met een
-- gewijzigde procedure een fout geven. Dus pas bij de go-live. Controle vooraf: 0 rijen.
SELECT ingreep_id, count(*) FROM procedures_production.aibrieven_ingrepen GROUP BY ingreep_id HAVING count(*) > 1;

CREATE UNIQUE INDEX CONCURRENTLY aibrieven_unique_ingreep ON procedures_production.aibrieven_ingrepen (ingreep_id);

-- ===== Al uitgevoerd op 2026-11-23 (chat met je data) =====
-- Nieuw: procedures_production.chat_logboek (id bigserial PK, tijdstip timestamptz, ortho_group, gebruiker_email, vraag, antwoord, gereedschappen jsonb,
--   model, duur_ms, tokens_in, tokens_uit, fout, beoordeling smallint; indexen op (ortho_group, tijdstip DESC) en (gebruiker_email, tijdstip DESC)).
-- Nieuw: procedures_production.brief_embeddings (ingreep_id, stuk_nr smallint, embedding vector(768), brief_hash, model, tsv tsvector met GIN-index,
--   aangemaakt; PK (ingreep_id, stuk_nr)). Gevuld met scripts/indexeer_brieven.py.
-- aibrieven_ingrepen: 6 dubbele rijen (ingreep 5781, 7491, 8628, 8630, 10478, 10545; oudere rij per ingreep) opgeruimd; oorzaak: de unieke sleutel is
--   (patient_id, ingreep_id, procedure_key) en een wijziging van de hoofdprocedure gaf een tweede rij.
