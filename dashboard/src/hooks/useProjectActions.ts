import { apiClient } from "@/lib/api";
import { useAppData } from "@/lib/appContext";
import { useAction } from "./useAction";
import { useConfirm } from "./useConfirm";

/** Resume, stop, archive and restore a project from any screen. */
export function useProjectActions() {
  const { agents, refreshWork } = useAppData();
  const confirm = useConfirm();
  const action = useAction();

  const done = async (ok: Promise<boolean>) => {
    const result = await ok;
    refreshWork();
    return result;
  };

  return {
    busy: action.busy,
    message: action.message,
    resume: (sid: string) => done(action.run(`resume:${sid}`, () => apiClient.resumeSession(sid), `${sid} resumed.`)),
    stop: async (sid: string) => {
      const live = (agents.data ?? []).filter((a) => a.session_id === sid && a.alive);
      const ok = await confirm({
        title: `Stop ${sid}?`,
        body: `${live.length === 1 ? "1 running agent stops" : `${live.length} running agents stop`}. Files and conversations are kept, so you can resume later.`,
        action: "Stop project",
        danger: true,
      });
      if (!ok) return false;
      return done(
        action.run(
          `stop:${sid}`,
          () => Promise.all(live.map((a) => apiClient.stopAgent(sid, a.agent_id))),
          `${sid} stopped.`,
        ),
      );
    },
    archive: async (sid: string) => {
      const ok = await confirm({
        title: `Archive ${sid}?`,
        body: "Its agents stop and it leaves every project list. Its files, reports and logs stay on disk, and you can restore it from Projects, under Archived.",
        action: "Archive project",
        danger: true,
      });
      if (!ok) return false;
      return done(action.run(`archive:${sid}`, () => apiClient.deleteSession(sid), `${sid} archived.`));
    },
    restore: (sid: string) => done(action.run(`restore:${sid}`, () => apiClient.unarchiveSession(sid), `${sid} restored.`)),
  };
}
