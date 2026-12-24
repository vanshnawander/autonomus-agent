# HTTP API

The dashboard uses this same API, so anything you can do in the UI you can script.

| Endpoint | Purpose |
|---|---|
| `GET /health` | Controller status, default CLI, installed CLIs. |
| `GET /preflight` | Readiness checklist (controller, CLIs, Conda, workspace, SearXNG, server inventory). |
| `GET /agent-clis` | Available CLI plugins and their capabilities. |
| `POST /sessions` | Create and start a run. |
| `GET /sessions/all` | All runs, live and recorded, with status. |
| `GET /sessions/{sid}` | One run: pipeline, agents, current stage. |
| `GET /sessions/{sid}/events` | Live event stream (SSE). |
| `GET /sessions/{sid}/approvals` | Pending approvals. |
| `POST /sessions/{sid}/approvals/{id}` | Approve or deny. |
| `POST /sessions/{sid}/feedback` | Send feedback to an agent. |
| `POST /sessions/{sid}/agents` | Start a side task (extra agent). |
| `POST /sessions/{sid}/resume` | Resume an interrupted run. |
| `GET /library`, `GET /library/{run}` | Projects with material; papers, ideas and reading order. |
| `GET /library/{run}/paper?id=`, `GET /library/{run}/pdf?id=` | One paper's summary and claims; its PDF. |
| `POST /assistant/{run}/ask` | Stream an answer about a paper, idea or report. |
| `POST /assistant/{run}/explain`, `GET /assistant/{run}/explanation?item=` | Write a paper's step-by-step explanation; read the saved one. |
| `GET /reports`, `GET /reports/{run}/file?path=` | Reports and files. |
| `GET /sessions/{sid}/hypotheses` | One page per experiment: id, title, status, path, Markdown text, last change. |
| `GET /usage` | Tokens per project. |
| `GET /logs/{sid}/agents/{aid}/raw` | Raw terminal transcript. |
| `GET /logs/{sid}/agents/{aid}/controller` | Controller decisions. |
| `GET /logs/{sid}/agents/{aid}/audit` | Keystrokes actually sent. |

Interactive API docs are served at **http://127.0.0.1:8765/docs**.

<details>
<summary>Example: create a run with <code>curl</code></summary>

`workspace` is relative to `DEVIN_ORCH_WORKSPACE_ROOT`. `agent_cli` sets the run's default CLI. Any agent can override it with its own `agent_cli` and `model`.

~~~bash
curl -fsS -X POST http://127.0.0.1:8765/sessions \
  -H 'Content-Type: application/json' \
  --data-binary @- <<'JSON'
{
  "session_id": "reference-window-flow-001",
  "workspace": "reference-window-flow-001",
  "approval_mode": "manual",
  "agent_cli": "claude-code",
  "goal": "Adapt reference sliding-window attention to diffusion and flow models and evaluate it rigorously.",
  "constraints": [
    "Use local SearXNG for search discovery and retain the search ledger.",
    "Use the research-agents Conda environment only.",
    "Keep peak GPU memory below 6 GB and datasets below 20 GB."
  ],
  "project_brief": "# Project Brief\n\n## Research question\nHow should reference sliding-window attention be adapted for diffusion and flow models?\n\n## Deliverable\nAn auditable study, experiments, and publication-ready paper.\n",
  "agents": [
    {"agent_id": "literature", "role": "literature-survey"},
    {"agent_id": "critic", "role": "critic", "agent_cli": "codex"},
    {"agent_id": "reviewer", "role": "reviewer"},
    {"agent_id": "methodology", "role": "methodology"},
    {"agent_id": "experiments", "role": "experiment-executor"},
    {"agent_id": "writer", "role": "paper-writer"}
  ]
}
JSON
~~~

</details>
