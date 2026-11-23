import type { ReactNode } from "react";

// Kleine markdown-weergave voor de antwoorden van de chat: alinea's, koppen, opsommingen, tabellen, **vet**, `code` en #ingreepnummers (link).
// Geen HTML van het model: alles wordt als React-element gerenderd.

const INLINE = /(\*\*[^*]+\*\*|`[^`]+`|#\d{3,7}\b)/g;

function inline(tekst: string): ReactNode[] {
  return tekst.split(INLINE).map((deel, i) => {
    if (deel.startsWith("**") && deel.endsWith("**") && deel.length > 4) return <strong key={i}>{deel.slice(2, -2)}</strong>;
    if (deel.startsWith("`") && deel.endsWith("`") && deel.length > 2) return <code key={i} className="rounded bg-surface px-1 text-[0.85em]">{deel.slice(1, -1)}</code>;
    if (/^#\d{3,7}$/.test(deel)) {
      return <a key={i} href={`/tarificatie/ingreep/${deel.slice(1)}`} className="font-medium text-primary underline underline-offset-2">{deel}</a>;
    }
    return deel;
  });
}

const rijCellen = (regel: string) => regel.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
const isScheiding = (regel: string) => /^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?$/.test(regel.trim());

export function Markdown({ tekst }: { tekst: string }) {
  const regels = tekst.replace(/\r/g, "").split("\n");
  const blokken: ReactNode[] = [];
  let i = 0;
  while (i < regels.length) {
    const regel = regels[i];
    if (!regel.trim()) { i++; continue; }
    const kop = regel.match(/^(#{1,4})\s+(.*)$/);
    if (kop) {
      blokken.push(<p key={i} className="mt-3 font-semibold text-primary">{inline(kop[2])}</p>);
      i++;
    } else if (regel.trim().startsWith("|") && i + 1 < regels.length && isScheiding(regels[i + 1])) {
      const kopcellen = rijCellen(regel);
      i += 2;
      const rijen: string[][] = [];
      while (i < regels.length && regels[i].trim().startsWith("|")) rijen.push(rijCellen(regels[i++]));
      blokken.push(
        <div key={i} className="my-2 overflow-x-auto">
          <table className="min-w-full border-collapse text-sm">
            <thead><tr>{kopcellen.map((c, k) => <th key={k} className="border-b border-line px-3 py-1.5 text-left font-semibold">{inline(c)}</th>)}</tr></thead>
            <tbody>{rijen.map((r, k) => <tr key={k} className="odd:bg-surface/60">{r.map((c, j) => <td key={j} className="px-3 py-1.5 tabular-nums">{inline(c)}</td>)}</tr>)}</tbody>
          </table>
        </div>
      );
    } else if (/^\s*([-*•]|\d+[.)])\s+/.test(regel)) {
      const geordend = /^\s*\d+[.)]\s+/.test(regel);
      const items: string[] = [];
      while (i < regels.length && /^\s*([-*•]|\d+[.)])\s+/.test(regels[i])) items.push(regels[i++].replace(/^\s*([-*•]|\d+[.)])\s+/, ""));
      const Lijst = geordend ? "ol" : "ul";
      blokken.push(<Lijst key={i} className={`my-2 space-y-1 pl-5 ${geordend ? "list-decimal" : "list-disc"}`}>{items.map((t, k) => <li key={k}>{inline(t)}</li>)}</Lijst>);
    } else {
      const alinea: string[] = [];
      while (i < regels.length && regels[i].trim() && !/^(#{1,4}\s|\s*([-*•]|\d+[.)])\s+)/.test(regels[i]) && !regels[i].trim().startsWith("|")) alinea.push(regels[i++]);
      if (!alinea.length) { alinea.push(regels[i++]); }
      blokken.push(<p key={i} className="my-2">{inline(alinea.join(" "))}</p>);
    }
  }
  return <div className="text-sm leading-relaxed text-primary">{blokken}</div>;
}
