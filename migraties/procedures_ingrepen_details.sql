-- Detailformulier en snelle notitie per procedure van een ingreep (per procedure en zijde), voor de popups "Details" en "Snelle notitie" in de tarificatie.
-- Additief: drie nullable kolommen, dus Retool en de bestaande v3-code merken er niets van. Eerst dit draaien, dan pas deployen.
-- Terugdraaien kan zonder gevolg voor de oude code: de kolommen mogen blijven staan.
--
-- Eén rij van `procedures_ingrepen_autoid` = één (procedure, zijde[, straal]). Bij een oude ingreep met stralen staan dezelfde details op alle rijen van die zijde.
-- Het eerste formulier (de hoofdprocedure) blijft tot de go-live ook in `ingrepen.details` / `ingrepen.detailformulier` staan.

SELECT column_name, data_type FROM information_schema.columns
WHERE table_schema = 'procedures_production' AND table_name = 'procedures_ingrepen_autoid' ORDER BY ordinal_position;   -- vooraf: bestaan de nieuwe kolommen nog niet?

BEGIN;
ALTER TABLE procedures_production.procedures_ingrepen_autoid ADD COLUMN IF NOT EXISTS detailformulier text;   -- bv. _3HeupTHP
ALTER TABLE procedures_production.procedures_ingrepen_autoid ADD COLUMN IF NOT EXISTS details jsonb;          -- plat object, sleutels zoals in ingrepen.details
ALTER TABLE procedures_production.procedures_ingrepen_autoid ADD COLUMN IF NOT EXISTS notitie text;           -- snelle notitie van de arts (vrije tekst)
COMMIT;

SELECT column_name, data_type FROM information_schema.columns
WHERE table_schema = 'procedures_production' AND table_name = 'procedures_ingrepen_autoid'
  AND column_name IN ('detailformulier', 'details', 'notitie');   -- verwacht: 3 rijen

-- Terugdraaien (enkel als echt nodig; de oude code werkt ook mét de kolommen):
-- ALTER TABLE procedures_production.procedures_ingrepen_autoid DROP COLUMN detailformulier, DROP COLUMN details, DROP COLUMN notitie;
