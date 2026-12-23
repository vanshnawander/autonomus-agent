import { Icon } from "@/components/Icon";
import { CliBadge, LoadError, Panel, Spinner } from "@/components/ui";
import { MarkdownView } from "@/features/reports/MarkdownView";
import { useAsync } from "@/hooks/useAsync";
import { apiClient } from "@/lib/api";
import type { SessionResponse } from "@/lib/types";
import { SideTaskForm } from "./SideTaskForm";

function Brief({ sid }: { sid: string }) {
  const brief = useAsync(() => apiClient.getBrief(sid), `brief:${sid}`);
  return (
    <Panel title="Project brief" subtitle={brief.data?.path ?? "PROJECT_BRIEF.md"}>
      {brief.error ? (
        <LoadError what="the brief" error={brief.error} onRetry={brief.refresh} />
      ) : brief.data ? (
        <div className="brief">
          <MarkdownView text={brief.data.content} />
        </div>
      ) : (
        <Spinner label="Loading brief…" />
      )}
    </Panel>
  );
}

export function ProjectSettingsTab({
  sid,
  session,
  onLaunched,
  onArchive,
}: {
  sid: string;
  session: SessionResponse;
  onLaunched: (aid: string) => void;
  onArchive: () => void;
}) {
  return (
    <div className="stack">
      <Panel title="Details">
        <dl className="facts">
          <dt>Project ID</dt>
          <dd>
            <code>{sid}</code>
          </dd>
          <dt>Default CLI</dt>
          <dd>
            <CliBadge cli={session.agent_cli} />
          </dd>
          <dt>Approvals</dt>
          <dd>
            {session.approval_mode === "autonomous"
              ? "Autonomous: the controller answers low- and medium-risk prompts. High-risk actions wait for you."
              : "Manual: medium- and high-risk actions wait for you."}
          </dd>
          {session.workspace && (
            <>
              <dt>Workspace</dt>
              <dd>
                <code>{session.workspace}</code>
              </dd>
            </>
          )}
        </dl>
      </Panel>
      <Panel title="Start a side task" subtitle="An extra agent for a one-off job. It works next to the pipeline and doesn't change its order.">
        <SideTaskForm sid={sid} defaultCli={session.agent_cli ?? "claude-code"} onLaunched={onLaunched} />
      </Panel>
      <Brief sid={sid} />
      <Panel title="Archive project" subtitle="Stops its agents and takes it off every project list. Files, reports and logs stay on disk, and you can restore it later.">
        <button className="btn btn-danger" onClick={onArchive}>
          <Icon name="archive" /> Archive project
        </button>
      </Panel>
    </div>
  );
}
