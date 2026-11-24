// Kleine inline iconen voor knoppen (geen externe bibliotheek); ze nemen de tekstkleur over.
const basis = { width: 18, height: 18, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true } as const;

export const IcoonOpslaan = () => (
  <svg {...basis}><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z" /><path d="M17 21v-8H7v8M7 3v5h8" /></svg>
);

export const IcoonFormulier = () => (
  <svg {...basis}><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5M9 13h6M9 17h6" /></svg>
);

export const IcoonNotitie = () => (
  <svg {...basis}><path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z" /></svg>
);

export const IcoonVolgende = () => (
  <svg {...basis}><path d="M5 12h14M13 6l6 6-6 6" /></svg>
);

export const IcoonKalender = () => (
  <svg {...basis}><rect x="3" y="4" width="18" height="18" rx="2" /><path d="M16 2v4M8 2v4M3 10h18" /></svg>
);

export const IcoonTabel = () => (
  <svg {...basis}><rect x="3" y="3" width="18" height="18" rx="2" /><path d="M3 9h18M3 15h18M9 3v18" /></svg>
);

export const IcoonZoeken = () => (
  <svg {...basis}><circle cx="11" cy="11" r="7" /><path d="M21 21l-4.3-4.3" /></svg>
);

export const IcoonRapporten = () => (
  <svg {...basis}><path d="M4 20V10M10 20V4M16 20v-7M22 20H2" /></svg>
);

// Externe-link-icoon (pijltje uit een vierkant), klein genoeg voor in een compacte knop.
export const IcoonExtern = () => (
  <svg {...basis} width={12} height={12}><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6M15 3h6v6M10 14L21 3" /></svg>
);

export const KNOP_ACCENT =
  "inline-flex items-center gap-2 rounded-lg bg-accent px-5 py-2.5 text-sm font-semibold text-accent-ink hover:brightness-95 disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:brightness-100 focus:outline-none focus-visible:ring-4 focus-visible:ring-primary/30";

// Sectiestatus: groen vinkje als de sectie in orde is, anders een lege cirkel (zoals de kaarten in de tarificatie).
export const Vinkje = ({ ok, klein }: { ok: boolean; klein?: boolean }) => (
  <span role="img" aria-label={ok ? "In orde" : "Onvolledig"}
    className={`inline-flex flex-none items-center justify-center rounded-full align-middle ${klein ? "h-4 w-4 text-[10px]" : "h-6 w-6 text-sm"} ${ok ? "bg-accent text-accent-ink" : "ring-2 ring-inset ring-line"}`}>
    {ok && "✓"}
  </span>
);

export const IcoonKopieer = () => (
  <svg {...basis} width={14} height={14}><rect x="9" y="9" width="13" height="13" rx="2" /><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" /></svg>
);

export const IcoonVink = () => (
  <svg {...basis} width={14} height={14}><path d="M20 6 9 17l-5-5" /></svg>
);

export const IcoonChat = () => (
  <svg {...basis}><path d="M21 15a2 2 0 0 1-2 2H8l-5 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" /></svg>
);
