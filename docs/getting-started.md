# Getting started

## 1. Prerequisites

| Need | Why |
|---|---|
| Conda env named `research-agents` | All Python runs here. Never install into base Conda or the system Python. |
| At least one **authenticated** agent CLI | `devin`, `claude`, `codex`, or `opencode` on your `PATH`. |
| Node.js + npm | To build the dashboard. |
| Local [SearXNG](https://docs.searxng.org/) with the JSON API (usually `http://127.0.0.1:8080`) | Literature search and claim verification go through it, so every query is logged. |
| TeX Live (`pdflatex`, `bibtex`) | Every stage hands over a compiled LaTeX report. |
| An OpenRouter key (or any OpenAI-compatible endpoint) | Only needed for **Autonomous** mode. |

## 2. Install

~~~bash
conda run -n research-agents python -m pip install -r requirements.txt
cd dashboard && npm install && npm run build && cd ..
~~~

## 3. Configure

~~~bash
cp .env.example .env
~~~

Then edit `.env`:

- Set `OPENROUTER_API_KEY`.
- Optionally pick another default agent CLI with `DEVIN_ORCH_AGENT_CLI`. You can also change it later on the Settings page.

`.env` is private, so never commit it.

## 4. Start

~~~bash
conda run --no-capture-output -n research-agents \
  python -m uvicorn orchestrator.app:app --host 127.0.0.1 --port 8765 --timeout-graceful-shutdown 10
~~~

Open **http://127.0.0.1:8765/**. The dashboard says whether everything is ready. If not, **Setup** lists what to fix.

> Build the dashboard *before* starting the server. For UI development, keep the server on port 8765, run `npm run dev` in `dashboard/`, and open the Vite URL.

## 5. Check it works (optional)

~~~bash
conda run -n research-agents scripts/check.sh   # all tests, UI build and lint, in parallel
curl -s http://127.0.0.1:8765/agent-clis    # which CLIs the server can see
~~~

## 6. Start your first project

Click **New project**. The form has four steps:

| Step | What you fill in |
|---|---|
| **Basics** | A template (*Full research*, *Literature survey*, *Experiments and paper*), the topic and a name. |
| **Brief** | The goal, constraints (one per line) and `PROJECT_BRIEF.md`. A good brief states the research question, evidence rules, datasets, compute and storage limits, evaluation, required artifacts and publication target. |
| **Agents** | The agent CLI, and per agent a different CLI, model or extra instructions if you want them. |
| **Review** | The approval mode and a readiness check, then the start button. |

The brief is written to the workspace before any agent starts. A workspace that already has a *different* brief is refused, never overwritten.

![The Agents step: one CLI for the project, or a different one per agent](assets/agent-clis.png)

Next: the [dashboard guide](UI_GUIDE.md).

## Try it without agents

~~~bash
conda run --no-capture-output -n research-agents python docs/demo/serve.py
~~~

This starts the dashboard on http://127.0.0.1:8790 with two sample projects and scripted agents. It uses a temporary folder, so your projects and settings are not touched. The images in these docs come from it.
