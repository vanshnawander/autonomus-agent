import type {
  AgentAttempt,
  AgentSummary,
  AuditEntry,
  ControllerEntry,
  Event,
  FeedbackEntry,
  HandoffRecord,
  RawLogResponse,
  RecordedSession,
  ScreenSnapshot,
} from "../types";
import { api, query, seg } from "./http";

const agentLog = (sid: string, aid: string, name: string, params: Record<string, string | number | undefined> = {}) =>
  `/logs/${seg(sid)}/agents/${seg(aid)}/${name}${query(params)}`;

/** Recorded artifacts on disk, per project, agent and attempt. */
export const logsApi = {
  getRecordedSession: (sid: string) => api<RecordedSession>(`/logs/${seg(sid)}`),
  listHandoffs: (sid: string) => api<HandoffRecord[]>(`/logs/${seg(sid)}/handoffs`),
  recordedEvents: (sid: string, tail: number) => api<Event[]>(`/logs/${seg(sid)}/events?tail=${tail}`),
  listAgentAttempts: (sid: string, aid: string) => api<AgentAttempt[]>(agentLog(sid, aid, "sessions")),
  getAgentRaw: (sid: string, aid: string, attemptId: string | undefined, tailBytes: number) =>
    api<RawLogResponse>(agentLog(sid, aid, "raw", { attempt_id: attemptId, tail_bytes: tailBytes })),
  getAgentAudit: async (sid: string, aid: string, tail: number, attemptId?: string): Promise<AuditEntry[]> => {
    const entries = await api<AuditEntry[]>(agentLog(sid, aid, "audit", { tail, attempt_id: attemptId }));
    return entries.map((entry) => ({ ...entry, event: entry.event ?? entry.kind }));
  },
  getAgentScreens: (sid: string, aid: string, tail: number, attemptId?: string) =>
    api<ScreenSnapshot[]>(agentLog(sid, aid, "screens", { tail, attempt_id: attemptId })),
  getAgentController: async (sid: string, aid: string, tail: number, attemptId?: string): Promise<ControllerEntry[]> => {
    const entries = await api<ControllerEntry[]>(agentLog(sid, aid, "controller", { tail, attempt_id: attemptId }));
    return entries.map((entry) => ({ ...entry, decision: entry.decision ?? entry.response }));
  },
  getAgentFeedback: (sid: string, aid: string, attemptId?: string) =>
    api<FeedbackEntry[]>(agentLog(sid, aid, "feedback", { attempt_id: attemptId })),
  getAgentSummary: (sid: string, aid: string) => api<AgentSummary>(agentLog(sid, aid, "summary")),
};
