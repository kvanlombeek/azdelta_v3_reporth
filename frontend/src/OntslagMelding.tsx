import { useEffect, useState } from "react";
import { haalOntslagenAantal } from "./api";

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";

// Link onder "+ Spoedpatiënt zoeken" in het dagpaneel: rugopnames van de arts van de getoonde planning die nog een
// ontslagformulier nodig hebben. Niets te tonen (geen rugpatiënten, alles ontslagen, demo of fout): geen link.
export function OntslagMelding({ arts }: { arts: string | null }) {
  const [d, setD] = useState<{ aantal: number; groep: boolean; arts: string | null; oudste_dagen: number | null } | null>(null);
  useEffect(() => {
    // Een trager antwoord voor de vorige arts mag dat van de nieuwe niet overschrijven.
    let geannuleerd = false;
    setD(null);
    haalOntslagenAantal(arts ?? "").then((a) => { if (!geannuleerd) setD(a); }).catch(() => { if (!geannuleerd) setD(null); });
    return () => { geannuleerd = true; };
  }, [arts]);
  if (!d || d.aantal === 0) return null;
  return (
    <div className="text-sm">
      <a href={`/ontslagen?${new URLSearchParams({ arts: d.arts ?? "alle" })}`} className={`rounded-sm font-medium text-primary underline decoration-accent decoration-2 underline-offset-4 ${FOCUS}`}>
        {d.aantal} {d.aantal === 1 ? "ontslagformulier" : "ontslagformulieren"} rug in te vullen
      </a>
      {d.groep && <span className="text-muted"> (hele groep)</span>}
      {d.oudste_dagen !== null && d.oudste_dagen > 0 && <span className="text-muted"> · oudste {d.oudste_dagen} {d.oudste_dagen === 1 ? "dag" : "dagen"} geleden</span>}
    </div>
  );
}
