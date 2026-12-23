import type { ReactNode } from "react";
import type { Paper } from "@/lib/types";

/** Opens page `n` of the document on screen. */
export type OpenPage = (page: number) => void;
export type RenderText = (text: string) => ReactNode;

const PAGE = String.raw`(?<![\w$])pp?\.?\s?([1-9]\d{0,2})(?![\d%]|\.\d)`;

/** Turn paper ids ("2504.07389 p. 9") and page numbers ("p. 9") in plain text into buttons. */
export function textLinker(papers: Paper[], onPaper: (paper: Paper, page: number | null) => void) {
  const byId = new Map(papers.map((p) => [p.id.toLowerCase(), p]));
  const ids = papers.map((p) => p.id.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).sort((a, b) => b.length - a.length);
  // A pattern that never matches keeps the group numbers when there are no papers.
  const id = String.raw`(?<![\w.])(${ids.join("|") || "(?!)"})(?:v\d+)?(?!\w|\.\d)(?:\s*,?\s*pp?\.?\s?([1-9]\d{0,2})(?![\d%]|\.\d))?`;
  const pattern = new RegExp(`${id}|${PAGE}`, "gi");

  return (current: Paper | null, onPage: OpenPage | null): RenderText =>
    (text) => {
      const out: ReactNode[] = [];
      let last = 0;
      for (const m of text.matchAll(pattern)) {
        const paper = m[1] ? byId.get(m[1].toLowerCase()) : undefined;
        const page = Number(m[2] ?? m[3]) || null;
        const here = !m[1] || paper === current;
        if (here ? !(page && onPage) : !paper) continue;
        out.push(text.slice(last, m.index));
        out.push(
          <button
            key={m.index}
            className="link-button"
            title={here ? `Open page ${page}` : paper!.title}
            onClick={() => (here ? onPage!(page!) : onPaper(paper!, page))}
          >
            {m[0]}
          </button>,
        );
        last = m.index + m[0].length;
      }
      out.push(text.slice(last));
      return out;
    };
}
