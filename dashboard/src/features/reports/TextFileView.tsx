import { LoadError, Spinner } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { apiClient } from "@/lib/api";
import { MarkdownView } from "./MarkdownView";

function pretty(path: string, text: string): string {
  if (!path.endsWith(".json")) return text;
  try {
    return JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    return text;
  }
}

/** Preview of one text artifact; Markdown is rendered unless `source` is set. */
export function TextFileView({ run, path, version, source = false }: { run: string; path: string; version: number; source?: boolean }) {
  const file = useAsync(() => apiClient.readText(run, path), `text:${run}/${path}@${version}`);
  if (file.error) return <LoadError what={path} error={file.error} onRetry={file.refresh} />;
  if (!file.data) return <Spinner label="Loading…" />;
  const { text, truncated } = file.data;
  return (
    <div className="text-view" tabIndex={0} role="document" aria-label={path}>
      {truncated && <p className="text-view-note">Only the first part of this large file is shown. Open it in a new tab to see all of it.</p>}
      {!text.trim() ? (
        <p className="text-view-note">This file is empty.</p>
      ) : path.endsWith(".md") && !source ? (
        <MarkdownView text={text} />
      ) : (
        <pre>{truncated ? text : pretty(path, text)}</pre>
      )}
    </div>
  );
}
