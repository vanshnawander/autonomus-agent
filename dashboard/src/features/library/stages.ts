import { roleLabel } from "@/lib/format";
import type { ArtifactFile, ReportEntry, ReportKind } from "@/lib/types";

/** Work stages in pipeline order; "general" holds what belongs to none. */
export const STAGES = ["literature-survey", "methodology", "experiment-executor", "paper-writer", "general"] as const;
export type StageId = (typeof STAGES)[number];

export const stageLabel = (stage: StageId) => (stage === "general" ? "Project files" : roleLabel(stage));

export interface StageDocument {
  path: string;
  title: string;
  detail: ReportKind | "file";
  updated_at: number;
  report?: ReportEntry;
  file?: ArtifactFile;
}

const READABLE = /\.(pdf|tex|md|csv|json|jsonl|txt|log|yaml|yml|py|sh|toml|bib)$/i;
/** Working files listed per stage; the Files tab has every one. */
const FILE_LIMIT = 60;

/** Reports first, then the files that sit directly in the stage's own folder. */
export function stageDocuments(stage: StageId, reports: ReportEntry[], files: ArtifactFile[]): StageDocument[] {
  const mine = (s: string | null) => (s ?? "general") === stage;
  const written = reports.filter((r) => mine(r.stage));
  const covered = new Set(reports.flatMap((r) => [r.path, r.pdf_path]));
  const own = files.filter((f) => mine(f.stage) && READABLE.test(f.path) && !covered.has(f.path));
  const direct = own.filter((f) => f.path.split("/").length <= (stage === "general" ? 4 : 3) && f.kind !== "critique" && f.kind !== "review");
  return [
    ...written.map((r) => ({ path: r.path, title: r.title, detail: r.kind, updated_at: r.updated_at, report: r })),
    ...direct.slice(0, FILE_LIMIT).map((f) => ({ path: f.path, title: f.path.split("/").pop()!, detail: "file" as const, updated_at: f.updated_at, file: f })),
  ];
}
