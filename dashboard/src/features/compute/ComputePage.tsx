import { Chip, Empty, LoadError, PageHeader, Panel, Spinner } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { apiClient } from "@/lib/api";
import type { ServerEntry } from "@/lib/types";
import { MachineMeters } from "./MachineMeters";

function ServerCard({ server }: { server: ServerEntry }) {
  return (
    <Panel
      title={server.name}
      subtitle={server.type}
      right={
        <>
          <Chip tone={server.enabled ? "ok" : "muted"}>{server.enabled ? "Enabled" : "Disabled"}</Chip>
          {server.allow_sync && <Chip>File sync</Chip>}
        </>
      }
    >
      <dl className="facts">
        <dt>Address</dt>
        <dd>
          <code>
            {server.user}@{server.host}:{server.port}
          </code>
        </dd>
        <dt>Sign-in</dt>
        <dd>{server.auth === "password" ? "Password, held by the server broker" : "SSH key"}</dd>
        <dt>Work folder</dt>
        <dd>
          <code>{server.workdir}</code>
        </dd>
        <dt>Limits</dt>
        <dd>
          {server.max_runtime_minutes} minutes per command{server.max_nodes ? `, ${server.max_nodes} nodes` : ""}
        </dd>
        <dt>Allowed commands</dt>
        <dd className="tag-list">
          {server.allowed_command_prefixes.map((c) => (
            <code key={c}>{c}</code>
          ))}
        </dd>
      </dl>
      {server.notes && (
        <details className="notes">
          <summary>Rules for agents using this server</summary>
          <p>{server.notes}</p>
        </details>
      )}
    </Panel>
  );
}

export function ComputePage() {
  const servers = useAsync(() => apiClient.listServers(), "servers", 60000);
  return (
    <div className="page">
      <PageHeader title="Compute" description="Where experiments can run: this machine and the remote servers agents may use." />
      <Panel title="This machine">
        <MachineMeters />
      </Panel>
      <h2 className="section-title">Remote servers</h2>
      {servers.error && <LoadError what="remote servers" error={servers.error} onRetry={servers.refresh} />}
      {servers.loading ? (
        <Spinner label="Loading servers…" />
      ) : servers.data?.length ? (
        <>
          <div className="card-grid">
            {servers.data.map((s) => (
              <ServerCard key={s.name} server={s} />
            ))}
          </div>
          <p className="muted small">Servers are defined in servers.json on this machine. Addresses, limits and passwords are changed there, never in the browser.</p>
        </>
      ) : (
        !servers.error && (
          <div className="panel">
            <Empty title="No remote servers">Copy servers.example.json to servers.json to let experiments use one.</Empty>
          </div>
        )
      )}
    </div>
  );
}
