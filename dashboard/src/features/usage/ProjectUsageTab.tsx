import { DataTable } from "@/components/DataTable";
import { Empty, LoadError, Panel, Spinner } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { apiClient } from "@/lib/api";
import { roleLabel } from "@/lib/format";
import { tokenColumns } from "./tokenColumns";
import { UsageFigures } from "./UsageFigures";

/** Tokens of one project by agent, subagent and model. */
export function ProjectUsageTab({ sid }: { sid: string }) {
  const usage = useAsync(() => apiClient.sessionUsage(sid), `usage:${sid}`, 10000);
  if (usage.error && !usage.data) return <LoadError what="token usage" error={usage.error} onRetry={usage.refresh} />;
  if (!usage.data) return <Spinner label="Counting tokens…" />;
  const { agents, models, total, controller, assistant } = usage.data;
  const used = agents.filter((a) => a.total.requests > 0);
  const subagents = agents.flatMap((a) => a.rows.filter((r) => r.subagent).map((r) => ({ ...r, agent_id: a.agent_id })));
  const untracked = agents.filter((a) => !a.tracked);
  return (
    <div className="stack">
      <UsageFigures total={total} controller={controller.total} assistant={assistant.total} />
      <Panel title="By agent" subtitle="Each agent's own work and its subagents together" flush>
        {used.length ? (
          <DataTable
            caption="Tokens by agent"
            columns={[
              {
                id: "agent",
                header: "Agent",
                className: "cell-main",
                sort: (a) => a.agent_id,
                cell: (a) => (
                  <>
                    <span className="cell-title">{a.agent_id}</span>
                    <span className="cell-sub">{roleLabel(a.role)}</span>
                  </>
                ),
              },
              ...tokenColumns<(typeof used)[number]>((a) => a.total),
            ]}
            rows={used}
            rowKey={(a) => a.agent_id}
            initialSort={{ id: "output", desc: true }}
          />
        ) : (
          <Empty title="No tokens recorded yet">They appear as soon as a Claude Code agent answers.</Empty>
        )}
      </Panel>
      {models.length > 0 && (
        <Panel title="By model" flush>
          <DataTable
            caption="Tokens by model"
            columns={[
              { id: "model", header: "Model", className: "cell-main", sort: (m) => m.model, cell: (m) => <code>{m.model}</code> },
              ...tokenColumns<(typeof models)[number]>((m) => m),
            ]}
            rows={models}
            rowKey={(m) => m.model}
            initialSort={{ id: "output", desc: true }}
          />
        </Panel>
      )}
      {subagents.length > 0 && (
        <Panel title={`Subagents (${new Set(subagents.map((s) => s.source)).size})`} flush>
          <DataTable
            caption="Tokens by subagent"
            columns={[
              {
                id: "task",
                header: "Task",
                className: "cell-main",
                sort: (s) => s.subagent ?? "",
                cell: (s) => (
                  <>
                    <span className="cell-title">{s.subagent}</span>
                    <span className="cell-sub">
                      for {s.agent_id}, {s.model}
                    </span>
                  </>
                ),
              },
              ...tokenColumns<(typeof subagents)[number]>((s) => s),
            ]}
            rows={subagents}
            rowKey={(s) => `${s.source}/${s.model}`}
            initialSort={{ id: "output", desc: true }}
          />
        </Panel>
      )}
      {untracked.length > 0 && (
        <p className="muted">Not counted: {untracked.map((a) => a.agent_id).join(", ")}. Only Claude Code reports its token usage.</p>
      )}
    </div>
  );
}
