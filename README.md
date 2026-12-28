# Autonomous Research Orchestrator

Run a full research project (literature survey → methodology → experiments → paper) with terminal coding agents. An adversarial **critic** and an independent **reviewer** check every stage, and a person approves anything risky.

![Approving a request, then reading a paper with an explanation and the assistant](docs/assets/demo.gif)

**[Documentation](https://vanshnawander.github.io/autonomus-agent/)** · [Getting started](docs/getting-started.md) · [Dashboard guide](docs/UI_GUIDE.md) · [Contributing](#contributing)

> **Work in progress.** Interfaces may still change. Bug reports, design feedback and new agent integrations are welcome.

## What it looks like

| Follow projects and answer agents | Read papers in order, by idea |
|---|---|
| ![Dashboard with an approval request](docs/assets/dashboard.png) | ![Library with a reading order](docs/assets/library.png) |
| **Every paper opens on its overview figure** | **Get any paper explained step by step** |
| ![A paper summary starting with the architecture figure](docs/assets/overview.png) | ![A paper explained step by step](docs/assets/explained.png) |
| **Read next to the PDF and ask questions** | **Check every report** |
| ![Focus mode with a PDF and the assistant](docs/assets/focus.png) | ![Report reader](docs/assets/reports.png) |

The images show sample data. After the [quick start](#quick-start) install, you can click through it yourself without any agents: `conda run --no-capture-output -n research-agents python docs/demo/serve.py`, then open http://127.0.0.1:8790.

## How it works

![Four stages, each followed by a critic and a reviewer, with you approving risky steps](docs/assets/pipeline.svg)

Each work stage is followed by two gates. Either gate can **reject** the work and send it back to that stage with reasons.

| Part | What it does |
|---|---|
| **Agents** | One CLI coding agent per role (Claude Code, Codex, OpenCode, Antigravity, Devin, …), each in its own terminal and working in the project folder. |
| **Controller** | An LLM reached through an OpenAI-compatible API (OpenRouter by default). It reads each agent's screen and chooses **one** action: wait, type, press a key, approve a menu, or ask you. |
| **Safety gate** | Checks every keystroke against risk rules. High-risk actions always wait for a person. |
| **Stage markers** | A stage advances only when the agent prints an exact marker such as `AGENT_DONE methodology` or `APPROVE methodology`. The controller cannot advance the pipeline on its own judgement. |
| **Reports** | Each stage hands over a LaTeX report compiled to PDF. A stage cannot finish until it builds. |
| **Dashboard** | Runs everything: projects, approvals, agents, reports, search, prompts, services, and settings. |

## Supported agent CLIs

![The agent step of the new-project form: pick one CLI for the project, or one per agent](docs/assets/agent-clis.png)

Choose the CLI for a whole run, or per agent, and mix them in one run. For example, Claude Code can run experiments while Codex acts as the critic.

| CLI | Key | Resume | Notes |
|---|---|---|---|
| [Claude Code](https://claude.com/claude-code) | `claude-code` | ✅ | Default. Session ID assigned at launch; folder trust handled automatically. |
| [Devin CLI](https://devin.ai) | `devin` | ✅ | Needs an active Devin plan. |
| [Antigravity CLI](https://antigravity.google) | `antigravity` (`agy`) | ✅ | Gemini models. Accept-edits mode; a model that stays unavailable pauses the agent. Check one works with `agy -p hi --model <id>`. |
| [Codex CLI](https://github.com/openai/codex) | `codex` | ✅ | Sandboxed to the workspace; its self-update prompt is always skipped. |
| [OpenCode](https://opencode.ai) | `opencode` | ✅ | OpenCode 2.x and 1.x. Works with any provider configured in OpenCode, including free models. |

You can add other CLIs as plugins without touching the orchestrator core. See **[docs/AGENT_PLUGINS.md](docs/AGENT_PLUGINS.md)** for per-CLI settings, known limits, and how to write a plugin.

## Quick start

You need Node.js, TeX Live, a local [SearXNG](https://docs.searxng.org/), a Conda environment named `research-agents`, and at least one agent CLI you are logged in to.

~~~bash
conda run -n research-agents python -m pip install -r requirements.txt
cd dashboard && npm install && npm run build && cd ..
cp .env.example .env        # then add your keys; never commit this file
conda run --no-capture-output -n research-agents \
  python -m uvicorn orchestrator.app:app --host 127.0.0.1 --port 8765 --timeout-graceful-shutdown 10
~~~

Open **http://127.0.0.1:8765/** and click **New project**. Step by step: [Getting started](docs/getting-started.md).

## Safety guarantees

- **People approve risky actions.** Destructive commands, secret access, pushes, publishing, deployments, and remote access always need a person.
- **Only markers advance stages.** Stages advance on exact markers printed by the agent, never on the controller's opinion.
- **One-time approvals only.** On CLI approval menus, the controller may only pick the one-time option, never "don't ask again" or "allow always".
- **Bypass flags are stripped.** Permission-bypass flags (e.g. `--dangerously-skip-permissions`, OpenCode's `--auto`) are removed from any CLI's extra arguments.
- **Approvals match what was reviewed.** If the approval prompt changes while the controller is deciding, its keystroke is discarded and the new prompt is evaluated from scratch.
- **The controller supervises, it does not do the work.** It may not type commands or deliverables for an agent, and a CLI that reports a provider or login error is handed to a person.
- **Adversarial review.** The critic attacks reasoning, novelty, confounds, code paths, and evidence. The reviewer then independently accepts or rejects. Either can send work back.
- **Reproducibility.** Agents record sources, commands, versions, hashes, seeds, failed runs, and claim-to-evidence mappings.

## Documentation

| Page | Read it to… |
|---|---|
| [Getting started](docs/getting-started.md) | Install, configure and start a first project. |
| [Dashboard guide](docs/UI_GUIDE.md) | Learn every page, including the library and the assistant. |
| [Configuration](docs/configuration.md) | Set models, limits and approval modes, or run on free models. |
| [Agent CLIs](docs/AGENT_PLUGINS.md) | Set up a specific CLI or add a new one. |
| [Results and recovery](docs/results.md) | Find outputs and logs, and resume after a restart. |
| [Operations](docs/OPERATIONS.md) | Run and monitor studies day to day. |
| [Troubleshooting](docs/troubleshooting.md) | Fix common problems. |
| [Architecture](docs/ARCHITECTURE.md) and [HTTP API](docs/api.md) | Understand or script the system. |
| [Versions and releases](docs/releases.md), [changelog](CHANGELOG.md) | See what changed, or publish a version. |
| [Quality audit](docs/RESEARCH_QUALITY_AUDIT.md), [maintainer handoff](docs/MAINTAINER_HANDOFF.md), [roadmap](TODO.md) | Work on the project itself. |

## Contributing

1. Open or reference an issue before starting a large change.
2. Keep changes focused and add tests (`conda run -n research-agents python -m pytest -q`).
3. For dashboard changes, run `npm run build` and `npm run lint` in `dashboard/`. After a visible change, retake the images with `docs/demo/capture.py`.
4. Preview the docs with `pip install -r docs/requirements.txt` and `mkdocs serve`.
5. Describe your change under *Unreleased* in [CHANGELOG.md](CHANGELOG.md). [Releases](docs/releases.md) explains version numbers.
6. Never commit `.env`, API keys, `servers.json`, run artifacts, or private traces.

New agent CLI integrations are especially welcome. Start with [docs/AGENT_PLUGINS.md](docs/AGENT_PLUGINS.md).
