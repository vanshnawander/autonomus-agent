import { useMemo, useState } from "react";
import { Icon } from "@/components/Icon";
import { Splitter } from "@/components/Splitter";
import { ActionMessage, Empty, LoadError, Notice, Segmented, Spinner } from "@/components/ui";
import { textLinker } from "@/features/reading/linkText";
import { ReadingFrame } from "@/features/reading/ReadingFrame";
import { MarkdownView } from "@/features/reports/MarkdownView";
import { useAllReports } from "@/features/reports/useReports";
import { useAction } from "@/hooks/useAction";
import { useAsync } from "@/hooks/useAsync";
import { apiClient } from "@/lib/api";
import type { ArtifactFile, Library, Paper, ReportEntry } from "@/lib/types";
import { IdeaView } from "./IdeaView";
import { LibraryList } from "./LibraryList";
import { PaperReader } from "./PaperReader";
import { readSelection, toParams, type Selection } from "./selection";
import { StageDocuments } from "./StageDocuments";
import { STAGES, stageDocuments, stageLabel, type StageId } from "./stages";

type Params = Record<string, string>;

/** Everything one run produced, by stage. The open item lives in the URL. */
export function LibraryBrowser({
  run,
  params,
  onOpen,
  unreviewed = false,
}: {
  run: string;
  params: URLSearchParams;
  onOpen: (params: Params) => void;
  /** The survey is still being written or reviewed. */
  unreviewed?: boolean;
}) {
  const library = useAsync(() => apiClient.library(run), `library:${run}`, 60000);
  const files = useAsync(() => apiClient.listFiles(run), `files:${run}`, 60000);
  const reports = useAllReports();
  if (library.error && !library.data) return <LoadError what="the library" error={library.error} onRetry={library.refresh} />;
  if (files.error && !files.data) return <LoadError what="this project's files" error={files.error} onRetry={files.refresh} />;
  if (!library.data || !files.data || reports.loading) return <Spinner label="Loading the library…" />;
  const own = (reports.data ?? []).filter((r) => r.run === run);
  if (!library.data.papers.length && !files.data.length) {
    return (
      <div className="panel">
        <Empty title="Nothing to read yet">Papers, reports and reviews appear here as the agents write them.</Empty>
      </div>
    );
  }
  return (
    <>
      {unreviewed && (
        <Notice tone="warn" title="The survey is still under review">
          Ideas, summaries and claims can change until the critic and the reviewer accept it.
        </Notice>
      )}
      <Loaded
        library={library.data}
        files={files.data}
        reports={own}
        params={params}
        onOpen={onOpen}
        onChanged={() => {
          reports.refresh();
          files.refresh();
        }}
      />
    </>
  );
}

