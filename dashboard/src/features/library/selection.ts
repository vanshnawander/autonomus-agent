import type { Idea, Library, Paper, Reading, ReadingTier } from "@/lib/types";

export type PaperView = "summary" | "explained" | "pdf" | "split" | "claims";
const VIEWS: PaperView[] = ["summary", "explained", "pdf", "split", "claims"];

/** What is open, read from the URL so every view can be linked. */
export interface Selection {
  /** An idea's rank, "notes" for the rest of the portfolio, or null for the paper list. */
  idea: number | "notes" | null;
  paper: Paper | null;
  view: PaperView;
  page: number | null;
}

export function readSelection(params: URLSearchParams, library: Library): Selection {
  const view = params.get("view") as PaperView;
  const page = Number(params.get("page"));
  const wanted = params.get("idea");
  const known = library.ideas.find((i) => String(i.rank) === wanted)?.rank;
  return {
    idea: params.get("list") === "papers" || !library.ideas.length ? null : wanted === "notes" ? "notes" : (known ?? library.ideas[0].rank),
    paper: library.papers.find((p) => p.id === params.get("paper")) ?? null,
    view: VIEWS.includes(view) ? view : "summary",
    page: Number.isInteger(page) && page > 0 ? page : null,
  };
}

export function toParams(selection: Selection): Record<string, string> {
  const { idea, paper, view, page } = selection;
  return {
    ...(idea === null ? { list: "papers" } : { idea: String(idea) }),
    ...(paper && { paper: paper.id }),
    ...(paper && view !== "summary" && { view }),
    ...(paper && page && { page: String(page) }),
  };
}

export const TIER_LABEL: Record<ReadingTier, string> = {
  core: "Read first",
  cited: "Then: cited in the idea's chapter",
  background: "Background: related by topic wording",
};

export function readingGroups(idea: Idea): { tier: ReadingTier; items: Reading[] }[] {
  return (["core", "cited", "background"] as const)
    .map((tier) => ({ tier, items: idea.reading.filter((r) => r.tier === tier) }))
    .filter((g) => g.items.length > 0);
}

export function byline(paper: Paper): string {
  const [first, ...others] = paper.authors;
  const authors = !first ? "" : others.length > 1 ? `${first} and ${others.length} others` : [first, ...others].join(" and ");
  return [authors, paper.year].filter(Boolean).join(" · ");
}
