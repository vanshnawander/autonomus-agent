import { Icon } from "@/components/Icon";
import { Splitter } from "@/components/Splitter";
import { Chip, Empty } from "@/components/ui";
import { MarkdownView } from "@/features/reports/MarkdownView";
import { fmtRelative, type Tone } from "@/lib/format";
import type { HypothesisPage, HypothesisStatus } from "@/lib/types";

const STATUS_TONE: Record<HypothesisStatus, Tone> = {
  candidate: "muted",
  chosen: "info",
  approved: "ok",
  running: "info",
  done: "ok",
  dropped: "warn",
  unknown: "muted",
};

function StatusChip({ status }: { status: string }) {
  const tone = STATUS_TONE[status as HypothesisStatus] ?? "muted";
  return <Chip tone={tone}>{status}</Chip>;
}

/** One page per experiment, listed next to a reader. On phones the two take turns. */
export function HypothesesTab({
  pages,
  selected,
  onSelect,
}: {
  pages: HypothesisPage[];
  /** Experiment id in the URL; the first page is shown when absent. */
  selected: string | null;
  onSelect: (id: string | null) => void;
}) {
  if (!pages.length) {
    return (
      <div className="panel">
        <Empty title="No hypothesis pages yet">
          The literature survey writes one page per experiment it proposes, with its research questions and hypotheses.
        </Empty>
      </div>
    );
  }
  const chosen = pages.find((p) => p.id === selected);
  const current = chosen ?? pages[0];
  // The reader's header already shows the title.
  const body = current.markdown.replace(/^\s*#\s+.*\n/, "");
  return (
    <div className={`browser ${chosen ? "has-selection" : ""}`}>
      <nav className="browser-list" aria-label="Hypothesis pages">
        <ul>
          {pages.map((p) => (
            <li key={p.id}>
              <button className="browser-item" aria-current={p === current ? "true" : undefined} onClick={() => onSelect(p.id)}>
                <strong>{p.title}</strong>
                <span>Updated {fmtRelative(p.updated_at)}</span>
                <StatusChip status={p.status} />
              </button>
            </li>
          ))}
        </ul>
      </nav>
      <Splitter name="list" label="Resize the list" />
      <article className="reader" aria-label={current.title}>
        <header className="reader-head">
          <button className="btn btn-sm btn-ghost reader-back" onClick={() => onSelect(null)}>
            <Icon name="back" /> All experiments
          </button>
          <div className="reader-title">
            <h2>{current.title}</h2>
            <p>
              <StatusChip status={current.status} /> {current.path} · updated {fmtRelative(current.updated_at)}
            </p>
          </div>
        </header>
        <div className="text-view" tabIndex={0} role="document" aria-label="Hypothesis page">
          <MarkdownView text={body} />
        </div>
      </article>
    </div>
  );
}
