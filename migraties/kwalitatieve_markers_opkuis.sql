-- Opkuis van de kwalitatieve markers in procedures_production.ingrepen (revisie, infectie, amyloidose, markering).
-- Geen haast en geen voorwaarde voor v3: v3 leest NULL en lege tekst als "niet gekozen". Retool en Metabase lezen dezelfde kolommen,
-- dus alles hieronder houdt de bestaande vorm (revisie/infectie = tekst 'true'/'false', amyloidose/markering = boolean).
-- Elke stap: eerst de telling (SELECT), dan de update in een transactie (BEGIN; ... COMMIT of ROLLBACK). Niet gedraaid door Claude.
-- Tellingen op 2026-11-19 staan erbij.

-- ===== 1. amyloidose_biopsie en markering: NULL wordt false =====
-- Oude rijen (voor die kolommen bestonden) hebben NULL; Retool lees NULL als "niet aangevinkt". Zo werken Metabase-filters op = false ook.
SELECT count(*) FILTER (WHERE amyloidose_biopsie IS NULL) AS amyloidose_null,      -- 1353
       count(*) FILTER (WHERE markering IS NULL)          AS markering_null        -- 2556
FROM procedures_production.ingrepen;

BEGIN;
UPDATE procedures_production.ingrepen SET amyloidose_biopsie = false WHERE amyloidose_biopsie IS NULL;
UPDATE procedures_production.ingrepen SET markering = false WHERE markering IS NULL;
COMMIT;

-- ===== 2. Teksten bij een uitgezette markering (niet-actief veld = geen waarde) =====
-- markering_tekst terwijl markering niet aan staat (4 rijen). Bekijk ze eerst: is het memo bedoeld, dan markering op true zetten
-- in plaats van de tekst te wissen.
SELECT ingreep_id, date_procedure, markering, markering_tekst
FROM procedures_production.ingrepen
WHERE markering IS NOT TRUE AND coalesce(markering_tekst, '') <> '';

-- Variant A: de tekst wissen.
-- UPDATE procedures_production.ingrepen SET markering_tekst = '' WHERE markering IS NOT TRUE AND coalesce(markering_tekst, '') <> '';
-- Variant B: het memo was bedoeld, dus de markering aanzetten.
-- UPDATE procedures_production.ingrepen SET markering = true WHERE markering IS NOT TRUE AND coalesce(markering_tekst, '') <> '';

-- infectie_informatie terwijl infectie niet 'true' is (3 rijen). Zelfde afweging: was het een infectie, dan infectie op 'true'.
SELECT ingreep_id, date_procedure, infectie, infectie_informatie, infectie_extra_tekst
FROM procedures_production.ingrepen
WHERE infectie <> 'true' AND coalesce(infectie_informatie, '') <> '';

-- Variant A: de types wissen.
-- UPDATE procedures_production.ingrepen SET infectie_informatie = '' WHERE infectie <> 'true' AND coalesce(infectie_informatie, '') <> '';
-- Variant B: de infectie was bedoeld.
-- UPDATE procedures_production.ingrepen SET infectie = 'true' WHERE infectie <> 'true' AND coalesce(infectie_informatie, '') <> '';

-- ===== 3. Infectie zonder type (93 rijen): enkel bekijken, niet automatisch op te lossen =====
-- v3 vraagt bij het opslaan van zo'n ingreep alsnog het type (verplicht). Welk type het was, kan geen query raden.
SELECT ingreep_id, date_procedure, arts, procedure_key, infectie_extra_tekst
FROM procedures_production.ingrepen
WHERE infectie = 'true' AND coalesce(infectie_informatie, '') = ''
ORDER BY date_procedure DESC;

-- ===== 4. Optioneel: NULL en '' gelijk trekken voor de vrije tekst =====
-- Retool schrijft sinds kort '' voor een lege tekst, oudere rijen hebben NULL (v3 behandelt beide gelijk). Enkel nodig voor wie in
-- Metabase op IS NULL filtert. Kies één vorm; hier NULL (de oude vorm).
SELECT count(*) FILTER (WHERE infectie_extra_tekst = '') AS extra_leeg,             -- 8377
       count(*) FILTER (WHERE infectie_informatie = '')  AS informatie_leeg,         -- 8249
       count(*) FILTER (WHERE markering_tekst = '')      AS markering_leeg           -- 13736
FROM procedures_production.ingrepen;

-- BEGIN;
-- UPDATE procedures_production.ingrepen SET infectie_extra_tekst = NULL WHERE infectie_extra_tekst = '';
-- UPDATE procedures_production.ingrepen SET infectie_informatie = NULL WHERE infectie_informatie = '';
-- UPDATE procedures_production.ingrepen SET markering_tekst = NULL WHERE markering_tekst = '';
-- COMMIT;

-- ===== Gecontroleerd en in orde =====
-- Geen onbekende types in infectie_informatie (alle 8 labels komen uit de vaste lijst), geen spaties rond de `|`,
-- geen NULL in revisie of infectie, geen infectie_extra_tekst zonder infectie.
