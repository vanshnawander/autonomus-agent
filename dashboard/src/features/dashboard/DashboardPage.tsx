import { Link } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { Empty, KpiTile, LoadError, Notice, PageHeader, Panel, Spinner, StatusChip } from "@/components/ui";
import { RequestList } from "@/features/approvals/RequestList";
import { MachineMeters } from "@/features/compute/MachineMeters";
import { PipelineTrack } from "@/features/projects/PipelineTrack";
import { RecentReports } from "@/features/reports/RecentReports";
import { byNewest } from "@/features/reports/reportMeta";
import { useAllReports } from "@/features/reports/useReports";
import { SetupLine } from "@/features/setup/SetupLine";
import { useAppData } from "@/lib/appContext";
import { runStatusOf } from "@/lib/format";
import { PRESETS } from "@/lib/presets";

/** What needs a person, what is running, and the newest results. */
export function DashboardPage() {
  const { projects, agents, approvals, questions, online, connecting, newProject } = useAppData();
  const reports = useAllReports();
  const all = projects.data ?? [];
  const running = all.filter((p) => p.live);
  const recent = all.filter((p) => !p.live).slice(0, 5);
  const waiting = approvals.length + questions.length;
  const working = (agents.data ?? []).filter((a) => a.alive).length;
  const failedBuilds = (reports.data ?? []).filter((r) => r.build_status === "failed").length;
  const count = (loading: boolean, value: number) => (loading ? "–" : value);

  return (
    <div className="page">
      <PageHeader title="Dashboard" />
      {!online && !connecting && (
        <Notice tone="bad" title="The orchestrator is offline">
          Start it from the repository root. This page reconnects by itself.
          <pre>conda run --no-capture-output -n research-agents python -m uvicorn orchestrator.app:app --port 8765</pre>
        </Notice>
      )}
      <SetupLine />

      <div className="kpis">
        <KpiTile label="Waiting for you" value={count(agents.loading, waiting)} tone={waiting ? "warn" : "muted"} detail={waiting ? "Answer below" : "Nothing right now"} to="/approvals" />
        <KpiTile
          label="Running projects"
          value={count(projects.loading, running.length)}
          tone={running.length ? "info" : "muted"}
          detail={`${working} ${working === 1 ? "agent" : "agents"} working`}
          to="/projects?status=running"
        />
        <KpiTile
          label="Completed projects"
          value={count(projects.loading, all.filter((p) => p.done).length)}
          detail={`${all.filter((p) => runStatusOf(p) === "stopped").length} stopped, can resume`}
          to="/projects?status=done"
        />
        <KpiTile
          label="Reports"
          value={count(reports.loading, reports.data?.length ?? 0)}
          tone={failedBuilds ? "bad" : "muted"}
          detail={failedBuilds ? `${failedBuilds} failed to build` : "In the library"}
          to="/reports"
        />
      </div>

      {waiting > 0 && (
        <section className="stack" aria-labelledby="needs-you">
          <h2 id="needs-you" className="section-title">
            Needs you
          </h2>
          <RequestList approvals={approvals} questions={questions} showProject />
        </section>
      )}

      {projects.error && <LoadError what="projects" error={projects.error} onRetry={projects.refresh} />}
      <div className="split">
        <div className="stack">
          <Panel
            title={running.length ? "Running and recent projects" : "Recent projects"}
            flush
            right={
              <Link className="btn btn-sm btn-ghost" to="/projects">
                All projects
              </Link>
            }
          >
            {projects.loading ? (
              <Spinner label="Loading projects…" />
            ) : all.length ? (
              <ul className="row-list">
                {[...running, ...recent].map((p) => (
                  <li key={p.session_id}>
                    <Link to={`/projects/${p.session_id}`} className="row-link">
                      <span className="row-main">
                        <strong>{p.session_id}</strong>
                        <span>{p.goal || "No goal recorded"}</span>
                      </span>
                      <PipelineTrack project={p} />
                      <StatusChip status={runStatusOf(p)} />
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              !projects.error && <Empty title="No projects yet">Pick a template to start the first one.</Empty>
            )}
          </Panel>
          <Panel title="Start a project">
            <div className="templates">
              {PRESETS.map((preset) => (
                <button key={preset.id} className="template" onClick={() => newProject(preset.id)}>
                  <strong>{preset.label}</strong>
                  <span>{preset.description}</span>
                </button>
              ))}
            </div>
          </Panel>
        </div>
        <div className="stack">
          <Panel
            title="New reports"
            flush
            right={
              <Link className="btn btn-sm btn-ghost" to="/reports">
                Library <Icon name="chevron" />
              </Link>
            }
          >
            {reports.error ? (
              <LoadError what="reports" error={reports.error} onRetry={reports.refresh} />
            ) : reports.loading ? (
              <Spinner label="Loading reports…" />
            ) : reports.data?.length ? (
              <RecentReports reports={[...reports.data].sort(byNewest).slice(0, 6)} showProject />
            ) : (
              <Empty title="No reports yet" />
            )}
          </Panel>
          <Panel
            title="This machine"
            right={
              <Link className="btn btn-sm btn-ghost" to="/compute">
                Compute <Icon name="chevron" />
              </Link>
            }
          >
            <MachineMeters />
          </Panel>
        </div>
      </div>
    </div>
  );
}
