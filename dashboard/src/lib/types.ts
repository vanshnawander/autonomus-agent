// Types mirroring the FastAPI orchestrator schemas (orchestrator/schemas.py).

export type AgentStatus =
  | "idle"
  | "running"
  | "waiting"
  | "paused"
  | "done"
  | "error"
  | "stopped";

export type ActionType =
  | "wait"
  | "send_text"
  | "send_line"
  | "press_enter"
  | "press_key"
  | "send_ctrl_c"
  | "send_escape"
  | "ask_human"
  | "ask_other_agent"
  | "transfer_to_agent"
  | "mark_done"
  | "terminate";

export type AgentState =
  | "thinking"
  | "waiting_for_input"
  | "blocked"
  | "needs_human"
  | "done"
  | "unsafe"
  | "error"
  | "stopped";

export type Risk = "low" | "medium" | "high" | "unknown";
export type FeedbackMode = "immediate" | "context" | "interrupt";
export type ApprovalMode = "manual" | "autonomous";

export interface ControllerDecision {
  state: AgentState;
  action: ActionType;
  target_agent?: string | null;
  text?: string | null;
  key?: string | null;
  duration_ms?: number | null;
  confidence: number;
  risk: Risk;
  reason: string;
}

export interface AgentStateResponse {
  agent_id: string;
  role: string;
  status: AgentStatus;
  visible_screen: string;
  recent_output: string;
  last_decision?: ControllerDecision | null;
  devin_session_id?: string | null;
  pending_approval?: string | null;
  kind?: "pipeline" | "auxiliary";
  model?: string | null;
  started_at?: number | null;
  finished_at?: number | null;
  alive?: boolean;
  /** Agent CLI running this agent ("devin" | "opencode" | "codex" | "claude-code" | "antigravity"). */
  agent_cli?: string | null;
  /** Resumable CLI session id (same value as legacy devin_session_id). */
  cli_session_id?: string | null;
  /** Question the controller escalated to a human; cleared when a human sends input. */
  attention?: string | null;
  attempt_count?: number | null;
  retry_count?: number | null;
}

export interface SessionResponse {
  session_id: string;
  goal: string;
  agents?: Record<string, AgentStateResponse>;
  active_agent?: string | null;
  active_agents?: string[];
  done: boolean;
  live?: boolean;
  approval_mode?: ApprovalMode;
  workspace?: string;
  project_brief?: string;
  pipeline?: string[];
  stage_index?: number;
  agent_cli?: string | null;
  current_stage?: string | null;
  controller_error?: string | null;
}

export type RunStatus = "running" | "needs_attention" | "stopped" | "done" | "error";

export interface SessionSummary {
  session_id: string;
  goal: string;
  active_agent?: string | null;
  done: boolean;
  live: boolean;
  agent_roles: string[];
  agent_count: number;
  events_count: number;
  created_at?: number | null;
  last_event_at?: number | null;
  approval_mode?: ApprovalMode;
  workspace?: string | null;
  pipeline?: string[];
  stage_index?: number;
  agent_cli?: string | null;
  current_stage?: string | null;
  needs_attention?: boolean;
  status?: RunStatus;
  archived?: boolean;
}

export interface AgentSpec {
  agent_id: string;
  role: string;
  command?: string | null;
  cwd?: string | null;
  resume_session_id?: string | null;
  extra_prompt?: string | null;
  agent_cli?: string | null;
  model?: string | null;
}

export interface CreateSessionRequest {
  session_id: string;
  agents: AgentSpec[];
  goal: string;
  constraints?: string[];
  approval_mode: ApprovalMode;
  workspace: string;
  project_brief: string;
  agent_cli?: string | null;
}

export interface LaunchAuxiliaryAgentRequest {
  agent_id: string;
  role: string;
  prompt: string;
  model?: string | null;
  cwd?: string | null;
  resume_session_id?: string | null;
  agent_cli?: string | null;
}

export interface ApprovalItem {
  id: string;
  session_id: string;
  agent_id: string;
  question: string;
  risk: Risk;
  decision?: ControllerDecision | null;
}

export interface Event {
  event_id?: string | null;
  type: string;
  session_id: string;
  agent_id?: string | null;
  data?: unknown;
  timestamp: number;
}

export interface HandoffRecord {
  from_agent: string;
  to_agent: string;
  reason: string;
  timestamp: number;
}

export interface PreflightResponse {
  ready: boolean;
  checks: Record<string, { ok: boolean; detail: string }>;
}

export interface AgentCliCapabilities {
  resume: boolean;
  trace_export: boolean;
  session_id_capture: boolean;
  model_selection: boolean;
}

