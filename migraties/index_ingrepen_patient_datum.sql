-- Index op procedures_production.ingrepen (patient_id, date_procedure)
--
-- Waarom: opzoekingen per patiënt (is deze geplande ingreep al gerapporteerd?, Zoek patiënt, laatste comorbiditeit) deden een
-- volledige scan van `ingrepen` (16 000+ rijen), want er was enkel een index op arts_email en op de sleutel.
-- Eén samengestelde index volstaat: hij dient zowel `WHERE patient_id = ...` als `patient_id = ... AND date_procedure BETWEEN ...`
-- (een aparte index op date_procedure is hier niet nodig).
--
-- Veilig voor Retool en Metabase: enkel een toevoeging, er verandert niets aan tabellen of kolommen.
-- CONCURRENTLY: blokkeert schrijven niet. Het mag NIET in een transactie draaien: voer deze twee statements apart uit
-- (in psql gewoon plakken; in een SQL-tool met "auto-commit" aan, één statement per keer).

CREATE INDEX CONCURRENTLY IF NOT EXISTS ingrepen_patient_datum_idx
    ON procedures_production.ingrepen (patient_id, date_procedure);

ANALYZE procedures_production.ingrepen;

-- Controle (mag je daarna draaien): het plan hoort "Index Scan ... ingrepen_patient_datum_idx" te tonen.
-- EXPLAIN SELECT 1 FROM procedures_production.ingrepen WHERE patient_id = 'X' AND date_procedure BETWEEN '2026-01-01' AND '2026-01-03';
