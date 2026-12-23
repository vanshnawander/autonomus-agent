import { apiClient } from "@/lib/api";
import { useAsync } from "./useAsync";

// Recorded artifacts of one agent. `attempt` undefined means the latest attempt.
const keyOf = (name: string, ...parts: (string | number | undefined)[]) => [name, ...parts].join(":");

export function useAgentAttempts(sid: string, aid: string) {
  return useAsync(() => apiClient.listAgentAttempts(sid, aid), keyOf("attempts", sid, aid), 5000);
}

export function useAgentRaw(sid: string, aid: string, attempt: string | undefined, tailBytes: number) {
  return useAsync(
    () => apiClient.getAgentRaw(sid, aid, attempt, tailBytes),
    keyOf("raw", sid, aid, attempt, tailBytes),
  );
}

export function useAgentAudit(sid: string, aid: string, tail: number, attempt?: string) {
  return useAsync(() => apiClient.getAgentAudit(sid, aid, tail, attempt), keyOf("audit", sid, aid, tail, attempt), 5000);
}

export function useAgentController(sid: string, aid: string, tail: number, attempt?: string) {
  return useAsync(
    () => apiClient.getAgentController(sid, aid, tail, attempt),
    keyOf("controller", sid, aid, tail, attempt),
    5000,
  );
}

export function useAgentScreens(sid: string, aid: string, tail: number, attempt?: string) {
  return useAsync(() => apiClient.getAgentScreens(sid, aid, tail, attempt), keyOf("screens", sid, aid, tail, attempt));
}

export function useAgentFeedback(sid: string, aid: string, attempt?: string) {
  return useAsync(() => apiClient.getAgentFeedback(sid, aid, attempt), keyOf("feedback", sid, aid, attempt), 5000);
}

export function useAgentSummary(sid: string, aid: string) {
  return useAsync(() => apiClient.getAgentSummary(sid, aid), keyOf("summary", sid, aid), 5000);
}
