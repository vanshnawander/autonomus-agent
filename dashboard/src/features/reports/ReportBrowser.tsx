import { useMemo, useState } from "react";
import { Splitter } from "@/components/Splitter";
import { Chip } from "@/components/ui";
import { textLinker } from "@/features/reading/linkText";
import { ReadingFrame } from "@/features/reading/ReadingFrame";
import { fmtRelative } from "@/lib/format";
import type { ReportEntry } from "@/lib/types";
import { ReportReader } from "./ReportReader";
import { buildBadge, KIND_LABEL, reportKey } from "./reportMeta";

/** Report list next to a large reader. On phones the two take turns. */
export function ReportBrowser({
  groups,
  selected,
  onSelect,
  onChanged,
}: {
  groups: { title: string | null; reports: ReportEntry[] }[];
  /** Key of the report in the URL; the first report is previewed when absent. */
  selected: string | null;
  onSelect: (report: ReportEntry | null) => void;
  onChanged: () => void;
}) {
  const all = groups.flatMap((g) => g.reports);
  const chosen = all.find((r) => reportKey(r) === selected);
  const current = chosen ?? all[0];
  const key = reportKey(current);
  const [target, setTarget] = useState<{ key: string; page: number } | null>(null);
  const linker = useMemo(() => textLinker([], () => undefined), []);
  return (
    <ReadingFrame run={current.run} item={`file:${current.path}`} renderText={linker(null, current.pdf_path ? (page) => setTarget({ key, page }) : null)}>
    <div className={`browser ${chosen ? "has-selection" : ""}`}>
      <nav className="browser-list" aria-label="Reports">
        {groups.map((g) => (
          <section key={g.title ?? "all"}>
            {g.title && (
              <h3>
                {g.title} <span>{g.reports.length}</span>
              </h3>
            )}
            <ul>
              {g.reports.map((r) => {
                const badge = buildBadge(r);
                return (
                  <li key={reportKey(r)}>
                    <button className="browser-item" aria-current={r === current ? "true" : undefined} onClick={() => onSelect(r)}>
                      <strong>{r.title}</strong>
                      <span>
                        {KIND_LABEL[r.kind]} · {fmtRelative(r.updated_at)}
                      </span>
                      {badge && <Chip tone={badge.tone}>{badge.label}</Chip>}
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
      </nav>
      <Splitter name="list" label="Resize the list" />
      <ReportReader
        key={key}
        report={current}
        page={target?.key === key ? target.page : null}
        onBack={() => onSelect(null)}
        onChanged={onChanged}
      />
    </div>
    </ReadingFrame>
  );
}