function Loaded({
  library,
  files,
  reports,
  params,
  onOpen,
  onChanged,
}: {
  library: Library;
  files: ArtifactFile[];
  reports: ReportEntry[];
  params: URLSearchParams;
  onOpen: (params: Params) => void;
  onChanged: () => void;
}) {
  const [saved, setSaved] = useState<Record<string, number> | null>(null);
  const action = useAction();
  const read = saved ?? library.read;

  const documents = useMemo(() => Object.fromEntries(STAGES.map((s) => [s, stageDocuments(s, reports, files)])), [reports, files]);
  const surveyed = library.papers.length > 0;
  const stage: StageId =
    STAGES.find((s) => s === params.get("stage")) ?? (surveyed ? STAGES[0] : (STAGES.find((s) => documents[s].length) ?? STAGES[0]));
  const survey = stage === "literature-survey" && surveyed;
  const listing = !survey || params.get("list") === "documents";
  const document = documents[stage].find((d) => d.path === params.get("doc")) ?? null;
  const page = Number(params.get("page")) || null;

  const selection = readSelection(params, library);
  const { paper } = selection;
  const idea = library.ideas.find((i) => i.rank === selection.idea) ?? null;
  const select = (patch: Partial<Selection>) => onOpen(toParams({ ...selection, ...patch }));
  const openDocument = (path: string | null, at: number | null = null) =>
    onOpen({
      ...(survey ? { list: "documents" } : { stage }),
      ...(path && { doc: path }),
      ...(at && { page: String(at) }),
    });
  const openPaper = (target: Paper, at: number | null) =>
    onOpen(toParams({ ...selection, idea: listing ? null : selection.idea, paper: target, page: at, view: at && selection.view !== "split" ? "pdf" : selection.view }));

  const linker = textLinker(library.papers, openPaper);
  const onPage = listing
    ? document?.report?.pdf_path || document?.path.endsWith(".pdf")
      ? (at: number) => openDocument(document.path, at)
      : null
    : paper?.has_pdf
      ? (at: number) => select({ view: selection.view === "split" ? "split" : "pdf", page: at })
      : null;
  const renderText = linker(listing ? null : paper, onPage);

  const modes = survey && (
    <div className="library-mode">
      <Segmented
        label="Browse by"
        value={listing ? "documents" : selection.idea === null ? "papers" : "ideas"}
        onChange={(mode) => onOpen(mode === "ideas" ? {} : { list: mode })}
        options={[
          ...(library.ideas.length ? [{ value: "ideas" as const, label: "Ideas" }] : []),
          { value: "papers" as const, label: "Papers" },
          { value: "documents" as const, label: "Reports" },
        ]}
      />
    </div>
  );

  const order: Paper[] = idea ? idea.reading.flatMap((r) => library.papers.find((p) => p.id === r.paper) ?? []) : library.papers;
  const position = paper ? order.indexOf(paper) : -1;
  const item = listing ? document && `file:${document.path}` : paper ? `paper:${paper.id}` : idea ? `idea:${idea.rank}` : null;

  const reader = () => {
    if (paper) {
      return (
        <div className="library-reader">
          <ActionMessage message={action.message} />
          <PaperReader
            key={paper.id}
            run={library.run}
            paper={paper}
            reading={idea?.reading.find((r) => r.paper === paper.id) ?? null}
            view={selection.view}
            page={selection.page}
            read={!!read[paper.id]}
            busy={!!action.busy}
            previous={position > 0 ? order[position - 1] : null}
            next={position >= 0 ? (order[position + 1] ?? null) : null}
            onView={(v, p = null) => select({ view: v, page: p })}
            onPaper={(p) => select({ paper: p, page: null })}
            onRead={(value) => void action.run("read", async () => setSaved(await apiClient.markRead(library.run, paper.id, value)))}
            onBack={() => (idea ? select({ paper: null }) : onOpen({ list: "papers" }))}
            renderText={renderText}
          />
        </div>
      );
    }
    if (idea) {
      return (
        <IdeaView
          key={idea.rank}
          library={library}
          idea={idea}
          read={read}
          onPaper={(p, at) => select({ paper: p, page: at ?? null })}
          onReport={() => onOpen({ list: "documents", doc: library.report_path! })}
          onBack={() => onOpen({})}
          renderText={renderText}
        />
      );
    }
    if (selection.idea === "notes") {
      return (
        <article className="reader" aria-label="Idea portfolio notes">
          <header className="reader-head">
            <button className="btn btn-sm btn-ghost reader-back" onClick={() => onOpen({})}>
              <Icon name="back" /> All ideas
            </button>
            <div className="reader-title">
              <h2>Scope, parked ideas and advice</h2>
            </div>
          </header>
          <div className="text-view" tabIndex={0} role="document" aria-label="Idea portfolio notes">
            <MarkdownView text={library.ideas_notes} renderText={renderText} />
          </div>
        </article>
      );
    }
    return (
      <div className="reader">
        <Empty title="Choose a paper">Its summary, PDF and extracted claims open here.</Empty>
      </div>
    );
  };

  return (
    <ReadingFrame
      run={library.run}
      item={item || null}
      idea={!listing && paper && idea ? idea.rank : undefined}
      renderText={renderText}
      bar={
        <Segmented
          label="Stage"
          value={stage}
          onChange={(next) => onOpen({ stage: next })}
          options={STAGES.map((s) => ({ value: s, label: stageLabel(s), count: documents[s].length + (s === STAGES[0] ? library.papers.length : 0) }))}
        />
      }
    >
      {listing ? (
        <StageDocuments
          run={library.run}
          documents={documents[stage]}
          current={document}
          page={page}
          header={modes}
          onSelect={(d) => openDocument(d?.path ?? null)}
          onChanged={onChanged}
        />
      ) : (
        <div className={`browser library ${paper || params.has("idea") ? "has-selection" : ""}`}>
          <LibraryList library={library} read={read} selection={selection} header={modes} onSelect={select} />
          <Splitter name="list" label="Resize the list" />
          {reader()}
        </div>
      )}
    </ReadingFrame>
  );
}
