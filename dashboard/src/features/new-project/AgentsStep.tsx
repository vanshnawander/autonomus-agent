import { Icon } from "@/components/Icon";
import { CliCard } from "@/features/setup/CliCard";
import { cliLabel, ROLE_HELP, ROLE_OPTIONS, roleLabel } from "@/lib/format";
import { previewPipeline } from "./brief";
import type { Wizard } from "./useWizard";

export function AgentsStep({ w }: { w: Wizard }) {
  const unused = ROLE_OPTIONS.find((r) => !w.agents.some((a) => a.role === r));
  return (
    <div className="stack">
      <fieldset className="field">
        <legend className="field-label">Agent CLI for the whole project</legend>
        <div className="cli-grid">
          {w.clis.map((cli) => (
            <CliCard
              key={cli.name}
              cli={cli}
              isDefault={cli.name === w.serverDefault}
              selected={cli.name === w.defaultCli}
              onSelect={() => w.setCliChoice(cli.name)}
            />
          ))}
        </div>
      </fieldset>
      <fieldset className="field">
        <legend className="field-label">Agents</legend>
        <p className="field-help">Runs in this order: {previewPipeline(w.agents).join(", ")}</p>
        <ul className="agent-editor">
          {w.agents.map((agent, i) => {
            const info = w.cliInfo(agent.agent_cli);
            return (
              <li key={i}>
                <label className="field">
                  <span className="field-label">Role</span>
                  <select value={agent.role} onChange={(e) => w.updateAgent(i, { role: e.target.value })}>
                    {ROLE_OPTIONS.map((role) => (
                      <option key={role} value={role}>
                        {roleLabel(role)}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="field">
                  <span className="field-label">Agent ID</span>
                  <input value={agent.agent_id} onChange={(e) => w.updateAgent(i, { agent_id: e.target.value })} className="mono" />
                </label>
                <label className="field">
                  <span className="field-label">CLI</span>
                  <select value={agent.agent_cli ?? ""} onChange={(e) => w.updateAgent(i, { agent_cli: e.target.value || null })}>
                    <option value="">Same as project ({cliLabel(w.defaultCli)})</option>
                    {w.clis.map((c) => (
                      <option key={c.name} value={c.name} disabled={!c.installed}>
                        {c.display_name}
                        {c.installed ? "" : " (not installed)"}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="field">
                  <span className="field-label">Model</span>
                  <input
                    value={agent.model ?? ""}
                    onChange={(e) => w.updateAgent(i, { model: e.target.value })}
                    placeholder={info?.default_model ?? "CLI default"}
                    title={info?.model_hint}
                    className="mono"
                  />
                </label>
                <label className="field agent-extra">
                  <span className="field-label">Extra instruction</span>
                  <input
                    value={agent.extra_prompt ?? ""}
                    onChange={(e) => w.updateAgent(i, { extra_prompt: e.target.value })}
                    placeholder={`Optional. ${ROLE_HELP[agent.role] ?? ""}`}
                  />
                </label>
                <button
                  className="btn btn-sm btn-ghost btn-icon"
                  onClick={() => w.setAgents(w.agents.filter((_, n) => n !== i))}
                  aria-label={`Remove ${agent.agent_id || "agent"}`}
                >
                  <Icon name="trash" />
                </button>
              </li>
            );
          })}
        </ul>
        {unused && (
          <button className="btn btn-sm" onClick={() => w.setAgents([...w.agents, { agent_id: unused, role: unused }])}>
            <Icon name="plus" /> Add agent
          </button>
        )}
      </fieldset>
    </div>
  );
}
