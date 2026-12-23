import { RiskChip } from "@/components/ui";
import { describeDecision, isControllerErrorDecision, summarizeControllerError } from "@/lib/format";
import type { ControllerDecision } from "@/lib/types";

/** What the controller chose to do and why. */
export function DecisionLine({ decision: d }: { decision: ControllerDecision }) {
  if (isControllerErrorDecision(d)) {
    return (
      <div className="decision">
        <span className="tone-text-bad">Controller error: {summarizeControllerError(d.reason)}</span>
        <details>
          <summary>Full error</summary>
          <pre>{d.reason}</pre>
        </details>
      </div>
    );
  }
  return (
    <div className="decision">
      <div className="decision-line">
        <strong>{describeDecision(d)}</strong>
        <RiskChip risk={d.risk} />
        <span className="muted small">
          agent looked {d.state.replace(/_/g, " ")}, {Math.round((d.confidence ?? 0) * 100)}% sure
        </span>
      </div>
      {d.reason && <p>{d.reason}</p>}
    </div>
  );
}
