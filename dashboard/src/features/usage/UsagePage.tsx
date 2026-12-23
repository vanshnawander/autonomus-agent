import { Link } from "react-router-dom";
import { DataTable } from "@/components/DataTable";
import { Empty, LoadError, PageHeader, Panel, Spinner } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { apiClient } from "@/lib/api";
import { tokenColumns } from "./tokenColumns";
import { UsageFigures } from "./UsageFigures";

/** Tokens over all projects. */
export function UsagePage() {
  const usage = useAsync(() => apiClient.usage(), "usage", 15000);
  const projects = (usage.data?.projects ?? []).filter((p) => p.total.requests > 0 || p.controller.requests > 0);
  return (
    <div className="page">
      <PageHeader title="Usage" description="Tokens used by Claude Code agents, their subagents and the controller. Other CLIs don't report theirs." />
      {usage.error && !usage.data ? (
        <LoadError what="token usage" error={usage.error} onRetry={usage.refresh} />
      ) : !usage.data ? (
        <Spinner label="Counting tokens…" />
      ) : (
        <div className="stack">
          <UsageFigures total={usage.data.total} controller={usage.data.controller} assistant={usage.data.assistant} />
          <Panel title="By project" subtitle="Open a project for its agents, subagents and models" flush>
            {projects.length ? (
              <DataTable
                caption="Tokens by project"
                columns={[
                  {
                    id: "project",
                    header: "Project",
                    className: "cell-main",
                    sort: (p) => p.session_id,
                    cell: (p) => (
                      <>
                        <Link className="cell-title" to={`/projects/${p.session_id}?tab=usage`}>
                          {p.session_id}
                        </Link>
                        <span className="cell-sub">{p.models.map((m) => m.model).join(", ") || "Controller only"}</span>
                      </>
                    ),
                  },
                  ...tokenColumns<(typeof projects)[number]>((p) => p.total),
                ]}
                rows={projects}
                rowKey={(p) => p.session_id}
                initialSort={{ id: "output", desc: true }}
              />
            ) : (
              <Empty title="No tokens recorded yet" />
            )}
          </Panel>
        </div>
      )}
    </div>
  );
}
