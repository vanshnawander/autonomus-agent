# Operations Runbook

## Preconditions

~~~bash
conda env list
conda run -n research-agents python --version
devin models list          # or: opencode models / codex --version / claude --version
curl -fsS http://127.0.0.1:8765/agent-clis   # after starting the API: installed CLI plugins
curl -fsS 'http://127.0.0.1:8080/search?q=orchestrator&format=json'
conda run -n research-agents python -m pip install -r requirements.txt
~~~

Confirm the default CLI (`DEVIN_ORCH_AGENT_CLI`, default claude-code) is authenticated and its model is available to your account. See docs/AGENT_PLUGINS.md for per-CLI settings. Never use base Conda, system Python, or bare pip.

## Configure

~~~bash
cp .env.example .env
~~~

Set credentials only in private .env; never put them in a brief, API payload, feedback message, log, or commit.

~~~dotenv
OPENROUTER_API_KEY=sk-or-v1-REPLACE_ME
DEVIN_ORCH_LLM_BASE_URL=https://openrouter.ai/api/v1
DEVIN_ORCH_LLM_MODEL=z-ai/glm-5.3-flash
DEVIN_ORCH_LLM_MAX_TOKENS=0
DEVIN_ORCH_DEVIN_MODEL=swe-2-high
DEVIN_ORCH_DEVIN_EXTRA_ARGS=--respect-workspace-trust false
DEVIN_ORCH_EXPORT_TRACES=true
DEVIN_ORCH_PYTHON=/absolute/path/to/envs/research-agents/bin/python
DEVIN_ORCH_CONDA_ENV=research-agents
DEVIN_ORCH_SERVERS_FILE=/absolute/path/to/autonomus-agent/servers.json
SEARXNG_URL=http://127.0.0.1:8080
~~~

DEVIN_ORCH_WORKSPACE_ROOT may override the default runs/ directory. Session workspaces stay relative to this root.

## Build And Start

Build the dashboard before FastAPI:

~~~bash
cd dashboard && npm install && npm run build && cd ..
conda run -n research-agents scripts/check.sh
conda run --no-capture-output -n research-agents \
  python -m uvicorn orchestrator.app:app --host 127.0.0.1 --port 8765 --timeout-graceful-shutdown 10
~~~

Open http://127.0.0.1:8765/. Use --reload only for development because reload stops in-memory sessions.

## Start A Project

1. Click **New project** and choose a template.
2. Give it a unique name and a topic.
3. Enter the goal and one enforceable constraint per line.
4. Write the full brief: question, hypotheses, source policy, datasets and licenses, compute and storage limits, Conda environment, seeds, baselines, ablations, metrics, artifacts, venue, and rejection criteria.
5. Choose the agent CLI, then the approval mode.
6. Keep both the critic and the reviewer for publishable work, and start.

The server creates the workspace and writes PROJECT_BRIEF.md before any agent starts. Absolute paths, paths that leave the workspace, and replacing a different existing brief are rejected.

## Approval Modes

**Manual approvals**: the OpenRouter controller still guides Devin, but medium-risk terminal confirmations pause for a person. Use this for new projects, dependencies, unfamiliar repositories, or expensive changes.

**Autonomous**: the controller may execute low- and medium-risk operations. It requires a configured controller and records every decision and action.

Both modes require a human for high-risk actions. Session configuration cannot bypass destructive-command, secret, push, publish, deployment, or major external-effect gates.

## Monitor Without Micromanaging

- Let changing output and declared long-running commands continue.
- Use the pipeline view for work stages, critic gates, and reviewer gates.
- Inspect terminal, controller, and audit views when a decision is questionable.
- Resolve an approval only after reading its command and terminal context.
- Prefer context feedback; use immediate or interrupt feedback only when necessary.
- Restart only after confirming a process exited or cannot recover.

Normal paper retrieval and project-local commands may proceed in autonomous mode when classified below high risk. The controller waits while work progresses.

## Laptop Fans

On an MSI laptop the server can run the fans at full speed (Cooler Boost) while a run uses the local GPU, and hand them back to the laptop a minute after the last GPU process ends. Set it up once:

~~~bash
sudo scripts/setup_fan_control.sh          # installs a driver, then asks you to reboot
scripts/setup_fan_control.sh --check       # after the reboot
~~~