export interface AgentCliInfo {
  name: string;
  display_name: string;
  description: string;
  installed: boolean;
  command: string;
  default_model: string | null;
  model_hint: string;
  capabilities: AgentCliCapabilities;
  notes: string;
}

export interface AgentClisResponse {
  default: string;
  clis: AgentCliInfo[];
}

export interface HealthResponse {
  version?: string;
  status: string;
  controller_error?: string | null;
  controller_consecutive_errors?: number;
  default_agent_cli?: string;
  agent_clis?: Record<string, boolean>;
  devin_command?: string;
  devin_model?: string;
  llm_model: string;
  llm_max_tokens?: number | null;
  llm_configured: boolean;
  auto_approve: boolean;
  python_executable?: string;
  conda_env?: string;
  workspace_root?: string;
  searxng_url?: string;
  trace_export?: boolean;
  server_inventory_configured?: boolean;
  server_inventory_file?: string;
  sessions: number;
}

export interface AgentAttemptFiles {
  [name: string]: number;
}

export interface AgentAttempt {
  attempt_id: string;
  path: string;
  files: AgentAttemptFiles;
}

export interface RawLogResponse {
  agent_id: string;
  attempt_id: string;
  size_bytes: number;
  content: string;
}

export interface AuditEntry {
  timestamp?: number;
  kind?: string;
  event?: string;
  agent_id?: string;
  [k: string]: unknown;
}

export interface ScreenSnapshot {
  timestamp?: number;
  screen?: string;
  [k: string]: unknown;
}

export interface ControllerEntry {
  timestamp?: number;
  request?: Record<string, unknown>;
  response?: ControllerDecision;
  decision?: ControllerDecision;
  [k: string]: unknown;
}

export interface FeedbackEntry {
  timestamp?: number;
  message?: string;
  mode?: FeedbackMode;
  [k: string]: unknown;
}

export interface AgentSummary {
  agent_id?: string;
  role?: string;
  status?: AgentStatus;
  summary?: string;
  started_at?: number;
  finished_at?: number;
  attempt_count?: number;
  [k: string]: unknown;
}

export interface RecordedSession {
  session_id: string;
  path: string;
  manifest: Record<string, unknown>;
  agents: Record<string, AgentAttemptFiles>;
  events_count: number;
  events_file: string;
  handoffs_file: string;
}

// ---------------------------------------------------------------- reports

export type ReportKind = "stage" | "critique" | "review" | "paper" | "other";
export type ReportFormat = "latex" | "pdf" | "markdown";
/** "none": nothing to build (Markdown, or a PDF without source). */
export type BuildStatus = "ok" | "stale" | "missing" | "failed" | "none";

export interface ReportEntry {
  /** Workspace folder under runs/. */
  run: string;
  session_id: string | null;
  /** Main document, relative to the workspace. */
  path: string;
  title: string;
  /** Role key of the work stage the report belongs to. */
  stage: string | null;
  kind: ReportKind;
  format: ReportFormat;
  pdf_path: string | null;
  build_status: BuildStatus;
  build_error: string | null;
  pages: number | null;
  updated_at: number;
  size_bytes: number;
}

export interface ArtifactFile {
  path: string;
  kind: ReportKind;
  /** Work stage it belongs to. */
  stage: string | null;
  size_bytes: number;
  updated_at: number;
}

/** Where an experiment's hypotheses stand; `unknown` when the page has no Status row. */
export type HypothesisStatus = "candidate" | "chosen" | "approved" | "running" | "done" | "dropped" | "unknown";

/** One experiment's page: research questions and hypotheses, from outputs/hypotheses/<id>.md. */
export interface HypothesisPage {
  /** Experiment id: the file name without .md. */
  id: string;
  title: string;
  /** Usually a HypothesisStatus, but agents write it by hand. */
  status: string;
  /** Relative to the workspace. */
  path: string;
  markdown: string;
  updated_at: number;
}

// ---------------------------------------------------------------- library

export interface Paper {
  id: string;
  title: string;
  authors: string[];
  year: number | null;
  venue: string | null;
  url: string | null;
  code_url: string | null;
  topic: string | null;
  /** First sentences of the agent's summary note. */
  summary: string | null;
  note_path: string | null;
  has_pdf: boolean;
  claims: number;
  /** How often the survey report cites it. */
  citations: number;
}

/** core: named in the idea; cited: used in its report section; background: related by wording. */
export type ReadingTier = "core" | "cited" | "background";

export interface Reading {
  paper: string;
  tier: ReadingTier;
  why: string | null;
  page: number | null;
}

