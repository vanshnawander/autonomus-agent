import { apiClient, isNotFound } from "@/lib/api";
import type { AgentStateResponse, SessionResponse, SessionSummary } from "@/lib/types";
import { useAsync } from "./useAsync";

/** Every live and recorded project, newest activity first. */
export function useAllSessions() {
  return useAsync(() => apiClient.listAllSessions(), "sessions", 5000);
}

/** Pending approvals across live projects, so review requests are visible everywhere. */
export function usePendingApprovals(sessions: SessionSummary[]) {
  const ids = sessions
    .filter((s) => s.live && !s.done)
    .map((s) => s.session_id)
    .sort();
  const { data, refresh } = useAsync(
    async () => (await Promise.all(ids.map((sid) => apiClient.listApprovals(sid)))).flat(),
    `approvals:${ids.join("/")}`,
    ids.length ? 2500 : undefined,
  );
  return { approvals: data ?? [], refresh };
}

interface Manifest {
  goal?: string;
  agents?: Record<string, { role?: string; cli?: string; model?: string }>;
  done?: boolean;
  pipeline?: string[];
  stage_index?: number;
  approval_mode?: "manual" | "autonomous";
  workspace?: string;
  agent_cli?: string;
}

/** Rebuild a read-only project from its manifest when the server can't restore it. */
async function recordedSession(sid: string): Promise<SessionResponse> {
  const manifest = (await apiClient.getRecordedSession(sid)).manifest as Manifest;
  const agents: Record<string, AgentStateResponse> = {};
  for (const [aid, info] of Object.entries(manifest.agents ?? {})) {
    agents[aid] = {
      agent_id: aid,
      role: info?.role ?? "unknown",
      status: "idle",
      visible_screen: "",
      recent_output: "",
      agent_cli: info?.cli ?? manifest.agent_cli ?? null,
      model: info?.model ?? null,
      alive: false,
    };
  }
  return {
    session_id: sid,
    goal: manifest.goal ?? "",
    agents,
    active_agent: null,
    done: !!manifest.done,
    pipeline: manifest.pipeline,
    stage_index: manifest.stage_index,
    approval_mode: manifest.approval_mode,
    workspace: manifest.workspace,
    agent_cli: manifest.agent_cli ?? null,
  };
}

export function useSession(sid: string) {
  const { data, ...rest } = useAsync(
    async () => {
      try {
        return await apiClient.getSession(sid);
      } catch (e) {
        if (isNotFound(e)) return recordedSession(sid);
        throw e;
      }
    },
    `session:${sid}`,
    2500,
  );
  return { session: data, ...rest };
}

export function useRecordedEvents(sid: string, tail: number) {
  return useAsync(() => apiClient.recordedEvents(sid, tail), `events:${sid}:${tail}`, 10000);
}

export function useHandoffs(sid: string) {
  return useAsync(() => apiClient.listHandoffs(sid), `handoffs:${sid}`, 5000);
}

/** Every agent of every project. */
export function useAllAgents() {
  return useAsync(() => apiClient.listAgents(), "agents", 5000);
}
