import { useState } from "react";
import { Icon } from "@/components/Icon";
import { ActionMessage, Chip, Notice, Segmented } from "@/components/ui";
import { useAction } from "@/hooks/useAction";
import { apiClient, reportFileUrl } from "@/lib/api";
import type { ReportEntry } from "@/lib/types";
import { PdfFrame } from "./PdfFrame";
import { buildBadge, reportFacts } from "./reportMeta";
import { TextFileView } from "./TextFileView";

function BuildNotice({ report }: { report: ReportEntry }) {
  if (report.build_status === "failed") {
    return (
      <Notice tone="bad" title={report.pdf_path ? "The latest build failed; this is the last PDF that worked" : "The PDF build failed"}>
        {report.build_error && (
          <details className="build-log">
            <summary>Show the LaTeX log</summary>
            <pre>{report.build_error}</pre>
          </details>
        )}
      </Notice>
    );
  }
  if (report.build_status === "stale") {
    return <Notice tone="warn" title="The source changed after this PDF was built">Rebuild to see the current text.</Notice>;
  }
  if (report.build_status === "missing") {
    return <Notice tone="warn" title="This report has no PDF yet">Build it, or read the source below.</Notice>;
  }
  return null;
}

/** Reads one report: PDF or rendered Markdown, its source, and rebuild. */
export function ReportReader({
  report,
  page,
  onBack,
  onChanged,
}: {
  report: ReportEntry;
  /** PDF page to open at. */
  page?: number | null;
  onBack: () => void;
  onChanged: () => void;
}) {
  const [view, setView] = useState<"read" | "source">("read");
  // Bumped after a rebuild so the viewer reloads the new PDF.
  const [version, setVersion] = useState(report.updated_at);
  const { busy, message, run } = useAction();

  const readable = report.format === "markdown" ? report.path : report.pdf_path;
  const showSource = view === "source" || !readable;
  const shown = showSource ? report.path : readable;
  const url = reportFileUrl(report.run, shown, version);
  const badge = buildBadge(report);

  const rebuild = async () => {
    await run("build", async () => {
      const result = await apiClient.compileReport(report.run, report.path);
      if (result.build_status === "failed") throw new Error("The build failed. The log is below.");
    }, "PDF built.");
    setVersion(Date.now());
    onChanged();
  };

  return (
    <article className="reader" aria-label={report.title}>
      <header className="reader-head">
        <button className="btn btn-sm btn-ghost reader-back" onClick={onBack}>
          <Icon name="back" /> All reports
        </button>
        <div className="reader-title">
          <h2>{report.title}</h2>
          <p>
            {reportFacts(report)} {badge && <Chip tone={badge.tone}>{badge.label}</Chip>}
          </p>
        </div>
        <div className="reader-actions">
          {report.format !== "pdf" && readable && (
            <Segmented
              label="View"
              value={view}
              onChange={setView}
              options={[
                { value: "read", label: "Read" },
                { value: "source", label: "Source" },
              ]}
            />
          )}
          {report.format === "latex" && (
            <button className="btn btn-sm" onClick={rebuild} disabled={!!busy}>
              <Icon name="retry" /> {busy ? "Building…" : report.pdf_path ? "Rebuild" : "Build PDF"}
            </button>
          )}
          <a className="btn btn-sm" href={url} target="_blank" rel="noopener">
            <Icon name="external" /> Open
          </a>
          <a className="btn btn-sm" href={url} download={`${report.run}-${shown.split("/").pop()}`}>
            <Icon name="download" /> Download
          </a>
        </div>
      </header>
      <ActionMessage message={message} />
      <BuildNotice report={report} />
      <div className="reader-body">
        {!showSource && report.format !== "markdown" ? (
          <PdfFrame key={version} url={url} title={report.title} page={page} />
        ) : (
          <TextFileView run={report.run} path={shown} version={version} source={view === "source"} />
        )}
      </div>
    </article>
  );
}
