import { useState } from "react";
import { useAction } from "@/hooks/useAction";
import { apiClient } from "@/lib/api";
import { useAppData } from "@/lib/appContext";
import { checkRows, requiredFailures } from "@/lib/checks";
import { cliLabel, isGateRole } from "@/lib/format";
import { PRESETS } from "@/lib/presets";
import type { AgentSpec, ApprovalMode } from "@/lib/types";
import { makeBrief } from "./brief";

const ID_RE = /^[A-Za-z0-9][A-Za-z0-9_.-]*$/;
const lines = (text: string) => text.split("\n").map((l) => l.trim()).filter(Boolean);
const presetById = (id?: string) => PRESETS.find((p) => p.id === id) ?? PRESETS[0];

/** Form state, validation and submission of the new-project wizard. */
export function useWizard(initialPresetId: string | undefined, onCreated: (sid: string) => void) {
  const { setup, online } = useAppData();
  const { clis, defaultCli: serverDefault } = setup.clis;
  const [step, setStep] = useState(0);
  const [preset, setPreset] = useState(() => presetById(initialPresetId));
  const [topic, setTopic] = useState("");
  const [suffix] = useState(() => `${new Date().toISOString().slice(0, 10)}-${Math.random().toString(36).slice(2, 5)}`);
  const [sidEdited, setSidEdited] = useState<string | null>(null);
  const [workspaceEdited, setWorkspaceEdited] = useState<string | null>(null);
  const [goal, setGoal] = useState(preset.goal);
  const [constraints, setConstraints] = useState(preset.constraints.join("\n"));
  const [briefEdited, setBriefEdited] = useState<string | null>(null);
  const [agents, setAgents] = useState<AgentSpec[]>(() => preset.agents.map((a) => ({ ...a })));
  const [cliChoice, setCliChoice] = useState<string | null>(null);
  const [approvalMode, setApprovalMode] = useState<ApprovalMode>("autonomous");
  const [acknowledged, setAcknowledged] = useState(false);
  const [issue, setIssue] = useState<string | null>(null);
  const submit = useAction();

  const slug = (topic || preset.label).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40);
  const sid = (sidEdited ?? `${slug || "research"}-${suffix}`).trim();
  const workspace = (workspaceEdited ?? sid).trim();
  const brief = briefEdited ?? makeBrief(preset, topic, goal, constraints);
  const constraintList = lines(constraints);

  const installed = (name: string) => clis.find((c) => c.name === name)?.installed;
  const defaultCli = cliChoice ?? [serverDefault, "claude-code"].find(installed) ?? serverDefault;
  const cliInfo = (name?: string | null) => clis.find((c) => c.name === (name || defaultCli));

  const failures = requiredFailures(checkRows(setup.preflight, defaultCli)).filter(
    (r) => !(r.name === "controller" && approvalMode === "manual"),
  );
  const controllerMissing = failures.some((r) => r.name === "controller");

  const problems: (() => string | null)[] = [
    () => {
      if (!topic.trim()) return "Enter a research topic. Every agent starts from it.";
      if (!ID_RE.test(sid)) return "The project ID must start with a letter or digit and use only letters, digits, dots, dashes or underscores.";
      if (!workspace || workspace.startsWith("/") || workspace.includes("..")) return "The workspace must be a folder name inside runs/.";
      return null;
    },
    () => {
      if (!goal.trim()) return "Describe the goal of the project.";
      if (brief.trim().length < 80) return "The brief needs at least a few sentences to guide the agents.";
      return null;
    },
    () => {
      const ids = agents.map((a) => a.agent_id.trim());
      const roles = agents.map((a) => a.role);
      if (ids.some((id) => !ID_RE.test(id))) return "Every agent needs an ID made of letters, digits, dots or dashes.";
      if (new Set(ids).size !== ids.length) return "Agent IDs must be unique.";
      if (new Set(roles).size !== roles.length) return "Each role can only be used by one agent.";
      if (!roles.some((r) => !isGateRole(r))) return "Add at least one work stage, not only a critic or reviewer.";
      const missing = [defaultCli, ...agents.map((a) => a.agent_cli)].find((name) => name && installed(name) === false);
      return missing ? `${cliLabel(missing)} isn't installed on the server.` : null;
    },
  ];

  const goTo = (target: number) => {
    const blocked = target > step ? problems.slice(0, target).map((check) => check()).find(Boolean) : null;
    setIssue(blocked ?? null);
    if (!blocked) setStep(target);
  };

  const create = () =>
    submit.run("create", async () => {
      const created = await apiClient.createSession({
        session_id: sid,
        goal: `${goal.trim()}\n\nTopic: ${topic.trim()}`,
        constraints: constraintList,
        agents: agents.map((a) => ({
          agent_id: a.agent_id.trim(),
          role: a.role,
          extra_prompt: a.extra_prompt?.trim() || null,
          agent_cli: a.agent_cli || null,
          model: a.model?.trim() || null,
        })),
        approval_mode: approvalMode,
        workspace,
        project_brief: brief.trim(),
        agent_cli: defaultCli,
      });
      onCreated(created.session_id);
    });

  return {
    step, goTo, issue,
    preset,
    applyPreset: (id: string) => {
      const next = presetById(id);
      setPreset(next);
      setGoal(next.goal);
      setConstraints(next.constraints.join("\n"));
      setAgents(next.agents.map((a) => ({ ...a })));
      setBriefEdited(null);
    },
    topic, setTopic,
    sid, sidEdited, setSidEdited, sidValid: ID_RE.test(sid),
    workspace, workspaceEdited, setWorkspaceEdited,
    goal, setGoal, constraints, setConstraints, constraintList,
    brief, briefEdited, setBriefEdited,
    agents, setAgents,
    updateAgent: (index: number, patch: Partial<AgentSpec>) =>
      setAgents((current) => current.map((a, i) => (i === index ? { ...a, ...patch } : a))),
    clis, serverDefault, defaultCli, setCliChoice, cliInfo,
    approvalMode, setApprovalMode, acknowledged, setAcknowledged,
    failures, controllerMissing,
    canCreate: online && !controllerMissing && (!failures.length || acknowledged),
    create, busy: submit.busy !== null, error: submit.message?.text ?? null,
  };
}

export type Wizard = ReturnType<typeof useWizard>;
