import { isNietVanToepassing, type Gekozen, type Zijde } from "./zijden";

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
