import type { Wizard } from "./useWizard";

export function BriefStep({ w }: { w: Wizard }) {
  return (
    <div className="brief-step">
      <div className="stack">
        <label className="field">
          <span className="field-label">Goal</span>
          <textarea value={w.goal} onChange={(e) => w.setGoal(e.target.value)} rows={5} />
          <span className="field-help">What should exist when the project is finished?</span>
        </label>
        <label className="field">
          <span className="field-label">Constraints, one per line</span>
          <textarea value={w.constraints} onChange={(e) => w.setConstraints(e.target.value)} rows={9} />
        </label>
      </div>
      <div className="field">
        <label className="field-label" htmlFor="wizard-brief">
          Project brief
        </label>
        <textarea id="wizard-brief" value={w.brief} onChange={(e) => w.setBriefEdited(e.target.value)} rows={20} className="mono" />
        <span className="field-help">
          Every agent reads this before acting.{" "}
          {w.briefEdited === null ? (
            "It follows the fields on the left until you edit it."
          ) : (
            <button className="link-btn" onClick={() => w.setBriefEdited(null)}>
              Write it from the fields again
            </button>
          )}
        </span>
      </div>
    </div>
  );
}