export interface Idea {
  rank: number;
  title: string;
  body: string;
  reading: Reading[];
  /** The survey agent chose the order itself. */
  curated: boolean;
}

export interface Library {
  run: string;
  papers: Paper[];
  ideas: Idea[];
  ideas_notes: string;
  report_path: string | null;
  updated_at: number;
  /** Paper id to the time it was marked as read. */
  read: Record<string, number>;
}

export interface LibrarySummary {
  run: string;
  session_id: string | null;
  papers: number;
  ideas: number;
  read: number;
  updated_at: number;
}

export interface PaperClaim {
  text: string;
  quote: string | null;
  location: string | null;
  page: number | null;
  confidence: string | null;
  caveat: string | null;
}

export interface AssistantMessage {
  role: "user" | "assistant";
  text: string;
  at: number;
  selection: string | null;
  /** Stopped before the answer was complete. */
  partial: boolean;
}

export interface AssistantThread {
  model: string;
  messages: AssistantMessage[];
}

export interface Explanation {
  text: string;
  at: number;
  model: string;
}

export type AssistantEvent = { delta: string } | { done: true } | { error: string } | { truncated: true };

export interface PaperDetail {
  paper: Paper;
  note: string | null;
  abstract: string | null;
  claims: PaperClaim[];
  /** Page of the PDF that shows the overview or architecture figure. */
  figure_page: number | null;
}

// ---------------------------------------------------------------- administration

export type SettingValue = string | number | boolean;

export interface SettingEntry {
  key: string;
  label: string;
  help: string;
  type: "string" | "number" | "boolean" | "select";
  options: string[] | null;
  value: SettingValue | null;
  default: SettingValue | null;
  source: "override" | "env" | "default";
  restart_required: boolean;
}

export interface SettingsResponse {
  groups: { id: string; title: string; description: string; settings: SettingEntry[] }[];
  secrets: { key: string; label: string; configured: boolean; help: string }[];
}

export interface PromptEntry {
  role: string;
  title: string;
  kind: "base" | "work" | "gate" | "controller";
  prompt: string;
  default_prompt: string;
  customized: boolean;
}

export type ServiceAction = "test" | "restart";

export interface ServiceEntry {
  id: string;
  name: string;
  status: "ok" | "degraded" | "down";
  detail: string;
  actions: ServiceAction[];
}

export interface SearchResponse {
  query: string;
  results: { title: string; url: string; snippet: string; engines: string[] }[];
  /** [engine, reason] pairs. */
  unresponsive: [string, string][];
  fallback_used: boolean;
}

export interface ServerEntry {
  name: string;
  host: string;
  user: string;
  type: string;
  port: number;
  auth: string;
  workdir: string;
  max_runtime_minutes: number;
  max_nodes: number | null;
  allowed_command_prefixes: string[];
  notes: string;
  enabled: boolean;
  allow_sync: boolean;
}

export interface SystemInfo {
  hostname: string;
  cpu_count: number;
  load_1m: number;
  memory: { total: number; used: number };
  disk: { total: number; used: number; free: number };
  gpus: { index: number; name: string; utilization: number; memory_used: number; memory_total: number }[];
  fan?: { available: boolean; enabled: boolean; boosted: boolean; automatic: boolean; rpm: number[] } | null;
}

/** One agent of any project, as listed by GET /agents. */
export type AgentRow = Pick<
  AgentStateResponse,
  "agent_id" | "role" | "status" | "alive" | "agent_cli" | "model" | "kind" | "attention" | "attempt_count" | "started_at" | "finished_at"
> & { session_id: string };

export interface TokenCounts {
  /** Input that was neither written to nor read from the cache. */
  input: number;
  cache_write: number;
  cache_read: number;
  output: number;
  requests: number;
}

export type ModelUsage = TokenCounts & { model: string };

export interface AgentUsage {
  agent_id: string;
  role: string;
  cli: string;
  tracked: boolean;
  total: TokenCounts;
  rows: (ModelUsage & { source: string; subagent: string | null })[];
}

export interface SessionUsage {
  session_id: string;
  total: TokenCounts;
  models: ModelUsage[];
  agents: AgentUsage[];
  controller: { total: TokenCounts; models: ModelUsage[] };
  assistant: { total: TokenCounts; models: ModelUsage[] };
}

export interface UsageOverview {
  total: TokenCounts;
  controller: TokenCounts;
  assistant: TokenCounts;
  projects: { session_id: string; total: TokenCounts; models: ModelUsage[]; controller: TokenCounts; tracked: boolean }[];
}
