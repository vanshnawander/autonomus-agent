import type { SessionUsage, UsageOverview } from "../types";
import { api, seg } from "./http";

export const usageApi = {
  usage: () => api<UsageOverview>("/usage"),
  sessionUsage: (sid: string) => api<SessionUsage>(`/sessions/${seg(sid)}/usage`),
};
