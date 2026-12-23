import { Icon } from "@/components/Icon";
import { ActionMessage, Chip, LoadError, PageHeader, Panel, Spinner } from "@/components/ui";
import { useAction } from "@/hooks/useAction";
import { useAsync } from "@/hooks/useAsync";
import { useConfirm } from "@/hooks/useConfirm";
import { apiClient } from "@/lib/api";
import type { Tone } from "@/lib/format";
import type { ServiceAction, ServiceEntry } from "@/lib/types";

const STATUS: Record<ServiceEntry["status"], { tone: Tone; label: string }> = {
  ok: { tone: "ok", label: "Working" },
  degraded: { tone: "warn", label: "Partly working" },
  down: { tone: "bad", label: "Not working" },
};

function ServiceCard({ service, onChanged }: { service: ServiceEntry; onChanged: () => void }) {
  const { busy, message, run } = useAction();
  const confirm = useConfirm();
  const status = STATUS[service.status];

  const act = async (action: ServiceAction) => {
    if (action === "restart") {
      const ok = await confirm({
        title: `Restart ${service.name}?`,
        body: "It is unavailable for a few seconds. Agents using it at that moment may have to retry.",
        action: "Restart",
      });
      if (!ok) return;
    }
    let detail = "";
    await run(action, async () => {
      const result = await apiClient.runServiceAction(service.id, action);
      if (!result.ok) throw new Error(result.detail);
      detail = result.detail;
    });
    if (detail) await run("done", async () => undefined, detail);
    onChanged();
  };

  return (
    <Panel title={service.name} right={<Chip tone={status.tone} dot>{status.label}</Chip>}>
      <div className="stack">
        <p>{service.detail}</p>
        <div className="form-actions">
          {service.actions.includes("test") && (
            <button className="btn btn-sm" disabled={!!busy} onClick={() => act("test")}>
              <Icon name="check" /> {busy === "test" ? "Testing…" : "Test now"}
            </button>
          )}
          {service.actions.includes("restart") && (
            <button className="btn btn-sm" disabled={!!busy} onClick={() => act("restart")}>
              <Icon name="retry" /> {busy === "restart" ? "Restarting…" : "Restart"}
            </button>
          )}
        </div>
        <ActionMessage message={message} />
      </div>
    </Panel>
  );
}

export function ServicesPage() {
  const services = useAsync(() => apiClient.listServices(), "services", 30000);
  return (
    <div className="page">
      <PageHeader title="Services" description="What the agents depend on: search, the controller model and the LaTeX compiler." />
      {services.error && <LoadError what="services" error={services.error} onRetry={services.refresh} />}
      {services.loading ? (
        <Spinner label="Checking services…" />
      ) : (
        <div className="card-grid">
          {(services.data ?? []).map((s) => (
            <ServiceCard key={s.id} service={s} onChanged={services.refresh} />
          ))}
        </div>
      )}
    </div>
  );
}
