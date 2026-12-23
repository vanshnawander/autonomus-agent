import { SetupChecklist } from "@/features/setup/SetupChecklist";
import { useAppData } from "@/lib/appContext";
import { cliLabel, roleLabel } from "@/lib/format";
import type { ApprovalMode } from "@/lib/types";
import type { Wizard } from "./useWizard";

const MODES: { mode: ApprovalMode; label: string; help: string }[] = [
  { mode: "autonomous", label: "Autonomous", help: "The controller answers low- and medium-risk prompts so the project keeps moving." },
  { mode: "manual", label: "Manual", help: "Medium-risk prompts, such as installing packages, wait for you too." },
];

export function ReviewStep({ w }: { w: Wizard }) {
  const { online } = useAppData();
  return (
    <div className="stack">
      <fieldset className="field">
        <legend className="field-label">Approvals</legend>
        <div className="choice-row">
          {MODES.map((m) => (
            <label key={m.mode} className="choice">
              <input type="radio" name="approval" checked={w.approvalMode === m.mode} onChange={() => w.setApprovalMode(m.mode)} />
              <span>
                <strong>{m.label}</strong>
                <small>{m.help}</small>
              </span>
            </label>
          ))}
        </div>
        <p className="field-help">High-risk actions, such as deleting data, pushing, publishing or touching secrets, wait for you in both modes.</p>
      </fieldset>
      <dl className="facts">
        <dt>Project</dt>
        <dd>
          <code>{w.sid}</code> in <code>runs/{w.workspace}</code>
        </dd>
        {w.topic && (
          <>
            <dt>Topic</dt>
            <dd>{w.topic}</dd>
          </>
        )}
        <dt>Agents</dt>
        <dd>
          {w.agents
            .map((a) => `${roleLabel(a.role)} (${cliLabel(a.agent_cli ?? w.defaultCli)}${a.model ? `, ${a.model}` : ""})`)
            .join(", ")}
        </dd>
      </dl>
      <div className="field">
        <span className="field-label">Server readiness</span>
        <SetupChecklist defaultCli={w.defaultCli} onlyProblems />
        {w.controllerMissing && <p className="inline-error">Autonomous mode needs a working controller. Fix it or choose Manual.</p>}
        {w.failures.length > 0 && !w.controllerMissing && (
          <label className="check">
            <input type="checkbox" checked={w.acknowledged} onChange={(e) => w.setAcknowledged(e.target.checked)} />
            Start anyway. Some agents may fail because of these problems.
          </label>
        )}
        {!online && <p className="inline-error">The orchestrator is offline.</p>}
      </div>
    </div>
  );
}
