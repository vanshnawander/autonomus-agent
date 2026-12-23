import { useSearchParams } from "react-router-dom";
import { Empty, LoadError, PageHeader, Spinner } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { apiClient } from "@/lib/api";
import { useAppData } from "@/lib/appContext";
import { LibraryBrowser } from "./LibraryBrowser";

/** Papers and ideas of every project, one project at a time. */
export function LibraryPage() {
  const { projects } = useAppData();
  const libraries = useAsync(() => apiClient.listLibraries(), "libraries", 60000);
  const [params, setParams] = useSearchParams();
  const list = libraries.data ?? [];
  const current = list.find((l) => l.run === params.get("run")) ?? list[0];
  const project = (projects.data ?? []).find((p) => p.session_id === current?.session_id);
  return (
    <div className="page page-wide">
      <PageHeader
        title="Library"
        description="Papers, reports and reviews by project and stage, with a reading order for each idea."
        actions={
          list.length > 1 && (
            <label className="inline-field">
              <span>Project</span>
              <select value={current?.run} onChange={(e) => setParams({ run: e.target.value })}>
                {list.map((l) => (
                  <option key={l.run} value={l.run}>
                    {l.run}{l.papers ? ` (${l.read} of ${l.papers} papers read)` : ""}
                  </option>
                ))}
              </select>
            </label>
          )
        }
      />
      {libraries.error && !libraries.data ? (
        <LoadError what="the library" error={libraries.error} onRetry={libraries.refresh} />
      ) : !libraries.data ? (
        <Spinner label="Loading library…" />
      ) : current ? (
        <LibraryBrowser
          key={current.run}
          run={current.run}
          params={params}
          onOpen={(selection) => setParams({ run: current.run, ...selection })}
          unreviewed={!!project && !project.done && project.stage_index === 0}
        />
      ) : (
        <div className="panel">
          <Empty title="Nothing to read yet">Papers and reports appear here as agents write them.</Empty>
        </div>
      )}
    </div>
  );
}
