import { useState } from "react";
import { Icon } from "@/components/Icon";
import { ActionMessage } from "@/components/ui";
import { useAction } from "@/hooks/useAction";
import { apiClient } from "@/lib/api";
import type { AgentRow, FeedbackMode } from "@/lib/types";

const MODES: { mode: FeedbackMode; label: string; help: string }[] = [
  { mode: "context", label: "Guide the next step", help: "The controller reads it before its next decision. The terminal isn't touched." },
  { mode: "immediate", label: "Type it now", help: "Typed into the terminal right away, followed by Enter." },
  { mode: "interrupt", label: "Interrupt, then type", help: "Presses Ctrl-C first, then types your message." },
];

/** Message to an agent, with a choice of how it is delivered. */
export function FeedbackForm({ agent }: { agent: Pick<AgentRow, "session_id" | "agent_id" | "alive"> }) {
  const [text, setText] = useState("");
  const [mode, setMode] = useState<FeedbackMode>("context");
  const { busy, message, run } = useAction();

  const send = async () => {
    if (!text.trim() || busy) return;
    const saved = mode === "context" || !agent.alive;
    const ok = await run(
      "send",
      () => apiClient.sendFeedback(agent.session_id, text.trim(), agent.agent_id, mode),
      saved ? "Saved for the next step." : "Typed into the terminal.",
    );
    if (ok) setText("");
  };

  return (
    <div className="stack">
      <label className="field">
        <span className="field-label">Message to {agent.agent_id}</span>
        <textarea
          data-autofocus
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={3}
          placeholder="For example: use the conda Python for every command, and save raw search results."
          onKeyDown={(e) => e.key === "Enter" && (e.metaKey || e.ctrlKey) && send()}
        />
      </label>
      <fieldset className="choice-row">
        <legend className="sr-only">How to deliver it</legend>
        {MODES.map((m) => (
          <label key={m.mode} className="choice">
            <input type="radio" name={`mode-${agent.agent_id}`} checked={mode === m.mode} onChange={() => setMode(m.mode)} />
            <span>
              <strong>{m.label}</strong>
              <small>{m.help}</small>
            </span>
          </label>
        ))}
      </fieldset>
      <div className="form-actions">
        <button className="btn btn-primary" onClick={send} disabled={!text.trim() || !!busy}>
          <Icon name="send" /> {busy ? "Sending…" : "Send message"}
        </button>
        {!agent.alive && mode !== "context" && <span className="muted small">The agent isn't running, so this is saved for its next step.</span>}
        <ActionMessage message={message} />
      </div>
    </div>
  );
}
