import { createContext, useContext } from "react";
import type { Setup } from "@/hooks/system";
import type { AsyncState } from "@/hooks/useAsync";
import type { AgentRow, ApprovalItem, HealthResponse, SessionSummary } from "./types";

/** Data the app shell polls once and every page shares. */
export interface AppData {
  health: HealthResponse | null;
  online: boolean;
  /** True until the first /health answer, so pages don't flash "offline". */
  connecting: boolean;
  /** Projects that are not archived. */
  projects: AsyncState<SessionSummary[]>;
  archivedProjects: SessionSummary[];
  agents: AsyncState<AgentRow[]>;
  approvals: ApprovalItem[];
  /** Agents that asked a question and have no pending approval of their own. */
  questions: AgentRow[];
  setup: Setup;
  /** Re-read projects, agents and approvals after an action. */
  refreshWork: () => void;
  newProject: (presetId?: string) => void;
}

export const AppContext = createContext<AppData | null>(null);

export function useAppData(): AppData {
  const data = useContext(AppContext);
  if (!data) throw new Error("useAppData must be used inside AppShell");
  return data;
}
