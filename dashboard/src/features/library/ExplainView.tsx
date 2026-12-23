import { Icon } from "@/components/Icon";
import { Empty, LoadError, Spinner } from "@/components/ui";
import type { RenderText } from "@/features/reading/linkText";
import { MarkdownView } from "@/features/reports/MarkdownView";
import { useAsync } from "@/hooks/useAsync";
import { apiClient } from "@/lib/api";
import { fmtRelative } from "@/lib/format";
import { jobKey, startExplanation, useExplainJob } from "./explainJobs";

/** A step-by-step explanation of the paper, written on request and then kept. */
export function ExplainView({ run, paper, renderText }: { run: string; paper: string; renderText: RenderText }) {
  const item = `paper:${paper}`;
  const saved = useAsync(() => apiClient.explanation(run, item), `explained:${run}/${item}`);
  const job = useExplainJob(jobKey(run, item));
  const start = () => void startExplanation(run, item);

  if (saved.error && !job) return <LoadError what="the explanation" error={saved.error} onRetry={saved.refresh} />;
  if (!saved.data && saved.loading && !job) return <Spinner label="Loading…" />;
  const finished = job && !job.running && !job.error ? job.text : null;
  const text = job?.running ? job.text : (finished ?? saved.data?.text ?? "");

  if (!text && !job?.running) {
    return (
      <Empty
        title="No explanation yet"
        action={
          <button className="btn btn-primary" onClick={start}>
            Explain this paper
          </button>
        }
      >
        {job?.error ?? "The assistant reads the paper and explains it step by step: every formula with its symbols, a small worked example, and the results in a table. This usually takes under a minute, and it is saved."}
      </Empty>
    );
  }
  return (
    <div className="text-view" tabIndex={0} role="document" aria-label="Explanation" aria-busy={job?.running}>
      <div className="explained">
        <p className="explained-note">
          {job?.running ? (
            text ? "Writing…" : "Reading the paper…"
          ) : (
            <>
              <span>
                Written by the assistant{saved.data && !finished ? ` ${fmtRelative(saved.data.at)}` : ""}. It can be wrong, so check the linked pages.
              </span>
              <button className="btn btn-sm btn-ghost" onClick={start}>
                <Icon name="retry" /> Write again
              </button>
            </>
          )}
        </p>
        {job?.error && <p className="inline-error" role="alert">{job.error}</p>}
        <MarkdownView text={text} renderText={renderText} />
      </div>
    </div>
  );
}
