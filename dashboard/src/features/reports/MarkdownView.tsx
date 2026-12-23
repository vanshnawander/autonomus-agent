import { createContext, lazy, Suspense, useContext, type ReactNode } from "react";

// A small Markdown renderer for agent-written notes. It builds React elements
// only, so HTML inside a document is shown as text and never executed.

const MathFormula = lazy(() => import("@/components/MathFormula"));

/** Turns plain text into nodes, for example to link paper ids. */
const TextContext = createContext<((text: string) => ReactNode) | null>(null);

function Text({ children }: { children: string }) {
  const render = useContext(TextContext);
  return render ? render(children) : children;
}

function Formula({ tex, block }: { tex: string; block: boolean }) {
  return (
    <Suspense fallback={<code>{tex}</code>}>
      <MathFormula tex={tex} block={block} />
    </Suspense>
  );
}

const INLINE = /(`+)([\s\S]+?)\1|(?<!\\)\$\$([\s\S]+?)\$\$|(?<![\\$\w])\$(?![\s$])([^$\n]*?[^\s$\\])\$(?![\d$])|\*\*([\s\S]+?)\*\*|__([\s\S]+?)__|(?<![\w*])\*([^*\s][^*]*?)\*(?!\w)|!?\[([^\]]*)\]\(([^)\s]+)[^)]*\)|(https?:\/\/[^\s<>)\]]+)/g;

function inline(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(INLINE)) {
    if (m.index > last) out.push(<Text key={`t${last}`}>{text.slice(last, m.index)}</Text>);
    last = m.index + m[0].length;
    const key = m.index;
    if (m[2] !== undefined) out.push(<code key={key}>{m[2].trim()}</code>);
    else if (m[3] !== undefined || m[4] !== undefined) out.push(<Formula key={key} tex={(m[3] ?? m[4]).trim()} block={m[3] !== undefined} />);
    else if (m[5] !== undefined || m[6] !== undefined) out.push(<strong key={key}>{inline(m[5] ?? m[6])}</strong>);
    else if (m[7] !== undefined) out.push(<em key={key}>{inline(m[7])}</em>);
    else {
      const url = m[9] ?? m[10];
      const label = m[8] || url;
      // Relative links point into the workspace, which the browser can't open.
      if (/^https?:\/\//i.test(url) && !m[0].startsWith("!")) {
        out.push(
          <a key={key} href={url} target="_blank" rel="noopener noreferrer">
            {label}
          </a>,
        );
      } else out.push(label);
    }
  }
  if (last < text.length) out.push(<Text key={`t${last}`}>{text.slice(last)}</Text>);
  return out;
}

const HEADING = /^(#{1,6})\s+(.*?)\s*#*$/;
const FENCE = /^\s*(```+|~~~+)/;
const ITEM = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/;
const TABLE_RULE = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/;

function cells(line: string): string[] {
  return line
    .trim()
    .replace(/^\||\|$/g, "")
    .split(/(?<!\\)\|/)
    .map((c) => c.trim().replace(/\\\|/g, "|"));
}

/** List items at one indentation level; deeper lines become nested blocks. */
function list(lines: string[], key: number): ReactNode {
  const first = lines[0].match(ITEM)!;
  const base = first[1].length;
  const items: string[][] = [];
  for (const line of lines) {
    const m = line.match(ITEM);
    if (m && m[1].length <= base) items.push([m[3]]);
    else items[items.length - 1].push(line);
  }
  const Tag = /\d/.test(first[2]) ? "ol" : "ul";
  return (
    <Tag key={key} {...(Tag === "ol" ? { start: Number.parseInt(first[2], 10) } : {})}>
      {items.map(([head, ...rest], i) => {
        const nested = rest.findIndex((l) => ITEM.test(l) || FENCE.test(l));
        const text = [head, ...(nested < 0 ? rest : rest.slice(0, nested)).map((l) => l.trim())].join(" ");
        return (
          <li key={i}>
            {inline(text)}
            {nested >= 0 && blocks(rest.slice(nested))}
          </li>
        );
      })}
    </Tag>
  );
}

function blocks(lines: string[]): ReactNode[] {
  const out: ReactNode[] = [];
  let i = 0;
  const takeWhile = (test: (line: string, index: number) => boolean) => {
    const start = i;
    while (i < lines.length && test(lines[i], i)) i += 1;
    return lines.slice(start, i);
  };
  while (i < lines.length) {
    const line = lines[i];
    const key = i;
    const heading = line.match(HEADING);
    const fence = line.match(FENCE)?.[1];
    if (!line.trim()) i += 1;
    else if (fence) {
      i += 1;
      const body = takeWhile((l) => !l.trim().startsWith(fence));
      i += 1;
      out.push(<pre key={key} tabIndex={0}>{body.join("\n")}</pre>);
    } else if (heading) {
      i += 1;
      const Tag = `h${Math.min(6, heading[1].length + 1)}` as "h2";
      out.push(<Tag key={key}>{inline(heading[2])}</Tag>);
    } else if (RULE.test(line)) {
      i += 1;
      out.push(<hr key={key} />);
    } else if (/^\s*>/.test(line)) {
      const body = takeWhile((l) => /^\s*>/.test(l)).map((l) => l.replace(/^\s*>\s?/, ""));
      out.push(<blockquote key={key}>{blocks(body)}</blockquote>);
    } else if (line.includes("|") && TABLE_RULE.test(lines[i + 1] ?? "")) {
      const [head, , ...rows] = takeWhile((l) => l.includes("|"));
      out.push(
        <div key={key} className="md-table" tabIndex={0} role="group" aria-label="Table">
          <table>
            <thead>
              <tr>
                {cells(head).map((c, n) => (
                  <th key={n}>{inline(c)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, r) => (
                <tr key={r}>
                  {cells(row).map((c, n) => (
                    <td key={n}>{inline(c)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
    } else if (ITEM.test(line)) {
      out.push(list(takeWhile((l, n) => ITEM.test(l) || /^\s+\S/.test(l) || (!l.trim() && /^\s+\S|^\s*([-*+]|\d+[.)])\s/.test(lines[n + 1] ?? ""))), key));
    } else {
      const start = i;
      const body = takeWhile(
        (l, n) => !!l.trim() && (n === start || !(HEADING.test(l) || FENCE.test(l) || ITEM.test(l) || RULE.test(l) || /^\s*>/.test(l))),
      );
      out.push(<p key={key}>{inline(body.join(" "))}</p>);
    }
  }
  return out;
}

export function MarkdownView({ text, renderText = null }: { text: string; renderText?: ((text: string) => ReactNode) | null }) {
  return (
    <TextContext value={renderText}>
      <div className="markdown">
        {blocks(text.replace(/\r\n?/g, "\n").replace(/^---\n[\s\S]*?\n---\n/, "").split("\n"))}
      </div>
    </TextContext>
  );
}
