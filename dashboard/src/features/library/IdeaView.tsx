import { Icon } from "@/components/Icon";
import type { RenderText } from "@/features/reading/linkText";
import { MarkdownView } from "@/features/reports/MarkdownView";
import type { Idea, Library, Paper, Reading } from "@/lib/types";
import { byline, readingGroups, TIER_LABEL } from "./selection";

/** One idea: what to read for it, in order, then the idea itself. */
export function IdeaView({
  library,
  idea,
  read,
  onPaper,
  onReport,
  onBack,
  renderText,
}: {
  library: Library;
  idea: Idea;
  read: Record<string, number>;
  onPaper: (paper: Paper, page?: number | null) => void;
  onReport: () => void;
  onBack: () => void;
  renderText: RenderText;
}) {
  const papers = new Map(library.papers.map((p) => [p.id, p]));
  const next = idea.reading.find((r) => !read[r.paper]);
  const done = idea.reading.filter((r) => read[r.paper]).length;
  const start = (r: Reading) => {
    const paper = papers.get(r.paper);
    if (paper) onPaper(paper, r.page);
  };
  return (
    <article className="reader" aria-label={idea.title}>
      <header className="reader-head">
        <button className="btn btn-sm btn-ghost reader-back" onClick={onBack}>
          <Icon name="back" /> All ideas
        </button>
        <div className="reader-title">
          <h2>{idea.title}</h2>
          <p>
            Idea {idea.rank} of {library.ideas.length} · {done} of {idea.reading.length} papers read
          </p>
        </div>
        <div className="reader-actions">
          {library.report_path && (
            <button className="btn btn-sm" onClick={onReport}>
              <Icon name="report" /> Survey report
            </button>
          )}
          {next && (
            <button className="btn btn-sm btn-primary" onClick={() => start(next)}>
              <Icon name="book" /> {done ? "Continue reading" : "Start reading"}
            </button>
          )}
        </div>
      </header>
      <div className="text-view" tabIndex={0} role="document" aria-label={idea.title}>
        <section className="reading-plan">
          <h3>Reading order</h3>
          <p className="muted">
            {idea.curated
              ? "The survey agent chose this order."
              : "Ordered by how the survey uses each paper: named in the idea first, then cited in its chapter, then related papers."}
          </p>
          {readingGroups(idea).map((g) => (
            <div key={g.tier}>
              <h4>{TIER_LABEL[g.tier]}</h4>
              <ol start={idea.reading.indexOf(g.items[0]) + 1}>
                {g.items.map((r) => {
                  const paper = papers.get(r.paper);
                  if (!paper) return null;
                  return (
                    <li key={r.paper} className={read[r.paper] ? "is-read" : ""}>
                      <button className="link-button" onClick={() => start(r)}>
                        {paper.title}
                      </button>
                      {read[r.paper] && <span className="reading-done">Read</span>}
                      <span className="reading-meta">{byline(paper)}</span>
                      {r.why && (
                        <p>
                          <strong>Why:</strong> {r.why}
                          {r.page ? ` (start at page ${r.page})` : ""}
                        </p>
                      )}
                      {paper.summary && <p>{paper.summary}</p>}
                    </li>
                  );
                })}
              </ol>
            </div>
          ))}
        </section>
        <h3 className="idea-heading">The idea</h3>
        <MarkdownView text={idea.body} renderText={renderText} />
      </div>
    </article>
  );
}
