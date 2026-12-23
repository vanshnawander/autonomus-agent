import { Icon } from "@/components/Icon";
import { PageHeader, Panel } from "@/components/ui";
import { useAppData } from "@/lib/appContext";
import { CliCard } from "./CliCard";
import { SetupChecklist } from "./SetupChecklist";

export function SetupPage() {
  const { setup } = useAppData();
  return (
    <div className="page page-narrow">
      <PageHeader
        title="Setup"
        description="What the server needs before a project can start."
        actions={
          <button className="btn" onClick={setup.refresh}>
            <Icon name="retry" /> Check again
          </button>
        }
      />
      <Panel title="Readiness">
        <SetupChecklist defaultCli={setup.clis.defaultCli} />
      </Panel>
      <Panel title="Agent CLIs" subtitle="The coding agents this server can run. Change the default under Settings.">
        <div className="cli-grid">
          {setup.clis.clis.map((cli) => (
            <CliCard key={cli.name} cli={cli} isDefault={cli.name === setup.clis.defaultCli} />
          ))}
        </div>
      </Panel>
    </div>
  );
}
