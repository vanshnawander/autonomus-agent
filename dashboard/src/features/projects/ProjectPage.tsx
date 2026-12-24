import { useMemo } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { Tabs, type TabDef } from "@/components/Tabs";
import { ActionMessage, Chip, CliBadge, Empty, LoadError, PageHeader, Panel, Spinner } from "@/components/ui";
import { RequestList } from "@/features/approvals/RequestList";
import { AgentConsole } from "@/features/agents/AgentConsole";
import { LibraryBrowser } from "@/features/library/LibraryBrowser";
import { FilesBrowser } from "@/features/reports/FilesBrowser";
import { ReportBrowser } from "@/features/reports/ReportBrowser";
import { byNewest, byStage } from "@/features/reports/reportMeta";
import { useProjectHypotheses, useProjectReports } from "@/features/reports/useReports";
import { useHandoffs, useRecordedEvents, useSession } from "@/hooks/sessions";
import { useSessionEvents } from "@/hooks/streams";
import { useProjectActions } from "@/hooks/useProjectActions";
import { useAppData } from "@/lib/appContext";
import { roleLabel } from "@/lib/format";
import { buildPipeline } from "@/lib/pipeline";
import type { SessionResponse } from "@/lib/types";
import { ActivityTimeline } from "./ActivityTimeline";
import { HypothesesTab } from "./HypothesesTab";
import { OverviewTab } from "./OverviewTab";
import { ProjectUsageTab } from "@/features/usage/ProjectUsageTab";
import { ProjectSettingsTab } from "./ProjectSettingsTab";
import { bannerFor, focusAgent, mergeEvents } from "./projectState";

type TabId = "overview" | "hypotheses" | "library" | "reports" | "files" | "terminal" | "activity" | "usage" | "settings";
const TAB_IDS: TabId[] = ["overview", "hypotheses", "library", "reports", "files", "terminal", "activity", "usage", "settings"];

export function ProjectPage() {
  const { sid = "" } = useParams();
  const { session, error, refresh } = useSession(sid);
  if (session) return <Project key={sid} sid={sid} session={session} />;
  return (
    <div className="page">
      <PageHeader title={sid} crumbs={[{ label: "Projects", to: "/projects" }]} />
      {error ? <LoadError what="this project" error={error} onRetry={refresh} /> : <Spinner label="Loading project…" />}
    </div>
  );
}

