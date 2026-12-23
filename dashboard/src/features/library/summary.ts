/** Turns an agent's note about a paper into sections that are easy to read. */

export interface Section {
  title: string;
  text: string;
}

export interface Summary {
  /** The agent's plain-language explanation. */
  plain: string | null;
  main: Section[];
  /** Short facts shown beside the text. */
  facts: Section[];
  more: Section[];
}

type Place = "plain" | "main" | "facts" | "more";

// First match wins. The order is also the reading order.
const PLACES: { match: RegExp; place: Place; title?: string }[] = [
  { match: /^(teaching note|plain|in plain|intuition|tl;?dr)/i, place: "plain" },
  { match: /^(problem|research question|question|motivation)/i, place: "main", title: "The question" },
  { match: /^(method|approach|key idea)/i, place: "main", title: "How it works" },
  { match: /^(main (quantitative )?(findings|results)|findings|results|quantitative)/i, place: "main", title: "What they found" },
  { match: /^limitation/i, place: "main", title: "What to be careful about" },
  { match: /^(models and datasets|datasets?|models|data\b)/i, place: "facts", title: "Tested on" },
  { match: /^baselines?/i, place: "facts", title: "Compared with" },
  { match: /^metrics?/i, place: "facts", title: "Measured by" },
  { match: /^which space/i, place: "facts", title: "Space studied" },
  { match: /^(code|reproducib)/i, place: "facts", title: "Code" },
  { match: /^citation/i, place: "facts", title: "Citation" },
  { match: /^open questions?/i, place: "more", title: "Open questions" },
  { match: /^relation/i, place: "more", title: "How it relates to other papers" },
  { match: /^assumption/i, place: "more", title: "Assumptions" },
  { match: /^ablation/i, place: "more", title: "Which parts matter" },
];

const MATH = /(\$\$[\s\S]+?\$\$|\$(?![\s$])[^$\n]*?[^\s$\\]\$(?!\d)|`[^`]+`)/;

/** Roughly how many characters a formula shows. */
function shownLength(tex: string): number {
  return tex.replace(/\\(mathrm|text|operatorname|mathbf|mathcal|left|right|[,;:! ])/g, "").replace(/\\[a-zA-Z]+/g, "x").replace(/[{}_^\s]/g, "").length;
}

function isLong(tex: string): boolean {
  const length = shownLength(tex);
  return length > 16 || (length > 13 && /=|\\(approx|leq?|geq?|propto|equiv)\b/.test(tex));
}

/** Give long formulas their own line and start a new paragraph at labels such as "Metric:". */
function openUpParagraph(paragraph: string): string {
  const parts = paragraph.replace(/\s*\n\s*/g, " ").split(MATH);
  for (let i = 1; i < parts.length; i += 2) {
    const tex = parts[i].match(/^\$([^$]+)\$$/)?.[1];
    if (!tex || !isLong(tex)) continue;
    // The line break replaces the punctuation after it.
    parts[i + 1] = parts[i + 1].replace(/^[.,;:]\s*/, " ");
    parts[i] = `$$${tex}$$`;
  }
  return parts
    .map((part, i) => (i % 2 ? part : part.replace(/(^|[.;?!)] )([A-Z][A-Za-z' -]{2,30}): (?=\S|$)/g, (_, before: string, label: string) => `${before.trimEnd()}\n\n**${label}:** `)))
    .join("")
    .trim();
}

export function openUp(markdown: string): string {
  let fenced = false;
  return markdown
    .split(/\n\s*\n/)
    .map((block) => {
      const fences = block.match(/^\s*(```|~~~)/gm)?.length ?? 0;
      const plain = !fenced && !fences && !/^\s*([-*+>|#]|\d+[.)]\s)/m.test(block);
      if (fences % 2) fenced = !fenced;
      return plain ? openUpParagraph(block) : block;
    })
    .join("\n\n");
}

/** Null when the note does not follow the usual headings; show it as it is then. */
export function readSummary(note: string): Summary | null {
  const sections: Section[] = [];
  for (const part of note.replace(/\r\n?/g, "\n").split(/^(?=##\s)/m)) {
    const heading = part.match(/^##\s+(?:\d+[.)]\s*)?(.*?)\s*#*\n/);
    if (heading) sections.push({ title: heading[1], text: part.slice(heading[0].length).trim() });
  }
  const summary: Summary = { plain: null, main: [], facts: [], more: [] };
  const taken = new Set<Section>();
  for (const { match, place, title } of PLACES) {
    for (const section of sections) {
      if (taken.has(section) || !section.text || !match.test(section.title)) continue;
      taken.add(section);
      const text = openUp(section.text);
      if (place === "plain") summary.plain = [summary.plain, text].filter(Boolean).join("\n\n");
      else summary[place].push({ title: title ?? section.title, text });
    }
  }
  for (const section of sections) if (!taken.has(section) && section.text) summary.more.push({ ...section, text: openUp(section.text) });
  return summary.main.length >= 2 ? summary : null;
}
