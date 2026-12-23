import { Link } from "react-router-dom";
import { Empty, Panel } from "@/components/ui";
import { AgentsTable } from "@/features/agents/AgentsTable";
import { RecentReports } from "@/features/reports/RecentReports";
import type { PipelineGroup } from "@/lib/pipeline";
import type { AgentStateResponse, ReportEntry, SessionResponse } from "@/lib/types";
import { PipelineStepper } from "./PipelineStepper";

export function OverviewTab({
  sid,
  session,
  agents,
  stages,
  reports,
  onAllReports,
}: {
  sid: string;
  session: SessionResponse;
  agents: AgentStateResponse[];
  stages: PipelineGroup[];
  reports: ReportEntry[];
  onAllReports: () => void;
}) {
  const running = agents.filter((a) => a.alive).length;
  return (
    <div className="stack">
      <Panel title="Pipeline" subtitle="A critic, then an acceptance reviewer, checks every stage">
        <PipelineStepper stages={stages} reports={reports} />
      </Panel>
      <Panel
        title="Latest reports"
        flush
        right={
          reports.length > 0 && (
            <button className="btn btn-sm btn-ghost" onClick={onAllReports}>
              All reports ({reports.length})
            </button>
          )
        }
      >
        {reports.length ? <RecentReports reports={reports.slice(0, 4)} /> : <Empty title="No reports yet">Each stage ends with one.</Empty>}
      </Panel>
      <Panel
        title="Agents"
        subtitle={`${running} running of ${agents.length}`}
        flush
        right={
          <Link className="btn btn-sm btn-ghost" to={`/projects/${sid}?tab=settings`}>
            Start a side task
          </Link>
        }
      >
        <AgentsTable agents={agents.map((a) => ({ ...a, session_id: sid, agent_cli: a.agent_cli ?? session.agent_cli }))} />
      </Panel>
    </div>
  );
}
