import { fmtBytes, fmtRelative, roleLabel, type Tone } from "@/lib/format";
import type { ReportEntry, ReportKind } from "@/lib/types";

export const KIND_LABEL: Record<ReportKind, string> = {
  paper: "Paper",
  stage: "Stage report",
  critique: "Critique",
  review: "Review",
  other: "Other",
};

export const KINDS = Object.keys(KIND_LABEL) as ReportKind[];

/** Badge for a report's PDF build; null when there is nothing to say. */
export function buildBadge(r: ReportEntry): { tone: Tone; label: string } | null {
  switch (r.build_status) {
    case "failed":
      return { tone: "bad", label: "Build failed" };
    case "stale":
      return { tone: "warn", label: "PDF out of date" };
    case "missing":
      return { tone: "warn", label: "Not built" };
    default:
      return null;
  }
}

export function reportFacts(r: ReportEntry): string {
  const format = { latex: "LaTeX", pdf: "PDF", markdown: "Markdown" }[r.format];
  return [
    r.stage && r.kind !== "stage" ? `${KIND_LABEL[r.kind]} of ${roleLabel(r.stage).toLowerCase()}` : KIND_LABEL[r.kind],
    r.pages ? `${format}, ${r.pages} ${r.pages === 1 ? "page" : "pages"}` : format,
    fmtBytes(r.size_bytes),
    `updated ${fmtRelative(r.updated_at)}`,
  ].join(" · ");
}

export function byNewest(a: ReportEntry, b: ReportEntry): number {
  return b.updated_at - a.updated_at;
}

const STAGE_ORDER = ["literature-survey", "methodology", "experiment-executor", "paper-writer"];

/** Reports grouped by stage in pipeline order, unassigned ones last. */
export function byStage(reports: ReportEntry[], prefix = ""): { title: string; reports: ReportEntry[] }[] {
  const place = (r: ReportEntry) => (r.stage && STAGE_ORDER.includes(r.stage) ? STAGE_ORDER.indexOf(r.stage) : STAGE_ORDER.length);
  const groups = new Map<number, ReportEntry[]>();
  for (const r of reports) groups.set(place(r), [...(groups.get(place(r)) ?? []), r]);
  return [...groups]
    .sort(([a], [b]) => a - b)
    .map(([index, list]) => ({ title: prefix + (STAGE_ORDER[index] ? roleLabel(STAGE_ORDER[index]) : "Other"), reports: list }));
}

export const reportKey = (r: Pick<ReportEntry, "run" | "path">) => `${r.run}/${r.path}`;

/** Link that opens a report in its project, or in the library when no project owns it. */
export function reportLink(r: ReportEntry): string {
  const q = new URLSearchParams({ report: r.path });
  if (r.session_id) {
    q.set("tab", "reports");
    return `/projects/${r.session_id}?${q}`;
  }
  q.set("run", r.run);
  return `/reports?${q}`;
}
