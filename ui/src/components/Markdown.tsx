// Markdown der Modellantworten als React-Elemente (nie innerHTML): Modellausgabe kann kein HTML einschleusen.
// Regeln angelehnt an das Chatmodul der KOMBA-App (chat-markdown.js): Code zuerst beiseite, "*" zwischen Ziffern ist
// keine Kursivschrift, Tabellen auch ohne äußere Striche, Codeblöcke mit Kopierknopf.
import { Fragment, useState, type ReactNode } from "react";

const FENCE = /^\s*(`{3,})([\w+#-]*)/;
const ITEM = /^(\s*)([-*•]|\d{1,3}[.)])\s+(.*)$/;
const RULE_ROW = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|?\s*$/;

function inline(t: string, key = 0): ReactNode[] {
  const out: ReactNode[] = [];
  // Reihenfolge: Code, fett, kursiv, Pfeile aus LaTeX-Resten
  const re = /(`+)([^`][\s\S]*?)\1|\*\*(?=\S)([\s\S]*?\S)\*\*|(^|[^\p{L}\p{N}*\\])\*([^*\s](?:[^*]*[^*\s])?)\*(?![\p{L}\p{N}*])/gu;
  let last = 0, m: RegExpExecArray | null, k = key;
  t = t.replace(/\$\\rightarrow\$|\\rightarrow/g, "→").replace(/\$\\times\$/g, "×");
  while ((m = re.exec(t))) {
    if (m.index > last) out.push(t.slice(last, m.index));
    if (m[2] != null) out.push(<code key={k++}>{m[2]}</code>);
    else if (m[3] != null) out.push(<b key={k++}>{inline(m[3], k * 10)}</b>);
    else { out.push(m[4]); out.push(<i key={k++}>{m[5]}</i>); }
    last = re.lastIndex;
  }
  if (last < t.length) out.push(t.slice(last));
  return out;
}

const cells = (l: string) => l.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, "|"));

function Code(props: { lang: string; text: string }) {
  const [ok, setOk] = useState(false);
  return (
    <div className="md-code">
      <div className="md-code-h"><span>{props.lang || "Text"}</span>
        <button className="mini" onClick={async () => { try { await navigator.clipboard.writeText(props.text); setOk(true); setTimeout(() => setOk(false), 1200); } catch { /* ohne Zwischenablage */ } }}>{ok ? "kopiert" : "kopieren"}</button></div>
      <pre><code>{props.text}</code></pre>
    </div>
  );
}

export function Markdown(props: { text: string }) {
  const lines = String(props.text ?? "").replace(/\r/g, "").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0, k = 0;
  while (i < lines.length) {
    const l = lines[i];
    const f = FENCE.exec(l);
    if (f) {
      const body: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith(f[1])) body.push(lines[i++]);
      i++;
      blocks.push(<Code key={k++} lang={f[2]} text={body.join("\n")} />);
      continue;
    }
    if (!l.trim()) { i++; continue; }
    const h = /^(#{1,6})\s+([\s\S]*)$/.exec(l);
    if (h) { blocks.push(<div key={k++} className={`md-h md-h${Math.min(3, h[1].length)}`}>{inline(h[2])}</div>); i++; continue; }
    if (l.includes("|") && i + 1 < lines.length && RULE_ROW.test(lines[i + 1])) {
      const head = cells(l);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].includes("|") && lines[i].trim()) rows.push(cells(lines[i++]));
      blocks.push(<table key={k++} className="md-table"><thead><tr>{head.map((c, j) => <th key={j}>{inline(c)}</th>)}</tr></thead>
        <tbody>{rows.map((r, a) => <tr key={a}>{r.map((c, j) => <td key={j}>{inline(c)}</td>)}</tr>)}</tbody></table>);
      continue;
    }
    if (ITEM.test(l)) {
      const ordered = /^\s*\d/.test(l);
      const first = ordered ? parseInt(l.trim(), 10) || 1 : 1;
      const items: string[] = [];
      while (i < lines.length) {
        if (ITEM.test(lines[i])) { items.push(ITEM.exec(lines[i++])![3]); continue; }
        // Leerzeilen zwischen Punkten gehören zur selben Liste ("1. …", Leerzeile, "2. …")
        let j = i;
        while (j < lines.length && !lines[j].trim()) j++;
        if (j > i && j < lines.length && ITEM.test(lines[j]) && /^\s*\d/.test(lines[j]) === ordered) { i = j; continue; }
        break;
      }
      blocks.push(ordered ? <ol key={k++} className="md-list" start={first}>{items.map((it, j) => <li key={j}>{inline(it)}</li>)}</ol>
        : <ul key={k++} className="md-list">{items.map((it, j) => <li key={j}>{inline(it)}</li>)}</ul>);
      continue;
    }
    const para: string[] = [];
    while (i < lines.length && lines[i].trim() && !FENCE.test(lines[i]) && !/^#{1,6}\s/.test(lines[i]) && !ITEM.test(lines[i])) para.push(lines[i++]);
    if (!para.length) para.push(lines[i++]);  // Sicherung: jede Runde verbraucht mindestens eine Zeile
    blocks.push(<p key={k++}>{para.map((p, j) => <Fragment key={j}>{j > 0 && <br />}{inline(p)}</Fragment>)}</p>);
  }
  return <div className="md">{blocks}</div>;
}
