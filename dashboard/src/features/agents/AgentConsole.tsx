import { useState } from "react";
import { Link } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { ActionMessage, Chip, CliBadge, Panel } from "@/components/ui";
import { useLiveTerminal } from "@/hooks/streams";
import { useAction } from "@/hooks/useAction";
import { useAgentActions } from "@/hooks/useAgentActions";
import { apiClient } from "@/lib/api";
import { agentStatusLabel, agentStatusTone, roleLabel, stripAnsi } from "@/lib/format";
import type { AgentStateResponse } from "@/lib/types";
import { DecisionLine } from "./DecisionLine";
import { FeedbackForm } from "./FeedbackForm";
import { Terminal } from "./Terminal";

/** Live terminal of one agent with direct input, process controls and messages. */
export function AgentConsole({ sid, agent }: { sid: string; agent: AgentStateResponse }) {
  const aid = agent.agent_id;
  const ref = { session_id: sid, agent_id: aid };
  const isLive = agent.alive === true;
  const live = useLiveTerminal(sid, aid, isLive);
  const screen = stripAnsi(live || agent.visible_screen || "");
  const [line, setLine] = useState("");
  const input = useAction();
  const process = useAgentActions();
  const paused = agent.status === "paused";

  const send = (name: string, body: { type: string; text?: string; key?: string }) =>
    input.run(name, () => apiClient.forceInput(sid, aid, body));
  const sendLine = async () => {
    if (line && (await send("line", { type: "send_line", text: line }))) setLine("");
  };

  return (
    <div className="stack">
      <section className="panel is-flush">
        <header className="console-head">
          <span className="console-title">
            <strong>{aid}</strong>
            <span className="muted">{roleLabel(agent.role)}</span>
            <CliBadge cli={agent.agent_cli} />
            <Chip tone={agentStatusTone(agent)} dot={isLive}>
              {agentStatusLabel(agent)}
            </Chip>
          </span>
          <span className="console-controls">
            {isLive && (
              <>
                <button className="btn btn-sm" onClick={() => (paused ? process.unpause(ref) : process.pause(ref))} disabled={process.busy}>
                  <Icon name={paused ? "play" : "pause"} /> {paused ? "Continue" : "Pause"}
                </button>
                <button className="btn btn-sm btn-danger" onClick={() => process.stop(ref)} disabled={process.busy}>
                  <Icon name="stop" /> Stop
                </button>
              </>
            )}
            <button className="btn btn-sm" onClick={() => process.restart(ref)} disabled={process.busy}>
              <Icon name="retry" /> Restart
            </button>
            <Link className="btn btn-sm btn-ghost" to={`/projects/${sid}/agents/${aid}?tab=summary`}>
              Full record <Icon name="chevron" />
            </Link>
          </span>
        </header>
        <Terminal
          text={screen}
          title={isLive ? "Live terminal" : "Last screen, not running"}
          live={isLive}
          empty={isLive ? "Connecting to the terminal…" : "Not running. The full record has its recorded output."}
        />
        <fieldset className="console-input" disabled={!isLive || !!input.busy}>
          <legend className="sr-only">Type into the terminal</legend>
          <input
            value={line}
            onChange={(e) => setLine(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && sendLine()}
            aria-label="Line to type into the terminal"
            placeholder={isLive ? "Type a line, then press Enter" : "Available while the agent runs"}
            className="mono"
          />
          <button className="btn btn-sm" onClick={sendLine} disabled={!line}>
            Send
          </button>
          <button className="btn btn-sm" onClick={() => send("enter", { type: "press_key", key: "enter" })} aria-label="Press Enter">
            Enter
          </button>
          <button className="btn btn-sm" onClick={() => send("escape", { type: "press_key", key: "escape" })} aria-label="Press Escape">
            Esc
          </button>
          <button className="btn btn-sm btn-danger" onClick={() => send("ctrlc", { type: "send_ctrl_c" })} aria-label="Press Control C to interrupt">
            Ctrl-C
          </button>
        </fieldset>
      </section>
      <ActionMessage message={input.message ?? process.message} />
      <Panel>
        <FeedbackForm agent={{ ...ref, alive: agent.alive }} />
      </Panel>
      {agent.last_decision && (
        <Panel title="Controller's latest decision">
          <DecisionLine decision={agent.last_decision} />
        </Panel>
      )}
    </div>
  );
}