function Project({ sid, session }: { sid: string; session: SessionResponse }) {
  const navigate = useNavigate();
  const app = useAppData();
  const actions = useProjectActions();
  const { events: live, connection } = useSessionEvents(sid);
  const recorded = useRecordedEvents(sid, 500);
  const handoffs = useHandoffs(sid);
  const reports = useProjectReports(sid);
  const hypotheses = useProjectHypotheses(sid);
  const [params, setParams] = useSearchParams();

  const tab = TAB_IDS.find((id) => id === params.get("tab")) ?? "overview";
  /** Every tab keeps its own selection in the URL, so any view can be linked. */
  const open = (next: TabId, extra: Record<string, string> = {}, replace = false) =>
    setParams({ ...(next === "overview" ? {} : { tab: next }), ...extra }, { replace });

  const agents = useMemo(() => Object.values(session.agents ?? {}), [session.agents]);
  const events = useMemo(() => mergeEvents(recorded.data, live), [recorded.data, live]);
  const stages = useMemo(
    () =>
      buildPipeline({
        pipeline: session.pipeline ?? [],
        stageIndex: session.stage_index ?? 0,
        done: session.done,
        agents: session.agents ?? {},
        handoffs: handoffs.data ?? [],
        events,
      }),
    [session, handoffs.data, events],
  );

  const approvals = app.approvals.filter((a) => a.session_id === sid);
  const questions = app.questions.filter((q) => q.session_id === sid);
  const banner = bannerFor(session, agents, approvals);
  const running = agents.filter((a) => a.alive).length;
  const reportList = useMemo(() => [...(reports.data ?? [])].sort(byNewest), [reports.data]);
  const run = reportList[0]?.run ?? session.workspace?.split("/").filter(Boolean).pop() ?? sid;
  const shownAgent = agents.find((a) => a.agent_id === params.get("agent")) ?? focusAgent(session, agents);

  const tabs: TabDef<TabId>[] = [
    { id: "overview", label: "Overview" },
    {
      id: "hypotheses",
      label: "Hypotheses",
      badge: !!hypotheses.data?.length && <span className="tab-count">{hypotheses.data.length}</span>,
    },
    { id: "library", label: "Library" },
    { id: "reports", label: "Reports", badge: reportList.length > 0 && <span className="tab-count">{reportList.length}</span> },
    { id: "files", label: "Files" },
    { id: "terminal", label: "Terminal", badge: running > 0 && <span className="tab-live" title="Live" /> },
    { id: "activity", label: "Activity" },
    { id: "usage", label: "Usage" },
    { id: "settings", label: "Settings" },
  ];

  return (
    <div className={`page ${["hypotheses", "library", "reports", "files"].includes(tab) ? "page-wide" : ""}`}>
      <PageHeader
        title={sid}
        crumbs={[{ label: "Projects", to: "/projects" }]}
        description={
          <details className="goal">
            <summary>
              <span>{session.goal || "No goal recorded"}</span>
              {session.goal.length > 180 && <b />}
            </summary>
          </details>
        }
        meta={
          <>
            <CliBadge cli={session.agent_cli} />
            <Chip>{session.approval_mode === "autonomous" ? "Autonomous approvals" : "Manual approvals"}</Chip>
          </>
        }
      />

      <section className={`banner tone-${banner.tone}`} aria-live="polite">
        <Icon name={banner.icon} />
        <div>
          <strong>{banner.headline}</strong>
          <p>{banner.detail}</p>
        </div>
        <div className="banner-actions">
          {banner.action === "resume" && (
            <button className="btn btn-primary" disabled={!!actions.busy} onClick={() => actions.resume(sid)}>
              <Icon name="play" /> {actions.busy ? "Resuming…" : "Resume"}
            </button>
          )}
          {running > 0 && (
            <button className="btn btn-danger" disabled={!!actions.busy} onClick={() => actions.stop(sid)}>
              <Icon name="stop" /> {actions.busy ? "Stopping…" : "Stop"}
            </button>
          )}
        </div>
      </section>
      <ActionMessage message={actions.message} />
      {(approvals.length > 0 || questions.length > 0) && <RequestList approvals={approvals} questions={questions} />}

      <Tabs label="Project sections" tabs={tabs} value={tab} onChange={(id) => open(id)}>
        {tab === "overview" && (
          <OverviewTab sid={sid} session={session} agents={agents} stages={stages} reports={reportList} onAllReports={() => open("reports")} />
        )}
        {tab === "hypotheses" &&
          (hypotheses.error && !hypotheses.data ? (
            <LoadError what="hypothesis pages" error={hypotheses.error} onRetry={hypotheses.refresh} />
          ) : hypotheses.loading ? (
            <Spinner label="Loading hypothesis pages…" />
          ) : (
            <HypothesesTab
              pages={hypotheses.data ?? []}
              selected={params.get("experiment")}
              onSelect={(id) => open("hypotheses", id ? { experiment: id } : {})}
            />
          ))}
        {tab === "library" && (
          <LibraryBrowser
            run={run}
            params={params}
            onOpen={(selection) => open("library", selection)}
            unreviewed={!session.done && session.stage_index === 0}
          />
        )}
        {tab === "reports" &&
          (reports.error && !reports.data ? (
            <LoadError what="reports" error={reports.error} onRetry={reports.refresh} />
          ) : reports.loading ? (
            <Spinner label="Loading reports…" />
          ) : reportList.length ? (
            <ReportBrowser
              groups={byStage(reportList)}
              selected={params.get("report") && `${run}/${params.get("report")}`}
              onSelect={(r) => open("reports", r ? { report: r.path } : {})}
              onChanged={reports.refresh}
            />
          ) : (
            <div className="panel">
              <Empty title="No reports yet">The first one appears when the current stage finishes writing it.</Empty>
            </div>
          ))}
        {tab === "files" && (
          <FilesBrowser run={run} selected={params.get("file")} onSelect={(path) => open("files", path ? { file: path } : {})} />
        )}
        {tab === "terminal" &&
          (shownAgent ? (
            <div className="stack">
              {agents.length > 1 && (
                <label className="inline-field">
                  <span>Agent</span>
                  <select value={shownAgent.agent_id} onChange={(e) => open("terminal", { agent: e.target.value }, true)}>
                    {agents.map((a) => (
                      <option key={a.agent_id} value={a.agent_id}>
                        {a.agent_id} ({roleLabel(a.role)}
                        {a.alive ? ", running" : ""})
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <AgentConsole key={shownAgent.agent_id} sid={sid} agent={shownAgent} />
            </div>
          ) : (
            <Empty title="This project has no agents" />
          ))}
        {tab === "activity" && (
          <Panel title="Activity" subtitle="Newest first">
            <ActivityTimeline
              events={events}
              agents={session.agents ?? {}}
              loading={recorded.loading}
              status={live.length ? (connection === "connected" ? "Live" : "Reconnecting…") : "From recorded logs"}
            />
          </Panel>
        )}
        {tab === "usage" && <ProjectUsageTab sid={sid} />}
        {tab === "settings" && (
          <ProjectSettingsTab
            sid={sid}
            session={session}
            onLaunched={(aid) => open("terminal", { agent: aid })}
            onArchive={async () => (await actions.archive(sid)) && navigate("/projects")}
          />
        )}
      </Tabs>
    </div>
  );
}
