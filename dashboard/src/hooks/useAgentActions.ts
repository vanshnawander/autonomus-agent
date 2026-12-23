import { apiClient } from "@/lib/api";
import { useAppData } from "@/lib/appContext";
import type { AgentRow } from "@/lib/types";
import { useAction } from "./useAction";
import { useConfirm } from "./useConfirm";

export type AgentRef = Pick<AgentRow, "session_id" | "agent_id">;

/** Process controls for one agent, usable from any screen. */
export function useAgentActions() {
  const { refreshWork } = useAppData();
  const confirm = useConfirm();
  const { busy, message, run } = useAction();

  const act = async (name: string, action: () => Promise<unknown>, success: string) => {
    await run(name, action, success);
    refreshWork();
  };

  return {
    busy: busy !== null,
    message,
    pause: (a: AgentRef) => act("pause", () => apiClient.pauseAgent(a.session_id, a.agent_id), `${a.agent_id} paused.`),
    unpause: (a: AgentRef) => act("unpause", () => apiClient.resumeAgentProcess(a.session_id, a.agent_id), `${a.agent_id} continues.`),
    stop: async (a: AgentRef) => {
      const ok = await confirm({
        title: `Stop ${a.agent_id}?`,
        body: `${a.session_id} stays at this stage until you resume it. The conversation is kept.`,
        action: "Stop agent",
        danger: true,
      });
      if (ok) await act("stop", () => apiClient.stopAgent(a.session_id, a.agent_id), `${a.agent_id} stopped.`);
    },
    restart: async (a: AgentRef) => {
      const ok = await confirm({
        title: `Restart ${a.agent_id}?`,
        body: "Its process is stopped and started again. The earlier conversation is resumed when the CLI supports it.",
        action: "Restart agent",
      });
      if (ok) await act("restart", () => apiClient.restartAgent(a.session_id, a.agent_id), `${a.agent_id} restarted.`);
    },
  };
}
