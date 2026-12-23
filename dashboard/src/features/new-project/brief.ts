import { isGateRole, roleLabel } from "@/lib/format";
import type { ResearchPreset } from "@/lib/presets";
import type { AgentSpec } from "@/lib/types";

/** Draft of PROJECT_BRIEF.md, used until the person edits it. */
export function makeBrief(preset: ResearchPreset, topic: string, goal: string, constraints: string): string {
  const constraintLines = constraints
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => `- ${line}`)
    .join("\n");

  return `# Project Brief

## Research topic
${topic.trim() || "[Define the research topic]"}

## Objective
${goal.trim()}

## Research standard
Produce an auditable, reproducible study. Separate sourced facts, hypotheses, observed results, and interpretation. Preserve negative results and failed attempts.

## Constraints
${constraintLines || "- Define project constraints before starting."}

## Required workflow
1. Verify the literature against primary sources and maintain a search ledger.
2. Design falsifiable methodology with baselines, controls, ablations, and uncertainty.
3. Run tested experiments with immutable configs, logs, metrics, and environment records.
4. Apply an adversarial critic gate after every stage.
5. Require a separate reviewer acceptance gate after every critic approval.
6. Write the final paper using only critic- and reviewer-approved, traceable evidence.

## Deliverables
- One readable report per stage, written in LaTeX and compiled to PDF.
- Validated literature records and claim-level citations.
- Approved methodology and experiment manifest.
- Reproducible code, tests, raw logs, metrics, and figures.
- Reviewer reports and a publication-ready paper with claim traceability.

## Template
${preset.label}
`;
}

/** Order the server will run: each work stage followed by the gates present. */
export function previewPipeline(agents: AgentSpec[]): string[] {
  const roles = agents.map((a) => a.role);
  const gates = ["critic", "reviewer"].filter((g) => roles.includes(g));
  const out: string[] = [];
  for (const role of roles) {
    if (isGateRole(role)) continue;
    out.push(roleLabel(role), ...gates.map(roleLabel));
  }
  return out;
}
