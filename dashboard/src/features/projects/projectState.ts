import {
  cliLabel,
  currentStageOf,
  isControllerErrorDecision,
  roleLabel,
  splitTerminalExcerpt,
  summarizeControllerError,
  truncate,
  type Tone,
} from "@/lib/format";
import type { IconName } from "@/components/Icon";
import type { AgentStateResponse, ApprovalItem, Event, SessionResponse } from "@/lib/types";

/** Recorded events from disk, followed by anything newer from the live stream. */
export function mergeEvents(recorded: Event[] | null, live: Event[]): Event[] {
  const older = recorded ?? [];
  if (!live.length) return older;
  const firstLive = live[0].timestamp;
  const liveIds = new Set(live.map((e) => e.event_id).filter(Boolean));
  return [...older.filter((e) => e.timestamp < firstLive && !(e.event_id && liveIds.has(e.event_id))), ...live];
}

export function controllerErrorOf(session: SessionResponse, agents: AgentStateResponse[]): string | null {
  if (session.controller_error) return session.controller_error;
  const failing = agents.find((a) => a.alive && isControllerErrorDecision(a.last_decision));
  return failing?.last_decision?.reason ?? null;
}

export interface Banner {
  tone: Tone;
  icon: IconName;
  headline: string;
  detail: string;
  action: "resume" | "stop" | "review" | null;
}

/** One sentence on what the project is doing, and the action that matters now. */
export function bannerFor(session: SessionResponse, agents: AgentStateResponse[], approvals: ApprovalItem[]): Banner {
  const steps = session.pipeline?.length ?? 0;
  const stage = currentStageOf(session);
  const step = steps ? ` (step ${Math.min((session.stage_index ?? 0) + 1, steps)} of ${steps})` : "";
  const alive = agents.filter((a) => a.alive);
  const asking = agents.find((a) => a.attention);
  const stageAgent = agents.find((a) => a.kind !== "auxiliary" && a.role === stage);

  if (session.done) {
    return { tone: "ok", icon: "flag", headline: "Completed", detail: "Every stage passed its reviews. Read the results under Reports.", action: null };
  }
  if (approvals.length || asking) {
    const who = approvals[0]?.agent_id ?? asking?.agent_id;
    const question = approvals[0]?.question ?? asking?.attention ?? "";
    return {
      tone: "warn",
      icon: "question",
      headline: `${who} is waiting for you`,
      detail: truncate(splitTerminalExcerpt(question).text, 200),
      action: "review",
    };
  }
  if (alive.length) {
    const main = alive.find((a) => a.kind !== "auxiliary") ?? alive[0];
    const side = alive.length - 1;
    const error = controllerErrorOf(session, agents);
    return {
      tone: error ? "warn" : "info",
      icon: "play",
      headline: `${roleLabel(main.role)} is running${main.kind === "auxiliary" ? "" : step}`,
      detail: error
        ? `The controller is failing: ${summarizeControllerError(error)}. Agents keep working, but nobody answers their prompts until it recovers.`
        : `${main.agent_id} is working in ${cliLabel(main.agent_cli ?? session.agent_cli)}${side ? `, with ${side} side task${side === 1 ? "" : "s"}` : ""}. Nothing needs you right now.`,
      action: "stop",
    };
  }
  if (stageAgent?.status === "error") {
    return {
      tone: "bad",
      icon: "cross",
      headline: `${roleLabel(stage)} failed${step}`,
      detail: "Look at the agent's terminal and the activity log, then resume to try this stage again.",
      action: "resume",
    };
  }
  return {
    tone: "muted",
    icon: "pause",
    headline: `Stopped at ${roleLabel(stage).toLowerCase()}${step}`,
    detail: "Resume continues this stage with its earlier conversation when the CLI supports it.",
    action: "resume",
  };
}

/** Agent whose terminal is most useful: running first, then waiting, then the current stage. */
export function focusAgent(session: SessionResponse, agents: AgentStateResponse[]): AgentStateResponse | undefined {
  const stage = currentStageOf(session);
  return (
    agents.find((a) => a.alive && a.kind !== "auxiliary") ??
    agents.find((a) => a.alive) ??
    agents.find((a) => a.attention) ??
    agents.find((a) => a.kind !== "auxiliary" && a.role === stage) ??
    agents[0]
  );
}
