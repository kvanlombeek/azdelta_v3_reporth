# Knie-artroscopie: waarden in niet-actieve velden (analyse 24 nov 2026)

**Aanleiding.** In het v3-formulier bleven velden grijs maar met een waarde staan nadat de arts "Geen reconstructie" (ACL) of ALL "neen" koos. Oorzaak: enkel de "Anders"-tekstvelden hadden een `bij`-regel die wist.

**Frontend (opgelost 24 nov 2026).** `wijzigHandmatig`/`zonderNietActief` in `frontend/src/formulieren/engine.ts` en `wijzig` in `formulieren/generiek.ts` wissen velden die door een keuze niet-actief worden, in alle formulieren. Bij opslaan filterde `naarDetails` ze al weg.

**Gegevens** (read-only query op `procedures_production.ingrepen`, `detailformulier = '_3KnieArtro'`, details niet leeg; 1095 ingrepen):
- 118 ingrepen hebben een waarde in een veld dat bij de gekozen reconstructie niet actief is:
  - 14 met greffe/fixatie/tunnel zonder ACL-reconstructie (`CD_ACL_RECON` ≠ `239426007`)
  - 106 met ALL-type of ALL-fixatie zonder ALL "ja" (`CD_ALL_RECON` ≠ `1`)
  - (overlap tussen beide groepen)
- Bij 109 van de 118 bestaat een rij in `aibrieven_ingrepen`.
- Alle 118 dateren van vóór 27 okt 2026 (meest recent: ingreep 16884, 26 okt): Retool-tijdperk, `imported` is overal leeg. Geen aanwijzing voor gevallen sinds het v3-formulier.
- De lijst staat in `knie_artro_niet_actieve_velden.csv` (ingreep, datum, welke groep, brief ja/nee).

**Niet onderzocht.** Of de verkeerde waarden daadwerkelijk in de tekst van die 109 brieven staan (dat vraagt de bewaarde prompt of een vergelijking met de brieftekst). Bestaande data is bewust niet aangepast.
