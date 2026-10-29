-- Seed van de acht fictieve demopatiënten (demo.reporth.be). EERST NAKIJKEN, dan zelf draaien.
--
-- Raakt enkel nieuwe rijen met patient_id 'DEMO-P01' t/m 'DEMO-P08' in de groep AZDemo; bestaande rijen blijven staan.
-- De planning (geplande_procedure) zet de demo-service zelf bij elke klik op vandaag; hier blijft ze leeg ('{}').
--
-- CONTROLEER VOORAF (enkel lezen) en pas dit bestand aan:
--   1. Kolommen en NOT NULL-kolommen:  \d procedures_production.patient
--   2. Waarden van geslacht:           SELECT DISTINCT geslacht FROM procedures_production.patient;   (hier: 'Man' / 'Vrouw')
--   3. Type van gewicht/lengte/bmi/asa_klasse en date_of_birth (tekst of getal/datum); de waarden hieronder zijn tekstliteralen
--      die Postgres naar het kolomtype omzet.
--   4. Bestaat er een campus voor AZDemo?
--        SELECT * FROM curated_form_fields.ziekenhuizen_campussen WHERE campus_naam ILIKE '%demo%' OR ziekenhuis ILIKE '%demo%';
--      Die campus_code komt in de env var DEMO_CAMPUS_CODE van de demo-service. (De campuslijst in de tarificatie is die van
--      'AZ Delta'; de code moet daarin voorkomen, anders kiest de bezoeker de campus zelf.)
--   5. De artsen van groep AZDemo:     SELECT naam, email, actief, rizivnr FROM procedures_production.artsen WHERE ortho_group = 'AZDemo';
--      Kies één actieve arts met rizivnr; dat e-mailadres wordt DEMO_ARTS_EMAIL.

INSERT INTO procedures_production.patient
    (patient_id, ortho_group, geslacht, date_of_birth, gewicht, lengte, postcode, bmi, asa_klasse, geplande_procedure)
SELECT 'DEMO-P01', 'AZDemo', 'Man', current_date - interval '68 years' - interval '40 days', '82', '176', '8800', '26.5', '2', '{}'::jsonb
WHERE NOT EXISTS (SELECT 1 FROM procedures_production.patient WHERE patient_id = 'DEMO-P01');

INSERT INTO procedures_production.patient
    (patient_id, ortho_group, geslacht, date_of_birth, gewicht, lengte, postcode, bmi, asa_klasse, geplande_procedure)
SELECT 'DEMO-P02', 'AZDemo', 'Vrouw', current_date - interval '72 years' - interval '40 days', '91', '164', '8800', '33.8', '3', '{}'::jsonb
WHERE NOT EXISTS (SELECT 1 FROM procedures_production.patient WHERE patient_id = 'DEMO-P02');

INSERT INTO procedures_production.patient
    (patient_id, ortho_group, geslacht, date_of_birth, gewicht, lengte, postcode, bmi, asa_klasse, geplande_procedure)
SELECT 'DEMO-P03', 'AZDemo', 'Man', current_date - interval '24 years' - interval '40 days', '78', '183', '8800', '23.3', '1', '{}'::jsonb
WHERE NOT EXISTS (SELECT 1 FROM procedures_production.patient WHERE patient_id = 'DEMO-P03');

INSERT INTO procedures_production.patient
    (patient_id, ortho_group, geslacht, date_of_birth, gewicht, lengte, postcode, bmi, asa_klasse, geplande_procedure)
SELECT 'DEMO-P04', 'AZDemo', 'Vrouw', current_date - interval '55 years' - interval '40 days', '68', '165', '8800', '25.0', '2', '{}'::jsonb
WHERE NOT EXISTS (SELECT 1 FROM procedures_production.patient WHERE patient_id = 'DEMO-P04');

INSERT INTO procedures_production.patient
    (patient_id, ortho_group, geslacht, date_of_birth, gewicht, lengte, postcode, bmi, asa_klasse, geplande_procedure)
SELECT 'DEMO-P05', 'AZDemo', 'Vrouw', current_date - interval '61 years' - interval '40 days', '73', '162', '8800', '27.8', '2', '{}'::jsonb
WHERE NOT EXISTS (SELECT 1 FROM procedures_production.patient WHERE patient_id = 'DEMO-P05');

INSERT INTO procedures_production.patient
    (patient_id, ortho_group, geslacht, date_of_birth, gewicht, lengte, postcode, bmi, asa_klasse, geplande_procedure)
SELECT 'DEMO-P06', 'AZDemo', 'Man', current_date - interval '79 years' - interval '40 days', '70', '172', '8800', '23.7', '3', '{}'::jsonb
WHERE NOT EXISTS (SELECT 1 FROM procedures_production.patient WHERE patient_id = 'DEMO-P06');

INSERT INTO procedures_production.patient
    (patient_id, ortho_group, geslacht, date_of_birth, gewicht, lengte, postcode, bmi, asa_klasse, geplande_procedure)
SELECT 'DEMO-P07', 'AZDemo', 'Vrouw', current_date - interval '47 years' - interval '40 days', '64', '168', '8800', '22.7', '1', '{}'::jsonb
WHERE NOT EXISTS (SELECT 1 FROM procedures_production.patient WHERE patient_id = 'DEMO-P07');

INSERT INTO procedures_production.patient
    (patient_id, ortho_group, geslacht, date_of_birth, gewicht, lengte, postcode, bmi, asa_klasse, geplande_procedure)
SELECT 'DEMO-P08', 'AZDemo', 'Man', current_date - interval '58 years' - interval '40 days', '84', '178', '8800', '26.5', '3', '{}'::jsonb
WHERE NOT EXISTS (SELECT 1 FROM procedures_production.patient WHERE patient_id = 'DEMO-P08');

