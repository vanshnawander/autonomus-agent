import { useState } from "react";
import { Empty, LoadError, PageHeader, SearchField, Segmented, Spinner } from "@/components/ui";
import { useAppData } from "@/lib/appContext";
import { cliLabel, roleLabel } from "@/lib/format";
import type { AgentRow } from "@/lib/types";
import { AgentsTable } from "./AgentsTable";

type Filter = "all" | "running" | "waiting" | "error";

const TEST: Record<Filter, (a: AgentRow) => boolean> = {
  all: () => true,
  running: (a) => !!a.alive,
  waiting: (a) => !!a.attention,
  error: (a) => a.status === "error",
};

export function AgentsPage() {
  const { agents } = useAppData();
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const needle = query.trim().toLowerCase();
  const matching = (agents.data ?? []).filter((a) =>
    `${a.agent_id} ${a.session_id} ${roleLabel(a.role)} ${cliLabel(a.agent_cli)} ${a.model ?? ""}`.toLowerCase().includes(needle),
  );
  const rows = matching.filter(TEST[filter]);
  const option = (value: Filter, label: string) => ({ value, label, count: matching.filter(TEST[value]).length });

  return (
    <div className="page">
      <PageHeader title="Agents" description="Every agent in every project. Pause, stop, restart or message one without opening its project." />
      <div className="toolbar">
        <SearchField label="Search agents" value={query} onChange={setQuery} placeholder="Search by agent, project, role, CLI or model" />
        <Segmented
          label="Filter by state"
          value={filter}
          onChange={setFilter}
          options={[option("all", "All"), option("running", "Running"), option("waiting", "Needs you"), option("error", "Failed")]}
        />
      </div>
      {agents.error && <LoadError what="agents" error={agents.error} onRetry={agents.refresh} />}
      {agents.loading ? (
        <Spinner label="Loading agents…" />
      ) : agents.data ? (
        <div className="panel is-flush">
          {rows.length ? (
            <AgentsTable agents={rows} showProject />
          ) : agents.data.length ? (
            <Empty title="No agents match">Change the search text or the filter.</Empty>
          ) : (
            <Empty title="No agents yet">Agents appear when a project starts.</Empty>
          )}
        </div>
      ) : null}
    </div>
  );
}
