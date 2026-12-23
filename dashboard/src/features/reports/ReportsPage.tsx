import { useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { Empty, LoadError, PageHeader, SearchField, Segmented, Spinner } from "@/components/ui";
import { roleLabel } from "@/lib/format";
import type { ReportEntry, ReportKind } from "@/lib/types";
import { ReportBrowser } from "./ReportBrowser";
import { byNewest, byStage, KIND_LABEL, KINDS } from "./reportMeta";
import { useAllReports } from "./useReports";

/** Library of every report in every project. Filters and selection live in the URL. */
export function ReportsPage() {
  const reports = useAllReports();
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const kind = (params.get("kind") ?? "all") as ReportKind | "all";
  const run = params.get("run");
  const path = params.get("report");

  const update = (patch: Record<string, string | null>) =>
    setParams(
      (prev) => {
        const out = new URLSearchParams(prev);
        for (const [key, value] of Object.entries(patch)) {
          if (value) out.set(key, value);
          else out.delete(key);
        }
        return out;
      },
      { replace: !("report" in patch) },
    );

  const all = useMemo(() => [...(reports.data ?? [])].sort(byNewest), [reports.data]);
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const matching = all.filter((r) => {
    const text = `${r.title} ${r.run} ${r.path} ${roleLabel(r.stage)} ${KIND_LABEL[r.kind]}`.toLowerCase();
    return words.every((w) => text.includes(w));
  });
  const visible = matching.filter((r) => kind === "all" || r.kind === kind);

  const groups = new Map<string, ReportEntry[]>();
  for (const r of visible) groups.set(r.run, [...(groups.get(r.run) ?? []), r]);

  return (
    <div className="page page-wide">
      <PageHeader title="Reports" description="Every report the agents wrote, compiled to PDF and grouped by project and stage." />
      {reports.error && <LoadError what="reports" error={reports.error} onRetry={reports.refresh} />}
      {reports.loading ? (
        <Spinner label="Loading reports…" />
      ) : all.length === 0 ? (
        !reports.error && (
          <div className="panel">
            <Empty title="No reports yet">Agents write one at the end of every stage. They appear here as soon as they exist.</Empty>
          </div>
        )
      ) : (
        <>
          <div className="toolbar">
            <SearchField label="Search reports" value={query} onChange={(q) => update({ q })} placeholder="Search by title, project or stage" />
            <Segmented
              label="Filter by kind"
              value={kind}
              onChange={(k) => update({ kind: k === "all" ? null : k })}
              options={[
                { value: "all", label: "All", count: matching.length },
                ...KINDS.map((k) => ({ value: k, label: KIND_LABEL[k], count: matching.filter((r) => r.kind === k).length })),
              ]}
            />
          </div>
          {visible.length ? (
            <ReportBrowser
              groups={[...groups].flatMap(([title, list]) => byStage(list, `${title} · `))}
              selected={run && path ? `${run}/${path}` : null}
              onSelect={(r) => update({ run: r?.run ?? null, report: r?.path ?? null })}
              onChanged={reports.refresh}
            />
          ) : (
            <div className="panel">
              <Empty title="No reports match">Change the search text or the kind filter.</Empty>
            </div>
          )}
        </>
      )}
    </div>
  );
}
