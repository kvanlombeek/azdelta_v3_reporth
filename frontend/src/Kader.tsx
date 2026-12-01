import { useEffect, useState, type ReactNode } from "react";
import { SessieWaarschuwing } from "./SessieWaarschuwing";
import { IcoonChat, IcoonKalender, IcoonRapporten, IcoonTabel, IcoonZoeken } from "./Icoon";

const LOGO_PATH =
  "M37.207 0C47.0575 0.000138117 52.6689 4.35833 52.6689 12C52.6689 18.5075 48.9081 22.3881 41.3857 23.1045V23.582C44.9679 24.5373 46.3414 26.4479 47.834 29.2539L53.625 40H43.2363L37.7441 29.6123C36.1322 26.5078 34.6392 25.4932 29.9824 25.4932H24.0723V18.7461H37.1465C41.3853 18.7461 43.2959 17.5522 43.2959 13.373C43.2958 9.43285 41.3853 8.05957 37.1465 8.05957H24.0723V0H37.207ZM19.1191 39.998H5.94238V34.7344L0 28.4307H19.1191V39.998ZM19.1191 25.7852H5.94238V20.5166L0 14.2119H19.1191V25.7852ZM19.1191 11.5674H5.94238V6.30273L0 0H19.1191V11.5674Z";

export function Logo({ className }: { className: string }) {
  return (
    <svg role="img" aria-label="Reporth" className={className} viewBox="0 0 80 80">
      <rect width="80" height="80" rx="16" fill="var(--color-accent)" />
      <path transform="translate(13 20)" fill="var(--color-primary)" d={LOGO_PATH} />
    </svg>
  );
}

const FOCUS = "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";

// Eerste aanzet van de menustructuur: losse pagina's bovenaan, de rest gegroepeerd in uitklapmenu's.
type Link = { naam: string; pad: string; icoon?: ReactNode };
const MENU: (Link | { naam: string; icoon: ReactNode; kinderen: Link[] })[] = [
  { naam: "Planning", pad: "/", icoon: <IcoonKalender /> },
  { naam: "Zoek patiënt", pad: "/patienten", icoon: <IcoonZoeken /> },
  { naam: "Ingrepen", pad: "/ingrepen", icoon: <IcoonTabel /> },
  { naam: "Chat", pad: "/chat", icoon: <IcoonChat /> },
  { naam: "Rapporten", icoon: <IcoonRapporten />, kinderen: [{ naam: "Dagoverzicht", pad: "/dagoverzicht" }, { naam: "AI-brieven", pad: "/brieven-overzicht" }, { naam: "Gemarkeerde ingrepen", pad: "/gemarkeerde-ingrepen" }, { naam: "Ontslag rug", pad: "/ontslagen" }] },
];

const isActief = (pad: string) => (pad === "/" ? window.location.pathname === "/" : window.location.pathname.startsWith(pad));
const actiefKlasse = (actief: boolean) => (actief ? "border-b-2 border-primary font-medium text-primary" : "text-muted hover:text-primary");

