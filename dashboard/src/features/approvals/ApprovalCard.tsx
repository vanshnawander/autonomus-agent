import { useState } from "react";
import { Link } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { ActionMessage, RiskChip } from "@/components/ui";
import { useAction } from "@/hooks/useAction";
import { apiClient } from "@/lib/api";
import { useAppData } from "@/lib/appContext";
import { describeDecision } from "@/lib/format";
import type { ApprovalItem } from "@/lib/types";
import { QuestionText } from "./QuestionText";

/** One pending approval: what will be sent, why, and the two answers. */
export function ApprovalCard({ item, showProject }: { item: ApprovalItem; showProject: boolean }) {
  const { refreshWork } = useAppData();
  const [note, setNote] = useState("");
  const { busy, message, run } = useAction();
  const d = item.decision;

  const resolve = async (approved: boolean) => {
    await run(approved ? "approve" : "deny", () =>
      apiClient.resolveApproval(item.session_id, item.id, approved, note.trim() || undefined),
    );
    refreshWork();
  };

  return (
    <article className="request">
      <header className="request-head">
        <span>
          <strong>{item.agent_id}</strong> wants your approval
          {showProject && (
            <>
              {" in "}
              <Link to={`/projects/${item.session_id}`}>{item.session_id}</Link>
            </>
          )}
        </span>
        <RiskChip risk={item.risk} />
        <Link className="btn btn-sm btn-ghost" to={`/projects/${item.session_id}?tab=terminal&agent=${item.agent_id}`}>
          <Icon name="terminal" /> Terminal
        </Link>
      </header>
      <QuestionText text={item.question} />
      {d && d.action !== "ask_human" && d.action !== "wait" && (
        <div className="request-proposal">
          <span className="muted">If you approve, this is sent once:</span>
          <strong>{describeDecision(d)}</strong>
          {d.text && (d.text.length > 60 || d.text.includes("\n")) && <pre>{d.text}</pre>}
          {d.reason && <span className="muted">Controller's reason: {d.reason}</span>}
        </div>
      )}
      <div className="request-answer">
        <label className="grow">
          <span className="sr-only">Note, recorded with your decision</span>
          <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Optional note, recorded with your decision" />
        </label>
        <button className="btn btn-ok" disabled={!!busy} onClick={() => resolve(true)}>
          <Icon name="check" /> {busy === "approve" ? "Approving…" : "Approve"}
        </button>
        <button className="btn btn-danger" disabled={!!busy} onClick={() => resolve(false)}>
          <Icon name="cross" /> {busy === "deny" ? "Denying…" : "Deny"}
        </button>
      </div>
      <ActionMessage message={message} />
    </article>
  );
}
