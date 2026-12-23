import type {
  AgentRow,
  AgentStateResponse,
  ApprovalItem,
  CreateSessionRequest,
  FeedbackMode,
  LaunchAuxiliaryAgentRequest,
  SessionResponse,
  SessionSummary,
} from "../types";
import { api, seg, send } from "./http";

const agentPath = (sid: string, aid: string) => `/sessions/${seg(sid)}/agents/${seg(aid)}`;

export const sessionsApi = {
  listAllSessions: () => api<SessionSummary[]>("/sessions/all"),
  getSession: (sid: string) => api<SessionResponse>(`/sessions/${seg(sid)}`),
  getBrief: (sid: string) => api<{ content: string; path: string }>(`/sessions/${seg(sid)}/brief`),
  createSession: (req: CreateSessionRequest) => api<SessionResponse>("/sessions", send("POST", req)),
  deleteSession: (sid: string) => api<{ deleted: string }>(`/sessions/${seg(sid)}`, { method: "DELETE" }),
  unarchiveSession: (sid: string) => api<{ unarchived: string }>(`/sessions/${seg(sid)}/unarchive`, send("POST")),
  resumeSession: (sid: string) =>
    api<SessionResponse>(`/sessions/${seg(sid)}/resume?fresh_if_missing=true`, send("POST")),
  sendFeedback: (sid: string, message: string, target_agent: string, mode: FeedbackMode) =>
    api<{ target_agent: string; mode: string }>(
      `/sessions/${seg(sid)}/feedback`,
      send("POST", { message, target_agent, mode }),
    ),

  listAgents: () => api<AgentRow[]>("/agents"),
  forceInput: (sid: string, aid: string, body: { type: string; text?: string; key?: string }) =>
    api<{ agent_id: string }>(`${agentPath(sid, aid)}/input`, send("POST", body)),
  restartAgent: (sid: string, aid: string) =>
    api<{ agent_id: string }>(`${agentPath(sid, aid)}/restart?resume=true`, send("POST")),
  pauseAgent: (sid: string, aid: string) => api<{ agent_id: string }>(`${agentPath(sid, aid)}/pause`, send("POST")),
  resumeAgentProcess: (sid: string, aid: string) =>
    api<{ agent_id: string }>(`${agentPath(sid, aid)}/resume-process`, send("POST")),
  stopAgent: (sid: string, aid: string) => api<{ agent_id: string }>(`${agentPath(sid, aid)}/stop`, send("POST")),
  launchAuxiliary: (sid: string, req: LaunchAuxiliaryAgentRequest) =>
    api<AgentStateResponse>(`/sessions/${seg(sid)}/agents`, send("POST", req)),

  listApprovals: (sid: string) => api<ApprovalItem[]>(`/sessions/${seg(sid)}/approvals`),
  resolveApproval: (sid: string, apid: string, approved: boolean, reason?: string) =>
    api<{ approval_id: string; approved: boolean }>(
      `/sessions/${seg(sid)}/approvals/${seg(apid)}`,
      send("POST", { approved, reason }),
    ),
};
