// Na het sluiten van een popup: breng de arts naar de volgende stap (tarificatie of "Ingreep opslaan") en laat die even oplichten.
export function naarVolgendeStap() {
  setTimeout(() => {
    const el = document.getElementById("ingreep-opslaan") ?? document.getElementById("naar-tarificatie");
    if (!el) return;
    el.scrollIntoView({ behavior: "smooth", block: "center" });
    const klassen = ["ring-4", "ring-accent/60", "animate-pulse"];
    el.classList.add(...klassen);
    setTimeout(() => el.classList.remove(...klassen), 2500);
  }, 60);
}
