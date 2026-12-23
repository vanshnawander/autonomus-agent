import { Dialog } from "@/components/Dialog";
import { Icon } from "@/components/Icon";
import { AgentsStep } from "./AgentsStep";
import { BasicsStep } from "./BasicsStep";
import { BriefStep } from "./BriefStep";
import { ReviewStep } from "./ReviewStep";
import { useWizard } from "./useWizard";

const STEPS = [
  { label: "Basics", View: BasicsStep },
  { label: "Brief", View: BriefStep },
  { label: "Agents", View: AgentsStep },
  { label: "Review", View: ReviewStep },
];

/** Guided creation of a project; it starts as soon as it is created. */
export function NewProjectWizard({
  onClose,
  onCreated,
  initialPresetId,
}: {
  onClose: () => void;
  onCreated: (sid: string) => void;
  initialPresetId?: string;
}) {
  const w = useWizard(initialPresetId, onCreated);
  const last = w.step === STEPS.length - 1;
  const { View } = STEPS[w.step];
  const problem = w.issue ?? w.error;
  return (
    <Dialog labelledBy="wizard-title" className="wizard" onClose={() => !w.busy && onClose()}>
      <header className="wizard-head">
        <h2 id="wizard-title">New project</h2>
        <button onClick={onClose} className="btn btn-ghost btn-icon" aria-label="Close" disabled={w.busy}>
          <Icon name="cross" />
        </button>
      </header>
      <ol className="wizard-steps">
        {STEPS.map(({ label }, i) => (
          <li key={label}>
            <button onClick={() => w.goTo(i)} aria-current={i === w.step ? "step" : undefined} className={i < w.step ? "is-done" : ""}>
              <span>{i < w.step ? <Icon name="check" /> : i + 1}</span>
              {label}
            </button>
          </li>
        ))}
      </ol>
      <div className="wizard-body">
        <View w={w} />
      </div>
      {problem && (
        <p className="wizard-error" role="alert">
          {problem}
        </p>
      )}
      <footer className="wizard-foot">
        <button onClick={onClose} className="btn btn-ghost" disabled={w.busy}>
          Cancel
        </button>
        {w.step > 0 && (
          <button onClick={() => w.goTo(w.step - 1)} className="btn" disabled={w.busy}>
            Back
          </button>
        )}
        {last ? (
          <button onClick={w.create} disabled={w.busy || !w.canCreate} className="btn btn-primary">
            <Icon name="play" /> {w.busy ? "Starting…" : "Create and start"}
          </button>
        ) : (
          <button onClick={() => w.goTo(w.step + 1)} className="btn btn-primary">
            Continue
          </button>
        )}
      </footer>
    </Dialog>
  );
}