function Uitklapmenu({ naam, icoon, kinderen }: { naam: string; icoon: ReactNode; kinderen: Link[] }) {
  const [open, setOpen] = useState(false);
  const actief = kinderen.some((k) => isActief(k.pad));
  return (
    <div className="relative" onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setOpen(false)}
      onKeyDown={(e) => e.key === "Escape" && setOpen(false)}>
      <button type="button" aria-expanded={open} aria-haspopup="true" onClick={() => setOpen(!open)}
        className={`flex items-center gap-1.5 py-1 ${actiefKlasse(actief)} ${FOCUS}`}>
        {icoon}{naam}<span aria-hidden="true" className="text-xs">▾</span>
      </button>
      {open && (
        <ul className="absolute left-0 top-full z-10 mt-1 min-w-40 rounded-lg border border-line bg-white p-1 shadow-lg">
          {kinderen.map((k) => (
            <li key={k.pad}>
              <a href={k.pad} aria-current={isActief(k.pad) ? "page" : undefined} className={`block rounded-md px-3 py-2 text-primary hover:bg-surface ${FOCUS}`}>{k.naam}</a>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

const initialen = (naam: string | null) =>
  (naam ?? "").split(/\s+/).filter(Boolean).slice(0, 2).map((d) => d[0].toUpperCase()).join("") || "?";

// Cirkel rechts in de balk met de foto (of initialen) van de gebruiker; klikken opent een menu met afmelden.
function Profielmenu({ naam, demo }: { naam: string | null; demo: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="relative ml-auto" onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setOpen(false)}
      onKeyDown={(e) => e.key === "Escape" && setOpen(false)}>
      <button type="button" aria-expanded={open} aria-haspopup="true" aria-label="Profielmenu" onClick={() => setOpen(!open)}
        className={`flex h-9 w-9 items-center justify-center rounded-full bg-primary text-xs font-semibold text-white hover:opacity-90 ${FOCUS}`}>
        {initialen(naam)}
      </button>
      {open && (
        <div className="absolute right-0 top-full z-10 mt-2 min-w-48 rounded-lg border border-line bg-white p-1 shadow-lg">
          {naam && <p className="truncate px-3 py-2 text-sm text-muted">{naam}</p>}
          <a href="/auth/logout" onClick={() => { try { sessionStorage.removeItem("ingrepen_arts"); } catch { /* geen opslag */ } }} className={`block rounded-md px-3 py-2 text-sm text-primary hover:bg-surface ${FOCUS}`}>{demo ? "Opnieuw beginnen" : "Afmelden"}</a>
        </div>
      )}
    </div>
  );
}

// Alleen voor admins: bekijk de applicatie als de artsen van een andere ortho_group (ziekenhuis). De keuze zit in de sessie.
function Groepskeuze() {
  const [info, setInfo] = useState<{ groepen: string[]; gekozen: string; standaard: string } | null>(null);
  const [fout, setFout] = useState(false);
  useEffect(() => {
    fetch("/api/groepen").then((r) => (r.ok ? r.json() : null)).then((d) => d && setInfo(d)).catch(() => {});
  }, []);
  if (!info) return null;
  const anders = info.gekozen !== info.standaard;
  const wissel = async (groep: string) => {
    setFout(false);
    try {
      const r = await fetch("/api/groep", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ groep }) });
      if (!r.ok) throw new Error();
      window.location.assign("/"); // alle gegevens opnieuw laden voor de nieuwe groep
    } catch {
      setFout(true);
    }
  };
  return (
    <label className="flex items-center gap-2 text-xs text-muted">
      <span className="hidden sm:inline">Groep</span>
      <select value={info.gekozen} onChange={(e) => wissel(e.target.value)} aria-label="Ortho-groep (admin)"
        className={`rounded-lg border bg-white px-2 py-1.5 text-sm text-primary focus:outline-none focus-visible:border-primary focus-visible:ring-1 focus-visible:ring-primary ${anders ? "border-primary font-semibold" : "border-line"}`}>
        {info.groepen.map((g) => <option key={g} value={g}>{g}</option>)}
      </select>
      {fout && <span role="alert" className="text-red-700">Wisselen mislukt</span>}
    </label>
  );
}

export function Kader({ children, breed, kaal }: { children: ReactNode; breed?: boolean; kaal?: boolean }) {
  const [naam, setNaam] = useState<string | null>(null);
  const [demo, setDemo] = useState(false);
  const [admin, setAdmin] = useState(false);
  useEffect(() => {
    if (kaal) return;
    fetch("/auth/me").then((r) => (r.ok ? r.json() : null)).then((u) => { setNaam(u?.name ?? null); setDemo(!!u?.demo); setAdmin(!!u?.admin); }).catch(() => {});
  }, [kaal]);
  // Demo: enkel patiënten kiezen; geen historiek, zoeken of rapporten.
  // Het logboek van de chat is enkel voor admins.
  const menu = demo ? [{ ...MENU[0], naam: "Patiënten" }] : MENU.map((m) => admin && "kinderen" in m && m.naam === "Rapporten" ? { ...m, kinderen: [...m.kinderen, { naam: "Chat-logboek", pad: "/chat-logboek" }] } : m);
  return (
    <>
      {!kaal && !demo && <SessieWaarschuwing />}
      {demo && (
        <p className="bg-accent px-4 py-1.5 text-center text-xs font-medium text-primary">
          Demo met fictieve patiënten. Je ziet enkel wat je zelf in deze sessie bewaart.
        </p>
      )}
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-3 px-4 sm:px-8">
          <a href="/" className={`flex items-center gap-3 rounded-lg ${FOCUS}`}>
            <Logo className="h-8 w-8" />
            <span className="text-lg font-semibold tracking-tight text-primary">Reporth</span>
          </a>
          {!kaal && <nav className="flex flex-1 items-center justify-evenly px-4 text-sm sm:px-10">
            {menu.map((item) =>
              "kinderen" in item ? <Uitklapmenu key={item.naam} naam={item.naam} icoon={item.icoon} kinderen={item.kinderen} /> : (
                <a key={item.pad} href={item.pad} aria-current={isActief(item.pad) ? "page" : undefined} className={`flex items-center gap-1.5 py-1 ${actiefKlasse(isActief(item.pad))} ${FOCUS}`}>
                  {item.icoon}{item.naam}
                </a>
              )
            )}
          </nav>}
          {!kaal && admin && <Groepskeuze />}
          {!kaal && <Profielmenu naam={naam} demo={demo} />}
        </div>
      </header>
      <main className={`mx-auto px-4 py-8 sm:px-8 ${breed ? "max-w-6xl" : "max-w-5xl"}`}>{children}</main>
    </>
  );
}
