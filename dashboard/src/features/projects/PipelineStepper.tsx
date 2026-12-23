import { Link } from "react-router-dom";
import { Icon, type IconName } from "@/components/Icon";
import { reportLink } from "@/features/reports/reportMeta";
import type { PipelineGroup, StepState } from "@/lib/pipeline";
import type { ReportEntry, ReportKind } from "@/lib/types";

const STATE: Record<StepState, { label: string; icon: IconName }> = {
  done: { label: "Passed", icon: "check" },
  active: { label: "Running", icon: "play" },
  stopped: { label: "Stopped", icon: "pause" },
  error: { label: "Failed", icon: "cross" },
  pending: { label: "Not started", icon: "dot" },
};

/** Report written by a step: gates write critiques and reviews about the stage they check. */
function reportOf(reports: ReportEntry[], stage: string, role: string): ReportEntry | undefined {
  const kinds: ReportKind[] = role === "critic" ? ["critique"] : role === "reviewer" ? ["review"] : ["stage", "paper"];
  return reports.find((r) => r.stage === stage && kinds.includes(r.kind));
}

/** Work stages as columns, each with its work, critic and acceptance steps. */
export function PipelineStepper({ stages, reports }: { stages: PipelineGroup[]; reports: ReportEntry[] }) {
  if (!stages.length) return <p className="muted">No pipeline was recorded for this project.</p>;
  return (
    <ol className="pipeline">
      {stages.map((stage, i) => (
        <li key={stage.steps[0].index} className={`stage is-${stage.state}`}>
          <h3>
            <span className="stage-number">{i + 1}</span>
            {stage.label}
          </h3>
          <ol>
            {stage.steps.map((step, n) => {
              const report = reportOf(reports, stage.role, step.role);
              const label = n === 0 ? "Work" : step.label;
              return (
                <li key={step.index} className={`step is-${step.state}`}>
                  <Icon name={STATE[step.state].icon} />
                  <span className="step-name">
                    {report ? (
                      <Link to={reportLink(report)} title={`Read: ${report.title}`}>
                        {label}
                      </Link>
                    ) : (
                      label
                    )}
                  </span>
                  {step.rejections > 0 && (
                    <span className="step-rejections" title={step.lastReason ? `Latest reason: ${step.lastReason}` : undefined}>
                      {n === 0 ? `sent back ${step.rejections}×` : `rejected ${step.rejections}×`}
                    </span>
                  )}
                  <span className="step-state">{STATE[step.state].label}</span>
                </li>
              );
            })}
          </ol>
        </li>
      ))}
    </ol>
  );
}
