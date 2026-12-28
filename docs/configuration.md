# Configuration

All settings are environment variables, usually set in `.env`. [`.env.example`](https://github.com/vanshnawander/autonomus-agent/blob/master/.env.example) lists them with defaults. The ones you are most likely to change:

| Variable | Default | Purpose |
|---|---|---|
| `OPENROUTER_API_KEY` | — | Controller credential (or `DEVIN_ORCH_LLM_API_KEY`). |
| `DEVIN_ORCH_LLM_MODEL` | `z-ai/glm-5.3-flash` | Controller model. |
| `DEVIN_ORCH_LLM_BASE_URL` | OpenRouter | Any OpenAI-compatible endpoint. |
| `DEVIN_ORCH_AGENT_CLI` | `claude-code` | Default CLI: `claude-code`, `codex`, `opencode`, `antigravity`, `devin`. |
| `DEVIN_ORCH_<CLI>_MODEL` | CLI's own default | Model per CLI, e.g. `DEVIN_ORCH_CLAUDE_CODE_MODEL=opus`, `DEVIN_ORCH_OPENCODE_MODEL=openrouter/…`. Devin uses `DEVIN_ORCH_DEVIN_MODEL` (default `swe-2-high`). |
| `DEVIN_ORCH_<CLI>_COMMAND` | `claude` / `codex` / `opencode` / `agy` / `devin` | Path to the CLI if it is not on `PATH`. |
| `DEVIN_ORCH_WORKSPACE_ROOT` | `./runs` | Where project workspaces are created. |
| `SEARXNG_URL` | `http://127.0.0.1:8080` | Local search endpoint. |
| `DEVIN_ORCH_REQUIRE_LATEX_REPORTS` | `true` | Refuse to finish a stage until its LaTeX report builds, and the literature survey until it has written a hypothesis page. |
| `DEVIN_ORCH_MAX_STAGE_REJECTIONS` | `5` | Times a stage may be sent back before you are asked. |
| `DEVIN_ORCH_CONFIG_DIR` | `./config` | Settings and prompt changes made in the dashboard. |
| `DEVIN_ORCH_SERVERS_FILE` | `./servers.json` | Optional remote compute inventory (see `servers.example.json`). |

<details>
<summary>Full example <code>.env</code></summary>

~~~dotenv
OPENROUTER_API_KEY=sk-or-v1-REPLACE_ME
DEVIN_ORCH_LLM_BASE_URL=https://openrouter.ai/api/v1
DEVIN_ORCH_LLM_MODEL=z-ai/glm-5.3-flash
DEVIN_ORCH_LLM_TEMP=0.2
DEVIN_ORCH_LLM_MAX_TOKENS=0

DEVIN_ORCH_AGENT_CLI=claude-code
# DEVIN_ORCH_CLAUDE_CODE_MODEL=opus
# DEVIN_ORCH_CODEX_MODEL=gpt-5-codex
# DEVIN_ORCH_OPENCODE_MODEL=openrouter/z-ai/glm-5.3-flash

DEVIN_ORCH_WORKSPACE_ROOT=/absolute/path/to/autonomus-agent/runs
DEVIN_ORCH_PYTHON=/absolute/path/to/envs/research-agents/bin/python
DEVIN_ORCH_CONDA_ENV=research-agents
SEARXNG_URL=http://127.0.0.1:8080
DEVIN_ORCH_SERVERS_FILE=/absolute/path/to/autonomus-agent/servers.json
~~~

</details>

Most of these can also be changed on the dashboard's **Settings** page; those changes are stored in `config/settings.json` and win over `.env`. Agent prompts can be edited on the **Prompts** page. Keys, executable paths, and the high-risk approval gate cannot be changed from the browser, and the dashboard never shows your keys.

## Running at no cost

The whole pipeline can run on free models with OpenCode and one OpenRouter key:

~~~dotenv
OPENROUTER_API_KEY=sk-or-v1-...
DEVIN_ORCH_AGENT_CLI=opencode
DEVIN_ORCH_OPENCODE_MODEL=openrouter/nvidia/nemotron-3-ultra-550b-a55b:free
DEVIN_ORCH_LLM_MODEL=nvidia/nemotron-3-ultra-550b-a55b:free
~~~

Free model ids change often: list the current ones with `opencode --standalone models | grep free`. Free models are rate-limited and slow (a reply can take a minute or more), so use them to try the system, not for a real study. Details: [docs/AGENT_PLUGINS.md](AGENT_PLUGINS.md#opencode-2).

## Approval modes

Each run has its own approval mode.

| Risk | Manual | Autonomous |
|---|---|---|
| Low (e.g. reading files) | Controller proceeds | Controller proceeds |
| Medium (e.g. `pip install`, `git commit`) | **Waits for you** | Controller may proceed |
| High (e.g. `rm -rf`, `git push`, secrets, deploys, `sudo`) | **Waits for you** | **Waits for you** |

High-risk gating cannot be turned off. Autonomous mode needs a controller API key, and creating an autonomous run fails early without one.
