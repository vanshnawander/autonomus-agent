import { currentStageOf, isGateRole, roleLabel, stageProgressText } from "@/lib/format";
import type { SessionSummary } from "@/lib/types";

/** One segment per work stage, filled as its steps (work, critic, reviewer) pass. */
export function PipelineTrack({ project }: { project: SessionSummary }) {
  const pipeline = project.pipeline ?? [];
  const position = project.done ? pipeline.length : (project.stage_index ?? 0);
  const stages: { role: string; start: number; size: number }[] = [];
  pipeline.forEach((role, i) => {
    if (!isGateRole(role) || !stages.length) stages.push({ role, start: i, size: 1 });
    else stages[stages.length - 1].size += 1;
  });
  const gate = currentStageOf(project);
  return (
    <div className="track">
      {stages.length > 0 && (
        <div className="track-bar" aria-hidden="true">
          {stages.map((s) => {
            const passed = Math.max(0, Math.min(s.size, position - s.start));
            const current = position >= s.start && position < s.start + s.size;
            return (
              <span key={s.start} className={current ? "is-current" : ""} title={roleLabel(s.role)}>
                <i style={{ width: `${(passed / s.size) * 100}%` }} />
              </span>
            );
          })}
        </div>
      )}
      <span className="track-text" title={gate ? roleLabel(gate) : undefined}>
        {stageProgressText(project)}
      </span>
    </div>
  );
}
