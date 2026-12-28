# Autonomous Research Orchestrator

Run a full research project with terminal coding agents: literature survey, methodology, experiments and paper. A **critic** and an independent **reviewer** check every stage, and a person approves anything risky.

![Approving a request, then reading a paper with the assistant](assets/demo.gif)

## What you can do

<div class="grid cards" markdown>

- **Start and steer projects**

    Create a project, follow its stages, answer questions and approve risky steps from one dashboard.

    [Dashboard guide](UI_GUIDE.md)

- **Read what the agents found**

    Papers in reading order for each idea. Each opens on its overview or architecture figure, then a summary, the PDF and page-linked claims. Step-by-step explanations, a full-screen focus mode, resizable panes, and an assistant for questions.

    [Library](UI_GUIDE.md#library)

- **Use your own agent CLI**

    Claude Code, Codex, OpenCode, Antigravity or Devin, mixed as you like. Add others as plugins.

    [Agent CLIs](AGENT_PLUGINS.md)

- **Check every step afterwards**

    Terminal output, decisions, keystrokes, searches and rejected work are all kept.

    [Results and recovery](results.md)

</div>

## How it works

Each work stage is followed by two gates. Either can send the work back with reasons.

![Four stages, each followed by a critic and a reviewer, with you approving risky steps](assets/pipeline.svg)

| Part | What it does |
|---|---|
| **Agents** | One CLI coding agent per role (Claude Code, Codex, OpenCode, Antigravity, Devin, …), each in its own terminal and working in the project folder. |
| **Controller** | An LLM reached through an OpenAI-compatible API (OpenRouter by default). It reads each agent's screen and chooses **one** action: wait, type, press a key, approve a menu, or ask you. |
| **Safety gate** | Checks every keystroke against risk rules. High-risk actions always wait for a person. |
| **Stage markers** | A stage advances only when the agent prints an exact marker such as `AGENT_DONE methodology` or `APPROVE methodology`. The controller cannot advance the pipeline on its own judgement. |
| **Reports** | Each stage hands over a LaTeX report compiled to PDF. A stage cannot finish until it builds. |
| **Dashboard** | Runs everything: projects, approvals, agents, reports, search, prompts, services, and settings. |

The parts fit together like this. [Architecture](ARCHITECTURE.md) explains each one.

![Dashboard, orchestrator, controller, safety gate and agent CLIs](assets/architecture.svg)

[Get started](getting-started.md){ .md-button .md-button--primary }
