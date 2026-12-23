import { useState } from "react";
import { Link } from "react-router-dom";
import { DataTable, type Column } from "@/components/DataTable";
import { Dialog } from "@/components/Dialog";
import { Icon } from "@/components/Icon";
import { ActionMessage, Chip, CliBadge } from "@/components/ui";
import { useAgentActions } from "@/hooks/useAgentActions";
import { agentStatusLabel, agentStatusTone, cliLabel, fmtDateTime, fmtRelative, roleLabel } from "@/lib/format";
import type { AgentRow } from "@/lib/types";
import { FeedbackForm } from "./FeedbackForm";

const activeAt = (a: AgentRow) => a.finished_at ?? a.started_at ?? 0;

/** Agents with their process controls, for one project or for all of them. */
export function AgentsTable({ agents, showProject = false }: { agents: AgentRow[]; showProject?: boolean }) {
  const actions = useAgentActions();
  const [messaging, setMessaging] = useState<AgentRow | null>(null);

  const columns: Column<AgentRow>[] = [
    {
      id: "agent",
      header: "Agent",
      className: "cell-main",
      sort: (a) => a.agent_id,
      cell: (a) => (
        <>
          <Link className="cell-title" to={`/projects/${a.session_id}/agents/${a.agent_id}`}>
            {a.agent_id}
          </Link>
          <span className="cell-sub">
            {a.kind === "auxiliary" ? "Side task, " : ""}
            {roleLabel(a.role)}
          </span>
        </>
      ),
    },
    ...(showProject
      ? [
          {
            id: "project",
            header: "Project",
            className: "cell-project",
            sort: (a: AgentRow) => a.session_id,
            cell: (a: AgentRow) => <Link to={`/projects/${a.session_id}`}>{a.session_id}</Link>,
          },
        ]
      : []),
    {
      id: "status",
      header: "Status",
      sort: (a) => (a.attention ? 0 : a.alive ? 1 : 2),
      cell: (a) => (
        <Chip tone={agentStatusTone(a)} dot={a.alive}>
          {agentStatusLabel(a)}
        </Chip>
      ),
    },
    {
      id: "cli",
      header: "CLI",
      sort: (a) => cliLabel(a.agent_cli),
      cell: (a) => (
        <>
          <CliBadge cli={a.agent_cli} />
          {a.model && <span className="cell-sub">{a.model}</span>}
        </>
      ),
    },
    { id: "attempts", header: "Attempts", className: "cell-number hide-medium", sort: (a) => a.attempt_count ?? 0, cell: (a) => a.attempt_count ?? 0 },
    {
      id: "active",
      header: "Last active",
      className: "hide-medium",
      sort: activeAt,
      cell: (a) => (a.alive ? "now" : <time title={fmtDateTime(activeAt(a))}>{fmtRelative(activeAt(a))}</time>),
    },
    {
      id: "actions",
      header: "Actions",
      hideHeader: true,
      className: "cell-actions",
      cell: (a) => {
        const name = a.agent_id;
        return (
          <>
            {a.alive && (
              <>
                <button
                  className="btn btn-sm btn-ghost btn-icon"
                  disabled={actions.busy}
                  onClick={() => (a.status === "paused" ? actions.unpause(a) : actions.pause(a))}
                  aria-label={a.status === "paused" ? `Continue ${name}` : `Pause ${name}`}
                  title={a.status === "paused" ? "Continue" : "Pause"}
                >
                  <Icon name={a.status === "paused" ? "play" : "pause"} />
                </button>
                <button className="btn btn-sm btn-ghost btn-icon" disabled={actions.busy} onClick={() => actions.stop(a)} aria-label={`Stop ${name}`} title="Stop">
                  <Icon name="stop" />
                </button>
              </>
            )}
            {(a.attempt_count ?? 0) > 0 && (
              <button className="btn btn-sm btn-ghost btn-icon" disabled={actions.busy} onClick={() => actions.restart(a)} aria-label={`Restart ${name}`} title="Restart">
                <Icon name="retry" />
              </button>
            )}
            <button className="btn btn-sm btn-ghost btn-icon" onClick={() => setMessaging(a)} aria-label={`Message ${name}`} title="Send a message">
              <Icon name="send" />
            </button>
            <Link className="btn btn-sm" to={`/projects/${a.session_id}?tab=terminal&agent=${name}`} aria-label={`Terminal of ${name}`}>
              <Icon name="terminal" /> Terminal
            </Link>
          </>
        );
      },
    },
  ];

  return (
    <>
      <ActionMessage message={actions.message} />
      <DataTable
        caption="Agents"
        columns={columns}
        rows={agents}
        rowKey={(a) => `${a.session_id}/${a.agent_id}`}
        rowClass={(a) => (a.attention ? "is-waiting" : "")}
        initialSort={showProject ? { id: "active", desc: true } : undefined}
      />
      {messaging && (
        <Dialog label={`Message ${messaging.agent_id}`} className="message-dialog" onClose={() => setMessaging(null)}>
          <FeedbackForm agent={messaging} />
          <div className="dialog-actions">
            <button className="btn" onClick={() => setMessaging(null)}>
              Close
            </button>
          </div>
        </Dialog>
      )}
    </>
  );
}
