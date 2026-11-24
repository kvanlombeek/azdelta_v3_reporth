import { STRALEN, isNietVanToepassing, type Gekozen, type Zijde } from "./zijden";

// Afgekort, zodat de keuzelijst smal blijft; de volledige naam staat in de tooltip en voor schermlezers.
const ZIJDEN: [Zijde, string, string][] = [["Links", "L", "Links"], ["Rechts", "R", "Rechts"], ["Geen", "n.v.t.", "Niet van toepassing"]];

// Kleine keuzelijst links van de procedurenaam: Links, Rechts of n.v.t. `bezet`: de zijden die een andere rij van dezelfde procedure al heeft.
// Bij "niet van toepassing" bovenaan is er niets te kiezen.
export function Zijdeselect({ g, kop, bezet, toonFout, onChange }: {
  g: Gekozen; kop: string; bezet: Zijde[]; toonFout: boolean; onChange: (g: Gekozen) => void;
}) {
  if (isNietVanToepassing(kop)) return null;
  const fout = toonFout && !g.zijde;
  return (
    <select
      value={g.zijde ?? ""} onChange={(e) => onChange({ ...g, zijde: (e.target.value || null) as Zijde | null })}
      aria-label={`Zijde van ${g.procedure.procedure_name}`} aria-invalid={fout} title={ZIJDEN.find(([z]) => z === g.zijde)?.[2] ?? "Kies links (L), rechts (R) of niet van toepassing"}
      className={`w-[4.75rem] flex-none rounded-md border bg-white px-2 py-1.5 text-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 ${fout ? "border-red-500 text-red-600" : "border-line"}`}
    >
      <option value="" disabled>Zijde</option>
      {ZIJDEN.map(([z, label, volledig]) => <option key={z} value={z} title={volledig} disabled={bezet.includes(z)}>{label}</option>)}
    </select>
  );
}

// Straalkeuze naast de zijde, enkel bij procedures waar de tarificatie per straal rekent (knipmesvinger, hamerteen/klauwteen):
// elke gekozen straal geeft de hoofdcode één keer. Zonder straal rekent de hoofdcode één keer per zijde.
export function Straalkeuze({ g, toonFout, onChange }: { g: Gekozen; toonFout: boolean; onChange: (g: Gekozen) => void }) {
  if (!g.procedure.straalkeuze) return null;
  const wissel = (n: number) => onChange({ ...g, stralen: g.stralen.includes(n) ? g.stralen.filter((s) => s !== n) : [...g.stralen, n].sort() });
  const fout = toonFout && g.stralen.length === 0;
  return (
    <div role="group" aria-invalid={fout} aria-label={`Stralen van ${g.procedure.procedure_name}`} className="flex flex-none items-center gap-1" title="Op welke stralen (vinger of teen) gebeurde de ingreep? Elke straal wordt apart aangerekend.">
      <span className={`text-xs ${fout ? "text-red-600" : "text-muted"}`}>Straal<span className="text-red-600" aria-label="verplicht"> *</span></span>
      {STRALEN.map((n) => {
        const aan = g.stralen.includes(n);
        return (
          <button key={n} type="button" aria-pressed={aan} onClick={() => wissel(n)}
            className={`h-7 w-7 rounded-md text-xs font-medium ring-1 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 ${aan ? "bg-primary text-white ring-primary" : fout ? "bg-white text-red-600 ring-red-500" : "bg-white text-muted ring-line hover:bg-surface hover:text-primary"}`}>{n}</button>
        );
      })}
    </div>
  );
}
