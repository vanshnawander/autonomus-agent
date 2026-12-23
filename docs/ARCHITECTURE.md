# Architecture

## System Boundary

The service coordinates CLI coding agents (Devin, OpenCode, Codex, Claude Code, or a plugin) through pseudo-terminals. Each role receives a project-local brief and writes durable artifacts. The controller observes terminal state and returns one structured action; the safety gate decides whether it may execute.

~~~text
Dashboard / REST API
        |
        v
FastAPI -> SessionStore -> Orchestrator control loop
                             |             |
                             v             v
                      OpenRouter       SafetyGate
                      controller           |
                              \           /
                             agent CLI PTY session
                                      |
                         workspace + recorder
~~~

## Code Map

~~~text
orchestrator/
  app.py                 wires services, serves the dashboard, refuses cross-site writes
  api/                   one router per area; context.py holds the shared services
    sessions agents approvals reports library assistant admin events logs system usage
  control_loop.py        spawn, watch, and decide for one agent
  action_executor.py     carry out one controller decision
  stage_transitions.py   markers, report gate, hand-offs; the only code that moves the stage
  stage_context.py       runtime context added to a role prompt
  markers.py             marker patterns
  prompts/               one Markdown file per role, plus base, report standard, controller
  library/               papers, ideas and their reading order, reading progress
  assistant/             answers about the open document (context, threads, service), explanations of papers (explain)
  reports/               contract (paths), latex (build), catalog (listing), gate (enforcement)
  runtime_settings.py    settings that can change while running
  searxng.py             search client, ledger, engine fallback, health
  agents/                one adapter per CLI
report_template/         researchreport.sty and the report skeleton
~~~

## Library and assistant

