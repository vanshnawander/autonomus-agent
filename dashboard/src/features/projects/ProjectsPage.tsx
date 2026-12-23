import { Link, useSearchParams } from "react-router-dom";
import { DataTable, type Column } from "@/components/DataTable";
import { Icon } from "@/components/Icon";
import { ActionMessage, CliBadge, Empty, LoadError, PageHeader, SearchField, Segmented, Spinner, StatusChip } from "@/components/ui";
import { useProjectActions } from "@/hooks/useProjectActions";
import { useAppData } from "@/lib/appContext";
import { cliLabel, fmtDateTime, fmtRelative, RUN_STATUS_LABEL, runStatusOf } from "@/lib/format";
import type { RunStatus, SessionSummary } from "@/lib/types";
import { PipelineTrack } from "./PipelineTrack";

const STATUSES: RunStatus[] = ["needs_attention", "running", "stopped", "done", "error"];
const updatedAt = (p: SessionSummary) => p.last_event_at ?? p.created_at ?? 0;

/** Every project: filter, sort, search, and resume, stop, archive or restore from the row. */
export function ProjectsPage() {
  const { projects, archivedProjects, newProject } = useAppData();
  const actions = useProjectActions();
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const status = params.get("status") === "archived" ? "archived" : (STATUSES.find((s) => s === params.get("status")) ?? "all");

  const update = (key: string, value: string) =>
    setParams(
      (prev) => {
        const out = new URLSearchParams(prev);
        if (value) out.set(key, value);
        else out.delete(key);
        return out;
      },
      { replace: true },
    );

  const all = projects.data ?? [];
  const needle = query.trim().toLowerCase();
  const search = (list: SessionSummary[]) =>
    list.filter((p) => `${p.session_id} ${p.goal} ${cliLabel(p.agent_cli)}`.toLowerCase().includes(needle));
  const matching = search(all);
  const archived = search(archivedProjects);
  const rows = status === "archived" ? archived : matching.filter((p) => status === "all" || runStatusOf(p) === status);

  const columns: Column<SessionSummary>[] = [
    {
      id: "project",
      header: "Project",
      className: "cell-main",
      sort: (p) => p.session_id,
      cell: (p) => (
        <>
          <Link to={`/projects/${p.session_id}`} className="cell-title">
            {p.session_id}
          </Link>
          <span className="cell-sub">{p.goal || "No goal recorded"}</span>
        </>
      ),
    },
    { id: "status", header: "Status", sort: (p) => STATUSES.indexOf(runStatusOf(p)), cell: (p) => <StatusChip status={runStatusOf(p)} /> },
    { id: "progress", header: "Progress", className: "cell-progress", cell: (p) => <PipelineTrack project={p} /> },
    { id: "cli", header: "CLI", className: "hide-medium", sort: (p) => cliLabel(p.agent_cli), cell: (p) => <CliBadge cli={p.agent_cli} /> },
    {
      id: "updated",
      header: "Updated",
      sort: updatedAt,
      cell: (p) => <time title={fmtDateTime(updatedAt(p))}>{fmtRelative(updatedAt(p))}</time>,
    },
    {
      id: "actions",
      header: "Actions",
      hideHeader: true,
      className: "cell-actions",
      cell: (p) => p.archived ? (
        <button className="btn btn-sm" disabled={!!actions.busy} onClick={() => actions.restore(p.session_id)}>
          <Icon name="retry" /> Restore
        </button>
      ) : (
        <>
          {p.live ? (
            <button className="btn btn-sm" disabled={!!actions.busy} onClick={() => actions.stop(p.session_id)}>
              <Icon name="stop" /> Stop
            </button>
          ) : (
            !p.done && (
              <button className="btn btn-sm" disabled={!!actions.busy} onClick={() => actions.resume(p.session_id)}>
                <Icon name="play" /> {actions.busy === `resume:${p.session_id}` ? "Resuming…" : "Resume"}
              </button>
            )
          )}
          <button
            className="btn btn-sm btn-ghost btn-icon"
            disabled={!!actions.busy}
            onClick={() => actions.archive(p.session_id)}
            aria-label={`Archive ${p.session_id}`}
            title="Archive"
          >
            <Icon name="archive" />
          </button>
        </>
      ),
    },
  ];

  return (
    <div className="page">
      <PageHeader
        title="Projects"
        description="Each project takes a research goal through survey, methodology, experiments and paper."
      />
      <div className="toolbar">
        <SearchField label="Search projects" value={query} onChange={(q) => update("q", q)} placeholder="Search by name, goal or CLI" />
        <Segmented
          label="Filter by status"
          value={status}
          onChange={(s) => update("status", s === "all" ? "" : s)}
          options={[
            { value: "all", label: "All", count: matching.length },
            ...STATUSES.map((s) => ({ value: s, label: RUN_STATUS_LABEL[s], count: matching.filter((p) => runStatusOf(p) === s).length })),
            { value: "archived" as const, label: "Archived", count: archived.length },
          ]}
        />
      </div>
      <ActionMessage message={actions.message} />
      {projects.error && <LoadError what="projects" error={projects.error} onRetry={projects.refresh} />}
      {projects.loading ? (
        <Spinner label="Loading projects…" />
      ) : (
        <div className="panel is-flush">
          {rows.length ? (
            <DataTable
              caption="Projects"
              columns={columns}
              rows={rows}
              rowKey={(p) => p.session_id}
              rowClass={(p) => (runStatusOf(p) === "needs_attention" ? "is-waiting" : "")}
              initialSort={{ id: "updated", desc: true }}
            />
          ) : all.length || status === "archived" ? (
            <Empty title="No projects match">Change the search text or the status filter.</Empty>
          ) : (
            !projects.error && (
              <Empty
                title="No projects yet"
                action={
                  <button className="btn btn-primary" onClick={() => newProject()}>
                    Start the first one
                  </button>
                }
              />
            )
          )}
        </div>
      )}
    </div>
  );
}
