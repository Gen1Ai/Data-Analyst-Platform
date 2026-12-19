"use client";
// Minimal markdown renderer (headings, lists, code, tables, inline code/bold/links).
// Avoids a heavy dep; sufficient for agent responses.
import * as React from "react";

function inline(text: string, key: number): React.ReactNode {
  const parts: React.ReactNode[] = [];
  const re = /(`[^`]+`)|(\*\*[^*]+\*\*)|(\[([^\]]+)\]\(([^)]+)\))|(\*[^*]+\*)/g;
  let last = 0, m: RegExpExecArray | null, i = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) parts.push(text.slice(last, m.index));
    if (m[1]) parts.push(<code key={`${key}-${i++}`}>{m[1].slice(1, -1)}</code>);
    else if (m[2]) parts.push(<strong key={`${key}-${i++}`}>{m[2].slice(2, -2)}</strong>);
    else if (m[3]) parts.push(<a key={`${key}-${i++}`} href={m[5]} target="_blank" rel="noreferrer">{m[4]}</a>);
    else if (m[6]) parts.push(<em key={`${key}-${i++}`}>{m[6].slice(1, -1)}</em>);
    last = m.index + m[0].length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return parts;
}

export default function Markdown({ text }: { text: string }) {
  const lines = (text || "").split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0, k = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (line.startsWith("# ")) blocks.push(<h1 key={k++}>{inline(line.slice(2), k)}</h1>);
    else if (line.startsWith("## ")) blocks.push(<h2 key={k++}>{inline(line.slice(3), k)}</h2>);
    else if (line.startsWith("### ")) blocks.push(<h3 key={k++}>{inline(line.slice(4), k)}</h3>);
    else if (line.startsWith("```")) {
      const buf: string[] = [];
      i++;
      while (i < lines.length && !lines[i].startsWith("```")) buf.push(lines[i++]);
      i++;
      blocks.push(<pre key={k++}><code>{buf.join("\n")}</code></pre>);
    }
    else if (line.trim().startsWith("|") && lines[i + 1]?.trim().startsWith("|") && /^[\s|:-]+$/.test(lines[i + 1] || "")) {
      const header = line.split("|").map((c) => c.trim()).filter(Boolean);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        rows.push(lines[i].split("|").map((c) => c.trim()).filter((_, idx, arr) => !(arr.length === 1 && !idx)));
        i++;
      }
      blocks.push(
        <table key={k++}>
          <thead><tr>{header.map((h, j) => <th key={j}>{h}</th>)}</tr></thead>
          <tbody>{rows.map((r, ri) => <tr key={ri}>{r.map((c, ci) => <td key={ci}>{c}</td>)}</tr>)}</tbody>
        </table>
      );
    }
    else if (/^[-*] /.test(line.trim())) {
      const items: string[] = [];
      while (i < lines.length && /^[-*] /.test(lines[i].trim())) items.push(lines[i++].trim().slice(2));
      blocks.push(<ul key={k++}>{items.map((it, j) => <li key={j}>{inline(it, j)}</li>)}</ul>);
    }
    else if (/^\d+\. /.test(line.trim())) {
      const items: string[] = [];
      while (i < lines.length && /^\d+\. /.test(lines[i].trim())) items.push(lines[i++].trim().replace(/^\d+\. /, ""));
      blocks.push(<ol key={k++}>{items.map((it, j) => <li key={j}>{inline(it, j)}</li>)}</ol>);
    }
    else if (line.trim()) blocks.push(<p key={k++}>{inline(line, k)}</p>);
    i++;
  }
  return <div className="md-body text-sm leading-relaxed">{blocks}</div>;
}
