import type { ReactNode } from "react";
import { Splitter } from "@/components/Splitter";
import { Chip, Empty } from "@/components/ui";
import { FilePreview } from "@/features/reports/FilesBrowser";
import { ReportReader } from "@/features/reports/ReportReader";
import { buildBadge } from "@/features/reports/reportMeta";
import { fmtRelative } from "@/lib/format";
import type { StageDocument } from "./stages";

const GROUPS: { title: string; kinds: StageDocument["detail"][] }[] = [
  { title: "Report", kinds: ["stage", "paper"] },
  { title: "Critic's review", kinds: ["critique"] },
  { title: "Acceptance review", kinds: ["review"] },
  { title: "Other documents", kinds: ["other"] },
  { title: "Working files", kinds: ["file"] },
];

/** Reports, reviews and working files of one stage next to a reader. */
export function StageDocuments({
  run,
  documents,
  current,
  page,
  header,
  onSelect,
  onChanged,
}: {
  run: string;
  documents: StageDocument[];
  current: StageDocument | null;
  page: number | null;
  /** Shown above the list. */
  header?: ReactNode;
  onSelect: (document: StageDocument | null) => void;
  onChanged: () => void;
}) {
  return (
    <div className={`browser library ${current ? "has-selection" : ""}`}>
      <nav className="browser-list" aria-label="Documents">
        {header}
        {documents.length === 0 && <p className="browser-note">Nothing here yet. Files appear as soon as this stage writes them.</p>}
        {GROUPS.map((g) => {
          const items = documents.filter((d) => g.kinds.includes(d.detail));
          return (
            items.length > 0 && (
              <section key={g.title}>
                <h3>{g.title}</h3>
                <ul>
                  {items.map((d) => {
                    const badge = d.report && buildBadge(d.report);
                    return (
                      <li key={d.path}>
                        <button className="browser-item" aria-current={d.path === current?.path ? "true" : undefined} onClick={() => onSelect(d)}>
                          <strong>{d.title}</strong>
                          <span>Updated {fmtRelative(d.updated_at)}</span>
                          {badge && <Chip tone={badge.tone}>{badge.label}</Chip>}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </section>
            )
          );
        })}
      </nav>
      <Splitter name="list" label="Resize the list" />
      {current?.report ? (
        <ReportReader key={current.path} report={current.report} page={page} onBack={() => onSelect(null)} onChanged={onChanged} />
      ) : current?.file ? (
        <FilePreview key={current.path} run={run} file={current.file} onBack={() => onSelect(null)} />
      ) : (
        <div className="reader">
          <Empty title={documents.length ? "Choose a document" : "Nothing to read in this stage yet"}>
            {documents.length ? "Reports, reviews and working files open here." : "The pipeline on the project's Overview shows where it stands."}
          </Empty>
        </div>
      )}
    </div>
  );
}
