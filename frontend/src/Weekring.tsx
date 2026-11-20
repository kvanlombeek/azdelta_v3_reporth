import { useEffect, useState } from "react";

// Ring met het aandeel van de geplande ingrepen van de getoonde week dat al getarificeerd is,
// met een link naar de ontbrekende rapportages onderaan de pagina.
const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";
const STRAAL = 40;
const OMTREK = 2 * Math.PI * STRAAL;

export const ONTBREKEND_ID = "ontbrekend";
export const TOON_ONTBREKEND = "reporth:toon-ontbrekend";

// Scrolt naar het blok onderaan en laat het openklappen (de arts kan het ingeklapt hebben).
function naarOntbrekend(e: React.MouseEvent) {
  e.preventDefault();
  window.dispatchEvent(new Event(TOON_ONTBREKEND));
  const minder = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  document.getElementById(ONTBREKEND_ID)?.scrollIntoView({ behavior: minder ? "auto" : "smooth", block: "start" });
}

// De ring vult zich bij het laden rustig in (zonder animatie bij `prefers-reduced-motion`); bij 100% staat er een vinkje.
export function Weekring({ gerapporteerd, totaal }: { gerapporteerd: number; totaal: number }) {
  const klaar = totaal > 0 ? gerapporteerd / totaal : 0;
  const volledig = totaal > 0 && gerapporteerd >= totaal;
  const [getoond, setGetoond] = useState(false);
  useEffect(() => { const t = requestAnimationFrame(() => setGetoond(true)); return () => cancelAnimationFrame(t); }, []);
  return (
    <svg viewBox="0 0 104 104" className="h-16 w-16 flex-none" role="img" aria-label={`${gerapporteerd} van ${totaal} ingrepen getarificeerd`}>
      <circle cx="52" cy="52" r={STRAAL} fill="none" stroke="var(--color-border)" strokeWidth="10" />
      <circle
        cx="52" cy="52" r={STRAAL} fill="none" stroke="var(--color-accent)" strokeWidth="10" strokeLinecap="round"
        strokeDasharray={`${getoond ? OMTREK * klaar : 0} ${OMTREK}`} transform="rotate(-90 52 52)"
        className="transition-[stroke-dasharray] duration-700 ease-out motion-reduce:transition-none"
      />
      <circle cx="52" cy="52" r={STRAAL + 5.5} fill="none" stroke="var(--color-primary)" strokeWidth="0.8" opacity="0.25" />
      {volledig ? (
        <path d="M38 53 L48 63 L67 41" fill="none" stroke="var(--color-primary)" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />
      ) : (
        <text x="52" y="60" textAnchor="middle" className="fill-primary text-2xl font-semibold tabular-nums">{Math.round(klaar * 100)}%</text>
      )}
    </svg>
  );
}

// Link naar de ontbrekende rapportages onderaan de pagina.
export function OntbrekendLink({ aantal }: { aantal: number }) {
  if (aantal === 0) return null;
  return (
    <a
      href={`#${ONTBREKEND_ID}`} onClick={naarOntbrekend}
      className={`rounded-sm text-sm font-medium text-primary underline decoration-accent decoration-2 underline-offset-4 ${FOCUS}`}
    >
      Eerdere ontbrekende ingrepen ({aantal}) ↓
    </a>
  );
}
