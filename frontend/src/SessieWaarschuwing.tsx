import { useEffect, useRef, useState } from "react";

// Afmelden na 20 min zonder activiteit (de server dwingt dat zelf ook af, zie SESSIE_INACTIEF_SECONDEN).
// Twee minuten vooraf verschijnt een popup, zodat het nooit midden in een ingreep onverwacht gebeurt.
const INACTIEF_MS = 20 * 60 * 1000;
const WAARSCHUWING_MS = 2 * 60 * 1000;
const VERLENG_NA_MS = 60 * 1000; // hoogstens eens per minuut de server op de hoogte brengen
const SLEUTEL = "reporth_activiteit"; // gedeeld tussen tabbladen: activiteit in het ene tabblad telt voor alle

const lees = (): number => {
  try { return Number(localStorage.getItem(SLEUTEL)) || 0; } catch { return 0; }
};
const schrijf = (t: number) => {
  try { localStorage.setItem(SLEUTEL, String(t)); } catch { /* geen opslag: enkel dit tabblad */ }
};

// Na een automatische afmelding gaat de arts naar de website; de vlag overleeft de ronde langs Microsoft (zelfde tabblad).
const AUTO_VLAG = "reporth_auto_afgemeld";
export const NA_AFMELDEN_URL = "https://www.reporth.be";
export const wasAutoAfgemeld = (): boolean => {
  try { return sessionStorage.getItem(AUTO_VLAG) === "1"; } catch { return false; }
};
export const wisAutoAfgemeld = () => {
  try { sessionStorage.removeItem(AUTO_VLAG); } catch { /* geen opslag */ }
};
const autoAfmelden = () => {
  try { sessionStorage.setItem(AUTO_VLAG, "1"); } catch { /* geen opslag: dan blijft de gewone afgemeld-pagina */ }
  window.location.assign("/auth/logout");
};

export function SessieWaarschuwing() {
  const laatste = useRef(Date.now());
  const verzonden = useRef(Date.now());
  const [resterend, setResterend] = useState<number | null>(null); // seconden; null = geen popup
  const popup = useRef(false);

  const verleng = async () => {
    verzonden.current = Date.now();
    try {
      const r = await fetch("/auth/verleng", { method: "POST" });
      if (r.status === 401) autoAfmelden();
    } catch { /* geen verbinding: de volgende poging volgt vanzelf */ }
  };

  useEffect(() => {
    const activiteit = () => {
      if (popup.current) return; // met de popup open telt alleen de knop
      const nu = Date.now();
      laatste.current = nu;
      if (nu - lees() > 5000) schrijf(nu);
      if (nu - verzonden.current > VERLENG_NA_MS) void verleng();
    };
    schrijf(laatste.current);
    const events = ["mousemove", "keydown", "click", "scroll", "touchstart"] as const;
    events.forEach((e) => window.addEventListener(e, activiteit, { passive: true }));
    const tik = window.setInterval(() => {
      const idle = Date.now() - Math.max(laatste.current, lees());
      if (idle >= INACTIEF_MS) {
        autoAfmelden();
      } else if (idle >= INACTIEF_MS - WAARSCHUWING_MS) {
        popup.current = true;
        setResterend(Math.ceil((INACTIEF_MS - idle) / 1000));
      } else if (popup.current) { // een ander tabblad bleef actief
        popup.current = false;
        setResterend(null);
      }
    }, 1000);
    return () => {
      events.forEach((e) => window.removeEventListener(e, activiteit));
      window.clearInterval(tik);
    };
  }, []);

  if (resterend === null) return null;
  const blijf = () => {
    laatste.current = Date.now();
    schrijf(laatste.current);
    popup.current = false;
    setResterend(null);
    void verleng();
  };
  const min = Math.floor(resterend / 60);
  const sec = String(resterend % 60).padStart(2, "0");
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4" role="alertdialog" aria-modal="true" aria-labelledby="sessie-titel">
      <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
        <h2 id="sessie-titel" className="text-lg font-semibold text-primary">Je wordt bijna afgemeld</h2>
        <p className="mt-2 text-sm text-muted">
          Wegens inactiviteit word je over <span className="font-semibold text-primary">{min}:{sec}</span> afgemeld.
          Niet-bewaarde wijzigingen gaan dan verloren.
        </p>
        <button type="button" autoFocus onClick={blijf}
          className="mt-5 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white hover:opacity-90 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40">
          Aangemeld blijven
        </button>
      </div>
    </div>
  );
}
