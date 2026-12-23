// What was decided and sent: controller decisions, keystrokes and feedback.
import { useState } from "react";
import { Chip, Empty, LoadError, Spinner } from "@/components/ui";
import { useAgentAudit, useAgentController, useAgentFeedback } from "@/hooks/agentLogs";
import { describeDecision, fmtTime, isControllerErrorDecision, keyLabel } from "@/lib/format";
import type { ControllerDecision } from "@/lib/types";
import { DecisionLine } from "./DecisionLine";

export function DecisionsTab({ sid, aid, attemptId }: { sid: string; aid: string; attemptId?: string }) {
  const [hideWaits, setHideWaits] = useState(true);
  const q = useAgentController(sid, aid, 200, attemptId);
  if (q.error) return <LoadError what="controller decisions" error={q.error} onRetry={q.refresh} />;
  if (!q.data) return <Spinner label="Loading decisions…" />;
  const all = [...q.data].reverse();
  const list = hideWaits ? all.filter((c) => c.decision?.action !== "wait" || isControllerErrorDecision(c.decision)) : all;
  return (
    <div className="stack">
      <div className="toolbar">
        <label className="check">
          <input type="checkbox" checked={hideWaits} onChange={(e) => setHideWaits(e.target.checked)} />
          Hide “keep waiting” decisions ({all.length - list.length})
        </label>
        <span className="muted small">Newest first · last 200</span>
      </div>
      {list.length === 0 ? (
        <Empty title="No decisions to show" />
      ) : (
        <ol className="log-list">
          {list.map((c, i) => (
            <li key={i}>
              <time className="log-time">{fmtTime(c.timestamp)}</time>
              {c.decision ? <DecisionLine decision={c.decision} /> : <span className="muted">No decision recorded</span>}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

const SOURCE_LABEL: Record<string, string> = {
  controller: "Controller",
  feedback: "Your feedback",
  human: "You",
  manual: "You",
  human_approval: "Controller, after your approval",
  human_denial: "Dismissed after your denial",
  adapter: "Automatic startup answer",
};

export function ActionsTab({ sid, aid, attemptId }: { sid: string; aid: string; attemptId?: string }) {
  const q = useAgentAudit(sid, aid, 400, attemptId);
  if (q.error) return <LoadError what="keystrokes" error={q.error} onRetry={q.refresh} />;
  if (!q.data) return <Spinner label="Loading actions…" />;
  const actions = q.data.filter((a) => (a.kind ?? a.event) === "action").reverse();
  if (!actions.length) return <Empty title="No keystrokes or input were sent in this attempt" />;
  return (
    <ol className="log-list">
      {actions.map((a, i) => {
        const action = String(a.action ?? "");
        const text = typeof a.text === "string" ? a.text : null;
        const key = typeof a.key === "string" ? a.key : null;
        const source = SOURCE_LABEL[String(a.source ?? "")] ?? String(a.source ?? "Unknown");
        return (
          <li key={i}>
            <time className="log-time">{fmtTime(a.timestamp)}</time>
            <div>
              <div className="decision-line">
                <strong>
                  {describeDecision({
                    action: action as ControllerDecision["action"],
                    text,
                    key,
                    state: "thinking",
                    confidence: 1,
                    risk: "low",
                    reason: "",
                  })}
                </strong>
                <span className="muted small">by {source}</span>
              </div>
              {text && text.length > 80 && <pre>{text}</pre>}
              {key && !text && <kbd>{keyLabel(key)}</kbd>}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

const MODE_LABEL: Record<string, string> = {
  immediate: "Sent now",
  context: "Guidance for next step",
  interrupt: "Interrupted and sent",
};

export function FeedbackTab({ sid, aid, attemptId }: { sid: string; aid: string; attemptId?: string }) {
  const q = useAgentFeedback(sid, aid, attemptId);
  if (q.error) return /404|not found/i.test(q.error) ? <Empty title="No feedback was sent in this attempt" /> : <LoadError what="feedback" error={q.error} onRetry={q.refresh} />;
  if (!q.data) return <Spinner label="Loading feedback…" />;
  if (!q.data.length) return <Empty title="No feedback was sent in this attempt" />;
  return (
    <ol className="log-list">
      {[...q.data].reverse().map((f, i) => (
        <li key={i}>
          <time className="log-time">{fmtTime(f.timestamp)}</time>
          <div>
            <Chip tone={f.mode === "interrupt" ? "warn" : "info"}>{MODE_LABEL[f.mode ?? "context"] ?? f.mode}</Chip>
            <p className="prewrap">{f.message}</p>
          </div>
        </li>
      ))}
    </ol>
  );
}
