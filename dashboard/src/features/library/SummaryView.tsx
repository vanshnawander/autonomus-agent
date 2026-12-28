import { Empty } from "@/components/ui";
import type { RenderText } from "@/features/reading/linkText";
import { MarkdownView } from "@/features/reports/MarkdownView";
import { paperFigureUrl } from "@/lib/api";
import type { PaperDetail } from "@/lib/types";
import { openUp, readSummary } from "./summary";

/** An agent's note laid out for reading: the plain explanation first, facts at the side. */
/** The paper's overview figure, shown before any text because a picture explains the method fastest. */
function Overview({ run, detail, onPage }: { run: string; detail: PaperDetail; onPage?: (page: number) => void }) {
  const page = detail.figure_page;
  if (!detail.paper.has_pdf || !page) return null;
  const image = <img src={paperFigureUrl(run, detail.paper.id)} alt={`Overview figure on page ${page} of ${detail.paper.title}`} loading="lazy" />;
  return (
    <figure className="summary-figure">
      {onPage ? (
        <button className="summary-figure-open" onClick={() => onPage(page)} title={`Open page ${page} in the paper`}>
          {image}
        </button>
      ) : (
        image
      )}
      <figcaption>Page {page} of the paper, where its overview figure is{onPage ? ". Click to open it." : "."}</figcaption>
    </figure>
  );
}

export function SummaryView({
  run,
  detail,
  renderText,
  onExplain,
  onPage,
}: {
  run: string;
  detail: PaperDetail;
  renderText: RenderText;
  onExplain?: () => void;
  onPage?: (page: number) => void;
}) {
  // The reader's header already shows the title.
  const text = detail.note?.replace(/^\s*#\s+.*\n/, "") ?? (detail.abstract && `## Abstract\n\n${detail.abstract}`);
  if (!text) return <Empty title="No summary for this paper">The agents haven't written one.</Empty>;
  const summary = readSummary(text);
  const explain = onExplain && (
    <button className="btn btn-sm" onClick={onExplain}>
      Explain it step by step
    </button>
  );
  if (!summary) {
    return (
      <div className="text-view" tabIndex={0} role="document" aria-label="Summary">
        <Overview run={run} detail={detail} onPage={onPage} />
        {explain && <p className="text-view-note">{explain}</p>}
        <MarkdownView text={openUp(text)} renderText={renderText} />
      </div>
    );
  }
  return (
    <div className="text-view" tabIndex={0} role="document" aria-label="Summary">
      <div className="summary">
        <div className="summary-main">
          <Overview run={run} detail={detail} onPage={onPage} />
          {(summary.plain || explain) && (
            <section className="summary-plain">
              <h3>In plain words</h3>
              {summary.plain && <MarkdownView text={summary.plain} renderText={renderText} />}
              {explain}
            </section>
          )}
          {summary.main.map((s) => (
            <section key={s.title}>
              <h3>{s.title}</h3>
              <MarkdownView text={s.text} renderText={renderText} />
            </section>
          ))}
          {summary.more.map((s) => (
            <details key={s.title}>
              <summary>{s.title}</summary>
              <MarkdownView text={s.text} renderText={renderText} />
            </details>
          ))}
        </div>
        {summary.facts.length > 0 && (
          <aside className="summary-facts" aria-label="Facts">
            {summary.facts.map((s) => (
              <section key={s.title}>
                <h3>{s.title}</h3>
                <MarkdownView text={s.text} renderText={renderText} />
              </section>
            ))}
          </aside>
        )}
      </div>
    </div>
  );
}
