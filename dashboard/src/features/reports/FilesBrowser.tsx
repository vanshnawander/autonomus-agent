import { useState } from "react";
import { Splitter } from "@/components/Splitter";
import { Icon } from "@/components/Icon";
import { Empty, LoadError, SearchField, Spinner } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { apiClient, reportFileUrl } from "@/lib/api";
import { fmtBytes, fmtRelative } from "@/lib/format";
import type { ArtifactFile } from "@/lib/types";
import { PdfFrame } from "./PdfFrame";
import { TextFileView } from "./TextFileView";

const TEXT = /\.(tex|md|json|jsonl|csv|txt|log|bib)$/i;
const LIMIT = 400;

export function FilePreview({ run, file, onBack }: { run: string; file: ArtifactFile; onBack: () => void }) {
  const url = reportFileUrl(run, file.path, file.updated_at);
  const isPdf = /\.pdf$/i.test(file.path);
  const readable = isPdf || TEXT.test(file.path);
  const name = file.path.split("/").pop();
  return (
    <article className="reader" aria-label={file.path}>
      <header className="reader-head">
        <button className="btn btn-sm btn-ghost reader-back" onClick={onBack}>
          <Icon name="back" /> All files
        </button>
        <div className="reader-title">
          <h2>{name}</h2>
          <p>
            <code>{file.path}</code> · {fmtBytes(file.size_bytes)} · updated {fmtRelative(file.updated_at)}
          </p>
        </div>
        {readable && (
          <div className="reader-actions">
            <a className="btn btn-sm" href={url} target="_blank" rel="noopener">
              <Icon name="external" /> Open
            </a>
            <a className="btn btn-sm" href={url} download={name}>
              <Icon name="download" /> Download
            </a>
          </div>
        )}
      </header>
      <div className="reader-body">
        {isPdf ? (
          <PdfFrame url={url} title={file.path} />
        ) : readable ? (
          <TextFileView run={run} path={file.path} version={file.updated_at} />
        ) : (
          <Empty title="No preview for this file type">Open it from the project workspace on the server.</Empty>
        )}
      </div>
    </article>
  );
}

/** Artifacts under outputs/ and experiments/, grouped by folder, with a preview. */
export function FilesBrowser({ run, selected, onSelect }: { run: string; selected: string | null; onSelect: (path: string | null) => void }) {
  const files = useAsync(() => apiClient.listFiles(run), `files:${run}`, 20000);
  const [query, setQuery] = useState("");
  if (files.error && !files.data) return <LoadError what="files" error={files.error} onRetry={files.refresh} />;
  if (!files.data) return <Spinner label="Loading files…" />;
  if (!files.data.length) {
    return (
      <div className="panel">
        <Empty title="No files yet">Agents write to outputs/ and experiments/ in the project workspace.</Empty>
      </div>
    );
  }
  const matching = files.data.filter((f) => f.path.toLowerCase().includes(query.trim().toLowerCase()));
  const folders = new Map<string, ArtifactFile[]>();
  for (const f of matching.slice(0, LIMIT)) {
    const folder = f.path.split("/").slice(0, -1).join("/");
    folders.set(folder, [...(folders.get(folder) ?? []), f]);
  }
  const current = files.data.find((f) => f.path === selected);
  return (
    <div className={`browser ${current ? "has-selection" : ""}`}>
      <nav className="browser-list" aria-label="Files">
        <div className="browser-search">
          <SearchField label="Filter files" value={query} onChange={setQuery} placeholder={`Filter ${files.data.length} files`} />
        </div>
        {[...folders].map(([folder, list]) => (
          <section key={folder}>
            <h3>{folder}/</h3>
            <ul>
              {list.map((f) => (
                <li key={f.path}>
                  <button className="browser-item is-file" aria-current={f === current ? "true" : undefined} onClick={() => onSelect(f.path)}>
                    <strong>{f.path.split("/").pop()}</strong>
                    <span>{fmtBytes(f.size_bytes)}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ))}
        {matching.length === 0 && <p className="browser-note">No files match.</p>}
        {matching.length > LIMIT && <p className="browser-note">Showing {LIMIT} of {matching.length}. Filter to find the rest.</p>}
      </nav>
      <Splitter name="list" label="Resize the list" />
      {current ? (
        <FilePreview key={current.path} run={run} file={current} onBack={() => onSelect(null)} />
      ) : (
        <div className="reader">
          <Empty title="Choose a file to preview">Text, Markdown, JSON, CSV, LaTeX and PDF files open here.</Empty>
        </div>
      )}
    </div>
  );
}
