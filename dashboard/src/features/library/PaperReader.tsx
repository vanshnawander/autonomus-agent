import { useState } from "react";
import { Icon } from "@/components/Icon";
import { Splitter } from "@/components/Splitter";
import { Chip, Empty, LoadError, Segmented, Spinner } from "@/components/ui";
import type { RenderText } from "@/features/reading/linkText";
import { PdfFrame } from "@/features/reports/PdfFrame";
import { useAsync } from "@/hooks/useAsync";
import { apiClient, paperPdfUrl } from "@/lib/api";
import type { Paper, PaperDetail, Reading } from "@/lib/types";
import { ExplainView } from "./ExplainView";
import { byline, type PaperView } from "./selection";
import { SummaryView } from "./SummaryView";

function Claims({ detail, onPage }: { detail: PaperDetail; onPage: (page: number) => void }) {
  if (!detail.claims.length) return <Empty title="No claims were extracted from this paper" />;
  return (
    <div className="text-view" tabIndex={0} role="document" aria-label="Claims">
      <p className="text-view-note">Extracted by agents. A quote being in the paper doesn't prove the claim, so check the page before you rely on one.</p>
      <ul className="claims">
        {detail.claims.map((c, i) => (
          <li key={i}>
            <p>{c.text}</p>
            {c.quote && <blockquote>{c.quote}</blockquote>}
            {c.caveat && <p className="muted">Caveat: {c.caveat}</p>}
            <div className="claim-source">
              {c.page && detail.paper.has_pdf ? (
                <button className="btn btn-sm" onClick={() => onPage(c.page!)}>
                  Open page {c.page}
                </button>
              ) : (
                c.page && <span className="muted">Page {c.page}</span>
              )}
              {c.location && <span className="muted">{c.location}</span>}
              {c.confidence && <Chip>{c.confidence} confidence</Chip>}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** One paper: summary, step-by-step explanation, the PDF, text and PDF side by side, and the extracted claims. */
export function PaperReader({
  run,
  paper,
  reading,
  view,
  page,
  read,
  busy,
  previous,
  next,
  onView,
  onPaper,
  onRead,
  onBack,
  renderText,
}: {
  run: string;
  paper: Paper;
  /** Its place in the open idea's reading list. */
  reading: Reading | null;
  view: PaperView;
  page: number | null;
  read: boolean;
  busy: boolean;
  previous: Paper | null;
  next: Paper | null;
  onView: (view: PaperView, page?: number | null) => void;
  onPaper: (paper: Paper) => void;
  onRead: (read: boolean) => void;
  onBack: () => void;
  renderText: RenderText;
}) {
  const detail = useAsync(() => apiClient.paper(run, paper.id), `paper:${run}/${paper.id}`);
  const [beside, setBeside] = useState<"summary" | "explained">("summary");
  const shown = !paper.has_pdf && (view === "pdf" || view === "split") ? "summary" : view;
  const url = paperPdfUrl(run, paper.id);
  const pdf = <PdfFrame url={url} title={paper.title} page={page} />;

  const body = () => {
    if (shown === "pdf") return pdf;
    if (detail.error) return <LoadError what="this paper" error={detail.error} onRetry={detail.refresh} />;
    if (!detail.data) return <Spinner label="Loading paper…" />;
    if (shown === "claims") return <Claims detail={detail.data} onPage={(p) => onView("pdf", p)} />;
    const explained = <ExplainView run={run} paper={paper.id} renderText={renderText} />;
    if (shown === "explained") return explained;
    if (shown === "summary") return <SummaryView run={run} detail={detail.data} renderText={renderText} onExplain={() => onView("explained")} onPage={(p) => onView("split", p)} />;
    return (
      <div className="paper-split">
        <div className="paper-text">
          <div className="paper-text-bar">
            <Segmented
              label="Text beside the paper"
              value={beside}
              onChange={setBeside}
              options={[
                { value: "summary", label: "Summary" },
                { value: "explained", label: "Explained" },
              ]}
            />
          </div>
          {beside === "explained" ? explained : <SummaryView run={run} detail={detail.data} renderText={renderText} />}
        </div>
        <Splitter name="paper" label="Resize the text and the paper" />
        {pdf}
      </div>
    );
  };

  return (
    <article className="reader" aria-label={paper.title}>
      <header className="reader-head">
        <button className="btn btn-sm btn-ghost reader-back" onClick={onBack}>
          <Icon name="back" /> Back
        </button>
        <div className="reader-title">
          <h2>{paper.title}</h2>
          <p>{[byline(paper), paper.venue].filter(Boolean).join(" · ")}</p>
          {reading?.why && (
            <p className="paper-why">
              <strong>Why read it:</strong> {reading.why}
            </p>
          )}
        </div>
        <div className="reader-actions">
          <button className="btn btn-sm" disabled={!previous} onClick={() => previous && onPaper(previous)}>
            <Icon name="back" /> Previous
          </button>
          <button className="btn btn-sm" disabled={!next} onClick={() => next && onPaper(next)}>
            Next <Icon name="chevron" />
          </button>
          <button className={`btn btn-sm ${read ? "" : "btn-primary"}`} disabled={busy} aria-pressed={read} onClick={() => onRead(!read)}>
            <Icon name="check" /> {read ? "Read" : "Mark as read"}
          </button>
        </div>
      </header>
      <div className="paper-bar">
        <Segmented
          label="View"
          value={shown}
          onChange={(v) => onView(v, page)}
          options={[
            { value: "summary" as PaperView, label: "Summary" },
            { value: "explained" as PaperView, label: "Explained" },
            ...(paper.has_pdf
              ? [
                  { value: "pdf" as PaperView, label: "Paper" },
                  { value: "split" as PaperView, label: "Side by side" },
                ]
              : []),
            { value: "claims" as PaperView, label: "Claims", count: paper.claims },
          ]}
        />
        {reading?.page && paper.has_pdf && (
          <button className="btn btn-sm" onClick={() => onView("pdf", reading.page)}>
            Go to page {reading.page}
          </button>
        )}
        <span className="paper-links">
          {paper.has_pdf ? (
            <a href={url} target="_blank" rel="noopener">
              PDF in a new tab
            </a>
          ) : (
            <span className="muted">PDF not downloaded</span>
          )}
          {paper.url && (
            <a href={paper.url} target="_blank" rel="noopener noreferrer">
              Source page
            </a>
          )}
          {paper.code_url && (
            <a href={paper.code_url} target="_blank" rel="noopener noreferrer">
              Code
            </a>
          )}
        </span>
      </div>
      <div className="reader-body">{body()}</div>
    </article>
  );
}
