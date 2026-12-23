import { useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { Tabs, type TabDef } from "@/components/Tabs";
import { Chip, CliBadge, LoadError, Notice, PageHeader, Panel, Spinner } from "@/components/ui";
import { RequestList } from "@/features/approvals/RequestList";
import { useAgentAttempts, useAgentSummary } from "@/hooks/agentLogs";
import { useSession } from "@/hooks/sessions";
import { useAppData } from "@/lib/appContext";
import { agentStatusLabel, agentStatusTone, fmtBytes, fmtDateTime, roleLabel } from "@/lib/format";
import type { AgentStateResponse } from "@/lib/types";
import { AgentConsole } from "./AgentConsole";
import { ActionsTab, DecisionsTab, FeedbackTab } from "./HistoryTabs";
import { OutputTab, ReplayTab } from "./ScreenTabs";

const RECORDED = { output: OutputTab, replay: ReplayTab, decisions: DecisionsTab, actions: ActionsTab, feedback: FeedbackTab };
type TabId = "terminal" | "summary" | keyof typeof RECORDED;

const TABS: TabDef<TabId>[] = [
  { id: "terminal", label: "Terminal" },
  { id: "summary", label: "Summary" },
  { id: "output", label: "Output log" },
  { id: "replay", label: "Screen replay" },
  { id: "decisions", label: "Decisions" },
  { id: "actions", label: "Keystrokes" },
  { id: "feedback", label: "Feedback" },
];

/** Full record of one agent: live terminal plus every recorded attempt. */
export function AgentPage() {
  const { sid = "", aid = "" } = useParams();
  const app = useAppData();
  const { session, error, refresh } = useSession(sid);
  const [params, setParams] = useSearchParams();
  const agent = session?.agents?.[aid];
  const tab = TABS.find((t) => t.id === params.get("tab"))?.id ?? "terminal";
  const mine = (x: { session_id: string; agent_id: string }) => x.session_id === sid && x.agent_id === aid;
  const approvals = app.approvals.filter(mine);
  const questions = app.questions.filter(mine);

  return (
    <div className="page">
      <PageHeader
        title={aid}
        crumbs={[
          { label: "Projects", to: "/projects" },
          { label: sid, to: `/projects/${sid}` },
        ]}
        description={agent && `${agent.kind === "auxiliary" ? "Side task, " : ""}${roleLabel(agent.role)}`}
        meta={
          agent && (
            <>
              <Chip tone={agentStatusTone(agent)} dot={agent.alive}>
                {agentStatusLabel(agent)}
              </Chip>
              <CliBadge cli={agent.agent_cli ?? session?.agent_cli} />
              {agent.model && <span className="muted small mono">{agent.model}</span>}
            </>
          )
        }
      />
      {!session ? (
        error ? (
          <LoadError what="this agent" error={error} onRetry={refresh} />
        ) : (
          <Spinner label="Loading agent…" />
        )
      ) : !agent ? (
        <Notice tone="bad" title={`${aid} isn't part of ${sid}`} />
      ) : (
        <>
          {(approvals.length > 0 || questions.length > 0) && <RequestList approvals={approvals} questions={questions} />}
          <Tabs label="Agent record" tabs={TABS} value={tab} onChange={(id) => setParams(id === "terminal" ? {} : { tab: id }, { replace: true })}>
            {tab === "terminal" ? (
              <AgentConsole key={aid} sid={sid} agent={agent} />
            ) : tab === "summary" ? (
              <SummaryTab sid={sid} agent={agent} />
            ) : (
              <RecordedTab key={tab} sid={sid} aid={aid} tab={tab} />
            )}
          </Tabs>
        </>
      )}
    </div>
  );
}

/** Recorded tabs share an attempt picker: every retry or revision is its own attempt. */
function RecordedTab({ sid, aid, tab }: { sid: string; aid: string; tab: keyof typeof RECORDED }) {
  const attempts = useAgentAttempts(sid, aid);
  const [attemptId, setAttemptId] = useState<string | undefined>();
  const View = RECORDED[tab];
  return (
    <div className="stack">
      <label className="inline-field">
        <span>Attempt</span>
        <select value={attemptId ?? ""} onChange={(e) => setAttemptId(e.target.value || undefined)}>
          <option value="">Latest</option>
          {(attempts.data ?? []).map((a) => (
            <option key={a.attempt_id} value={a.attempt_id}>
              {Number(a.attempt_id)} ({fmtBytes(Object.values(a.files).reduce((x, y) => x + y, 0))})
            </option>
          ))}
        </select>
      </label>
      <View sid={sid} aid={aid} attemptId={attemptId} />
    </div>
  );
}

function SummaryTab({ sid, agent }: { sid: string; agent: AgentStateResponse }) {
  const summary = useAgentSummary(sid, agent.agent_id);
  return (
    <Panel>
      <dl className="facts">
        <dt>Result</dt>
        <dd>{summary.data?.summary || "No summary yet. One is written when the agent finishes a stage."}</dd>
        <dt>Attempts</dt>
        <dd>
          {agent.attempt_count ?? 0}
          {agent.retry_count ? `, ${agent.retry_count} of them automatic retries` : ""}
        </dd>
        <dt>Started</dt>
        <dd>{fmtDateTime(agent.started_at) || "Not yet"}</dd>
        <dt>Finished</dt>
        <dd>{fmtDateTime(agent.finished_at) || "Not yet"}</dd>
        <dt>Resumable conversation</dt>
        <dd>{agent.cli_session_id ? <code>{agent.cli_session_id}</code> : "None recorded. A restart begins a new conversation."}</dd>
      </dl>
    </Panel>
  );
}