`library/` joins files that agents wrote (`sources.jsonl`, `papers/*.md`, `claims.csv`, `repositories.json`, `ideas.md`, the report's citations) and accepts the field names of older runs. Everything in them is untrusted: PDFs come from a scan of known folders, never from a recorded path, symlinks are skipped, and only http(s) links reach the page. Results are cached until a file changes.

`assistant/` sends the open document to Claude through the Claude Code login, without tools, so text in a paper cannot make it act. The document goes in the system prompt, which the provider caches; follow-up questions are cheap. Reading progress, chats and their token counts live in `config/reading/` and `config/assistant/`, outside the agents' workspace.

## Reports

`reports/contract.py` names the LaTeX document each role hands over. On a valid stage marker, `stage_transitions.py` builds that document. A missing or broken report refuses the marker, sends the agent the error, and looks again only after the sources changed and the agent stopped working. Gate reports must also be newer than the gate's start, so a repeat review cannot pass on the previous one. Five failures in a row pause the agent for a human. Agents started with a custom command are exempt.

Builds treat the source as untrusted: no shell escape, file access limited to the report's folder plus the TeX tree and templates, and a time limit per pass. The PDF beside the source is replaced only by a successful build.

A stage sent back `DEVIN_ORCH_MAX_STAGE_REJECTIONS` times stops and asks for a decision.

## Session Creation

POST /sessions accepts session_id, relative workspace, exact project_brief, goal, constraints, approval_mode, and agent declarations.

orchestrator/app.py resolves the workspace below DEVIN_ORCH_WORKSPACE_ROOT, rejects absolute paths and traversal, writes the brief atomically, and rejects conflicting content. Agents without an explicit validated cwd use the session workspace.

Every stage prompt contains the goal, constraints, workspace, brief path, base rules, role rules, and handoff context. The manifest separately records the brief hash and approval mode. Prompt context is rebuilt for retries and revisions.

## Pipeline

orchestrator/roles.py inserts two gates after every declared work stage. The critic attacks scientific reasoning first; the reviewer independently performs acceptance:

~~~text
literature-survey -> critic -> reviewer
methodology -> critic -> reviewer
experiment-executor -> critic -> reviewer
paper-writer -> critic -> reviewer
~~~

Work roles emit AGENT_DONE <role>; both gates emit APPROVE <role> or REJECT <role>: <reasons>. A controller decision cannot substitute for a validated marker. A rejection rewinds to a fresh work-stage attempt so a stale completion marker cannot replay; reviewer rejection routes through the critic again.

Role prompts require bounded, traceable subagents where appropriate. The owning role records run IDs, verifies outputs, retains final judgment, and avoids concurrent GPU training.

## Control Loop

Each project/agent pair has a PTY, idle detector, stop flag, and control thread:

1. Read PTY bytes and update raw and visible records.
2. Detect questions, completion markers, and critic/reviewer verdicts.
3. Wait while output changes or long work is active.
4. At a stable prompt, send session state, visible screen, and recent output to the controller.
5. Persist the complete request and response.
6. Classify interactive input using its payload and terminal context.
7. Execute, queue approval, or wait; record the result.

Quiet terminals are sampled without requiring new bytes. Repeated idle waits, low confidence, process death, and timeouts produce explicit events.

## Controller

orchestrator/llm_controller.py uses an OpenAI-compatible API. Defaults point to OpenRouter. The validated decision contains state, one action, confidence, risk, reason, and optional payload fields. Invalid responses or provider failures fall back to a safe wait.

Terminal text, repository files, and web pages are untrusted input. The controller avoids repeated input, respects role boundaries, and never treats prose as completion proof.

## Approval Policy

| Mode | Low risk | Medium risk | High risk |
|---|---|---|---|
| manual | Controller executes | Human approval | Human approval |
| autonomous | Controller executes | Controller may execute | Human approval |

High-risk gating is immutable. Approval items and resolutions are session-scoped. Approval executes the inspected decision exactly once; denial dismisses the terminal confirmation.

Risk is judged on the request in the permission prompt, all of it and nothing else. If the CLI hides part of the request, or does not show where it starts, the end of the screen and the recent output are judged instead.

## Agent CLI PTYs

orchestrator/pty_manager.py starts one CLI process per attempt, directly from an argv (never through a shell). Each agent's CLI is chosen per agent, then per session, then by `DEVIN_ORCH_AGENT_CLI`. The adapter plugin in orchestrator/agents/ (see docs/AGENT_PLUGINS.md) builds the launch flags, cleans the child environment, answers known first-run dialogs, recognises the CLI's approval menu and busy state, and finds the resumable session id.

Devin derives permissions from the session: `auto` for manual sessions and `smart` for autonomous sessions. Claude Code uses `acceptEdits`, Codex uses `workspace-write` with `on-request` approvals, and OpenCode receives an ask-for-shell policy. Shell commands therefore reach the controller as approval menus.

The outer safety gate remains authoritative. Trace copies use a distinct path for every attempt. PTYs are keyed by project and agent.

## Persistence

~~~text
logs/<session-id>/
  manifest.json
  events.jsonl
  handoffs.jsonl
  traces/<agent-id>/<attempt>.json            # Devin --export
  traces/<agent-id>/<attempt>.<cli>.json      # other CLIs' transcripts
  agents/<agent-id>/sessions.jsonl
  agents/<agent-id>/sessions/<attempt>/
    raw.pty.log
    screen_snapshots.jsonl
    controller.jsonl
    audit.jsonl
    feedback.jsonl
    summary.json
~~~

JSONL writes are locked. Retries and revisions create attempts instead of overwriting records. Project artifacts live separately under the workspace root.

## API And Dashboard

FastAPI serves dashboard/dist/; build it before server startup. Vite development proxies to port 8765.

| Method | Endpoint | Responsibility |
|---|---|---|
| POST | /sessions | Prepare workspace and start |
| GET | /sessions/all | Live and recorded summaries |
| GET | /sessions/{sid} | Current state |
| GET | /sessions/{sid}/events | Session SSE |
| GET | /events | Global SSE |
| POST | /sessions/{sid}/feedback | Inject feedback |
| POST | /sessions/{sid}/agents/{aid}/input | Manual input |
| POST | /sessions/{sid}/agents/{aid}/restart | Resume/restart |
| GET | /sessions/{sid}/approvals | Pending approvals |
| POST | /sessions/{sid}/approvals/{apid} | Resolve approval |
| GET | /logs/{sid}/agents/{aid}/raw | PTY output |
| GET | /logs/{sid}/agents/{aid}/audit | Executed actions |
| GET | /logs/{sid}/agents/{aid}/controller | Controller turns |
| GET | /library, /library/{run} | Projects with material; papers, ideas and reading order |
| GET | /library/{run}/paper?id=, /library/{run}/pdf?id= | One paper's note and claims; its PDF |
| PUT | /library/{run}/read | Mark a paper as read or unread |
| POST | /assistant/{run}/ask | Stream an answer about a paper, idea or file (one JSON object per line) |
| GET, DELETE | /assistant/{run}/thread?item= | A document's conversation |
| POST | /assistant/{run}/explain | Write and keep a step-by-step explanation of a paper, streamed the same way |
| GET | /assistant/{run}/explanation?item= | The saved explanation, or null |
| GET | /reports, /sessions/{sid}/reports | Report library |
| GET | /reports/{run}/files, /reports/{run}/file?path= | Browse and read artifacts |
| POST | /reports/{run}/compile | Rebuild one report |
| GET | /agents | Agents of every loaded run |
| GET, PUT | /settings | Runtime settings (no secrets) |
| GET, PUT | /prompts, /prompts/{name} | Role prompts and overrides |
| GET, POST | /services, /services/{id}/{action} | Test or restart local services |
| GET | /search, /servers, /system | Search, server inventory, machine load |

## Configuration

| Setting | Default | Purpose |
|---|---|---|
| DEVIN_ORCH_AGENT_CLI | claude-code | Default CLI: claude-code, codex, opencode, devin |
| DEVIN_ORCH_REQUIRE_LATEX_REPORTS | true | Refuse stage markers until the report builds |
| DEVIN_ORCH_MAX_STAGE_REJECTIONS | 5 | Rejections of one stage before a human decides; 0 = no limit |
| DEVIN_ORCH_CONFIG_DIR | repository config/ | Dashboard changes to settings and prompts |
| DEVIN_ORCH_SEARXNG_CONTAINER | searxng-core | Container the dashboard may restart |
| DEVIN_ORCH_<CLI>_COMMAND / _MODEL / _EXTRA_ARGS | per CLI | Per-CLI executable, model, extra flags |
| DEVIN_ORCH_AGENT_PLUGINS | unset | Extra adapters as module:Class list |
| DEVIN_ORCH_DEVIN_COMMAND | devin | Devin executable |
| DEVIN_ORCH_DEVIN_MODEL | swe-2-high | Role model |
| DEVIN_ORCH_DEVIN_EXTRA_ARGS | --respect-workspace-trust false | Transport flags; session mode selects permissions |
| DEVIN_ORCH_EXPORT_TRACES | true | Devin traces |
| DEVIN_ORCH_LLM_BASE_URL | OpenRouter | Controller endpoint |
| OPENROUTER_API_KEY | unset | Default credential |
| DEVIN_ORCH_LLM_API_KEY | OpenRouter key | Credential override |
| DEVIN_ORCH_LLM_MODEL | z-ai/glm-5.3-flash | Controller model |
| DEVIN_ORCH_LLM_MAX_TOKENS | 0 | Provider default |
| DEVIN_ORCH_WORKSPACE_ROOT | repository runs/ | Workspace root |
| DEVIN_ORCH_LOG_DIR | repository logs/ | Recorder root |
| DEVIN_ORCH_PYTHON | running Conda interpreter | Python executable recorded for agents |
| DEVIN_ORCH_CONDA_ENV | current Conda environment | Required environment name |
| SEARXNG_URL | http://127.0.0.1:8080 | Logged research discovery endpoint |
| DEVIN_ORCH_SERVERS_FILE | repository servers.json | Private 0600 server inventory used only through the restricted broker |
| DEVIN_ORCH_QUIET_MS | 1200 | Idle threshold |
| DEVIN_ORCH_POLL_S | 0.1 | PTY polling |
| DEVIN_ORCH_MAX_RETRIES | 2 | Retry limit |
| DEVIN_ORCH_AGENT_TIMEOUT | 0 | Attempt timeout |

## Verification

~~~bash
conda run -n research-agents scripts/check.sh   # tests in shards, UI build, UI lint
~~~

Tests cover prompt composition, project-scoped PTYs, approval isolation, exact-once approval execution, markers, recorder writes, workspace containment, brief conflicts, API responses, and terminal behavior.
