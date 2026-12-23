import { PRESETS } from "@/lib/presets";
import type { Wizard } from "./useWizard";

export function BasicsStep({ w }: { w: Wizard }) {
  return (
    <div className="stack">
      <label className="field">
        <span className="field-label">Research topic</span>
        <input
          data-autofocus
          value={w.topic}
          onChange={(e) => w.setTopic(e.target.value)}
          placeholder="For example: what representation spaces reveal about model merging"
        />
        <span className="field-help">Names the project and opens the brief.</span>
      </label>
      <fieldset className="field">
        <legend className="field-label">Template</legend>
        <div className="choice-row">
          {PRESETS.map((p) => (
            <label key={p.id} className="choice">
              <input type="radio" name="preset" checked={w.preset.id === p.id} onChange={() => w.applyPreset(p.id)} />
              <span>
                <strong>{p.label}</strong>
                <small>{p.description}</small>
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      <div className="form-grid">
        <label className="field">
          <span className="field-label">Project ID</span>
          <input value={w.sid} onChange={(e) => w.setSidEdited(e.target.value)} className="mono" aria-invalid={!w.sidValid} />
          {w.sidEdited !== null && (
            <button className="link-btn" onClick={() => w.setSidEdited(null)}>
              Use the automatic ID
            </button>
          )}
        </label>
        <label className="field">
          <span className="field-label">Workspace folder in runs/</span>
          <input value={w.workspace} onChange={(e) => w.setWorkspaceEdited(e.target.value)} className="mono" />
          {w.workspaceEdited !== null && (
            <button className="link-btn" onClick={() => w.setWorkspaceEdited(null)}>
              Match the project ID
            </button>
          )}
        </label>
      </div>
    </div>
  );
}
