import { useState } from "react";
import { Link } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { ActionMessage } from "@/components/ui";
import { useAction } from "@/hooks/useAction";
import { apiClient } from "@/lib/api";
import { useAppData } from "@/lib/appContext";
import { roleLabel } from "@/lib/format";
import type { AgentRow } from "@/lib/types";
import { QuestionText } from "./QuestionText";

/** A question an agent (or the controller on its behalf) asked a person. */
export function QuestionCard({ agent, showProject }: { agent: AgentRow; showProject: boolean }) {
  const { refreshWork } = useAppData();
  const [reply, setReply] = useState("");
  const { busy, message, run } = useAction();

  const send = async () => {
    if (!reply.trim() || busy) return;
    const ok = await run(
      "send",
      () => apiClient.sendFeedback(agent.session_id, reply.trim(), agent.agent_id, "immediate"),
      agent.alive ? "Reply typed into the terminal." : "Saved. The agent reads it when it starts again.",
    );
    if (ok) setReply("");
    refreshWork();
  };

  return (
    <article className="request">
      <header className="request-head">
        <span>
          <strong>{agent.agent_id}</strong> <span className="muted">({roleLabel(agent.role)})</span> has a question
          {showProject && (
            <>
              {" in "}
              <Link to={`/projects/${agent.session_id}`}>{agent.session_id}</Link>
            </>
          )}
        </span>
        <Link className="btn btn-sm btn-ghost" to={`/projects/${agent.session_id}?tab=terminal&agent=${agent.agent_id}`}>
          <Icon name="terminal" /> Terminal
        </Link>
      </header>
      <QuestionText text={agent.attention ?? ""} />
      <div className="request-answer">
        <label className="grow">
          <span className="sr-only">Reply to {agent.agent_id}</span>
          <textarea
            value={reply}
            onChange={(e) => setReply(e.target.value)}
            rows={2}
            placeholder={agent.alive ? "Your answer is typed into the agent's terminal" : "The agent is not running; your answer is saved for its next start"}
            onKeyDown={(e) => e.key === "Enter" && (e.metaKey || e.ctrlKey) && send()}
          />
        </label>
        <button className="btn btn-primary" disabled={!!busy || !reply.trim()} onClick={send}>
          <Icon name="send" /> {busy ? "Sending…" : "Send reply"}
        </button>
      </div>
      <ActionMessage message={message} />
    </article>
  );
}
