// Algemene laadindicator: draaiende cirkel met twee pijltjes in de huisstijl.
// `Spinner` is enkel het icoon (ook bruikbaar in een knop); `Laden` voegt tekst toe en is een statusmelding.

export function Spinner({ className = "h-6 w-6" }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={`animate-spin text-accent [animation-duration:1.4s] motion-reduce:animate-none ${className}`} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M20 12a8 8 0 0 0-13.7-5.6" />
      <path d="M6.3 3v3.4h3.4" />
      <path d="M4 12a8 8 0 0 0 13.7 5.6" />
      <path d="M17.7 21v-3.4h-3.4" />
    </svg>
  );
}

export function Laden({ tekst = "Laden…", detail, className = "" }: { tekst?: string; detail?: string; className?: string }) {
  return (
    <div role="status" aria-live="polite" className={`flex flex-col items-center gap-3 ${className}`}>
      <Spinner className="h-14 w-14" />
      <p className="text-sm font-medium text-primary">{tekst}</p>
      {detail && <p className="text-xs text-muted">{detail}</p>}
    </div>
  );
}