The script installs the open-source [msi-ec](https://github.com/BeardOverflow/msi-ec) driver at a fixed version and lets your user write the fan switch, nothing else. The driver refuses to load on firmware it doesn't know. With Secure Boot on, the script asks for a password that you type once in the blue screen of the next start.

- Turn it off under **Settings > This machine**, or undo everything with `sudo scripts/setup_fan_control.sh --remove`.
- Only programs started from a run folder count, not games or your other work.
- If you turn the fans on or off yourself, the server leaves your choice alone.

## Evidence And Search

Use `python orchestrator/searxng.py '<query>' --url "$SEARXNG_URL" --output outputs/literature/search_log.jsonl` for discovery and retain raw queries and decisions. Direct retrieval of a primary source discovered there is allowed when its URL and retrieval command are logged. Search snippets are not evidence.

For remote experiments, copy `servers.example.json` to private `servers.json`, set mode 0600, and use only `python orchestrator/server_inventory.py --file servers.json inspect` and `... run <server> -- <command>`. The experiment agent must not invoke SSH tools directly.

Typical literature artifacts:

~~~text
outputs/literature/search_log.jsonl
outputs/literature/sources.jsonl
outputs/literature/claims.csv
outputs/literature/papers/
outputs/literature/repositories.json
~~~

## Recorded State

~~~text
logs/<session-id>/
  manifest.json
  events.jsonl
  handoffs.jsonl
  traces/<agent-id>/<attempt>.json
  agents/<agent-id>/
    sessions.jsonl
    sessions/<attempt>/
      raw.pty.log
      screen_snapshots.jsonl
      controller.jsonl
      audit.jsonl
      feedback.jsonl
      summary.json
~~~

Use the UI attempt selector for retries and reviewer revisions. Do not edit prior logs or immutable experiment results.

## API Fallback

Create session.json:

~~~json
{
  "session_id": "study-001",
  "workspace": "study-001",
  "approval_mode": "manual",
  "goal": "Conduct an evidence-grounded study and produce a reviewed paper.",
  "constraints": [
    "Use local SearXNG for discovery.",
    "Use the research-agents Conda environment only."
  ],
  "project_brief": "# Project Brief\n\n## Research question\n...\n\n## Required evidence\n...\n",
  "agents": [
    {"agent_id": "literature", "role": "literature-survey"},
    {"agent_id": "critic", "role": "critic"},
    {"agent_id": "reviewer", "role": "reviewer"},
    {"agent_id": "methodology", "role": "methodology"},
    {"agent_id": "experiments", "role": "experiment-executor"},
    {"agent_id": "writer", "role": "paper-writer"}
  ]
}
~~~

~~~bash
curl -fsS -X POST http://127.0.0.1:8765/sessions \
  -H 'Content-Type: application/json' --data-binary @session.json

curl -fsS http://127.0.0.1:8765/sessions/study-001/approvals

curl -fsS -X POST \
  http://127.0.0.1:8765/sessions/study-001/approvals/APPROVAL_ID \
  -H 'Content-Type: application/json' \
  -d '{"approved":true,"reason":"Reviewed command and terminal context"}'
~~~

## Recovery And Verification

1. Inspect GET /sessions/{sid}, the live terminal, and Approvals.
2. Read the latest audit.jsonl and controller.jsonl.
3. Resume only if a CLI session ID was captured; otherwise start a fresh attempt.
4. Recorded logs survive service restart, but live control loops are not reconstructed.

~~~bash
conda run -n research-agents scripts/check.sh
curl -fsS http://127.0.0.1:8765/health
~~~

Install a missing package only with:

~~~bash
conda run -n research-agents python -m pip install PACKAGE
~~~

Pin and log the installed version.


## Task ownership and recovery

Use one implementation worker per experiment workspace. Resume that worker with its
validated Devin session ID for revisions; do not create a new named repair agent for
every failure. Independent reviewers inspect a fixed change set and do not edit
implementation files. A completed pipeline records stage completion; current auxiliary
tasks remain visible separately and their histories are retained.

The portal controller defaults to `z-ai/glm-5.3-flash`; worker CLIs use their own default model;
both can be changed on the Settings page. Health reports controller errors separately from HTTP availability.
Permanent provider failures pause control and require correcting configuration and
restarting the backend. Preserve the worker session ID and resume the same task.
Terminal line submission uses carriage return, as required by the Devin TUI.

For grounded OCR, the active implementation owner is `integration-repair-swe2`
(existing historical ID, retained for continuity). Acceptance order: grammar and
token mapping; multimodal corruption forward; checkpointed train/inference;
independent code review; Ada tiny overfit and image-sensitivity validation; then
scientific pilots. Previous numbered fix agents are historical attempts, not extra
current workers. Do not interpret unit tests or Ada preflight as research results.
