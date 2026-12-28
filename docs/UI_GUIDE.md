# Dashboard Guide

Everything in the system can be started, watched and controlled from the dashboard. This guide goes through it page by page.

- [Start the dashboard](#start-the-dashboard)
- [Finding your way around](#finding-your-way-around)
- [Work](#work): Dashboard, Projects, Approvals, Agents
- [Start a project](#start-a-project)
- [The project page](#the-project-page)
- [The agent page](#the-agent-page)
- [Knowledge](#knowledge): Library, Reports, Search
- [Administration](#administration): Compute, Prompts, Services, Settings, Setup
- [When to step in](#when-to-step-in)
- [Checking that a project is really finished](#checking-that-a-project-is-really-finished)
- [Recovering a stuck or stopped project](#recovering-a-stuck-or-stopped-project)

## Start the dashboard

~~~bash
cd dashboard && npm install && npm run build && cd ..
conda run --no-capture-output -n research-agents \
  python -m uvicorn orchestrator.app:app --host 127.0.0.1 --port 8765 --timeout-graceful-shutdown 10
~~~

Open **http://127.0.0.1:8765/**. After rebuilding the dashboard, reload the page. If a page says that the server can't show something yet, the server is older than the dashboard: restart it.

## Finding your way around

- **Sidebar:** every page, in three groups. A badge on **Approvals** counts what is waiting for you, one on **Agents** counts running agents, and one on **Setup** counts problems. The latest projects are listed below. **Collapse** shrinks the sidebar to icons. On phones it opens from the menu button.
- **Find anything (Ctrl K or Cmd K):** type part of a name to jump to a page, project or agent, start a project, or search the web.
- **Online / Offline / Controller error:** the server's state. Click it to open **Services**.
- **Theme:** follows your system. The button next to the server state switches between system, light and dark.
- **Links:** the selected tab, report, file and filter are part of the address, so any view can be bookmarked or shared.
- **Keyboard:** Tab reaches every control. In a tab bar, the arrow keys, Home and End switch tabs. Esc closes dialogs.

## Work

### Dashboard

![Dashboard](assets/dashboard.png)

The four tiles count what waits for you, running projects, completed projects and reports; click one to open its page. If something needs you, it is listed right below and can be answered there. Then come running and recent projects, templates for a new project, the newest reports and the load on this machine.

Setup is a single line while everything is ready. It becomes a list of fixes only when something required fails.

### Projects

Every project in one table. Search by name, goal or CLI, filter by status, and click a column header to sort. Each row can be resumed, stopped or archived. Archived projects leave every list but keep their files; the **Archived** filter shows them with a **Restore** button.

| Status | Meaning |
|---|---|
| **Needs you** | An approval or an agent question is waiting. |
| **Running** | An agent is working. |
| **Stopped** | Nothing is running and the project isn't finished. Click **Resume**. |
| **Completed** | Every stage passed its reviews. |
| **Failed** | An agent ended with an error. Check its terminal, then resume. |

Removing a project stops its agents. Its files and logs stay on disk.

### Approvals

The inbox for everything that waits on a person, across all projects.

- **Approval:** the controller wants to press a key or send text that the safety rules flag. You see the risk, the exact input, the terminal text it answers and the controller's reason. **Approve** sends exactly that, once. **Deny** dismisses the prompt. The optional note is recorded with your decision.
- **Question:** the agent asked something, or the controller was unsure and escalated. Your reply is typed into the agent's terminal. If the agent isn't running, the reply is saved for its next start.

### Agents

Every agent of every project loaded in the server, with its status, CLI, model and attempts. From a row you can pause, continue, stop or restart the agent, send it a message, or open its terminal.

## Start a project

Click **New project**. Nothing starts until the last step.

1. **Basics:** the research topic and a template. *Full research* runs survey, methodology, experiments and paper. *Literature survey* stops after the survey. *Experiments and paper* starts from a hypothesis you already have. The project ID and the workspace folder in `runs/` are filled in for you.
2. **Brief:** the goal, the constraints (one enforceable rule per line) and `PROJECT_BRIEF.md`, which every agent reads before acting. It is written from the fields until you edit it. A useful brief names the research question, evidence rules, datasets and licences, baselines and metrics, compute limits, required artifacts and what would count as failure.
3. **Agents:** the CLI for the project, with the server's default selected. Each agent can use another CLI or model, or get an extra instruction.
4. **Review:** the approval mode and a last readiness check.

| Approval mode | What happens |
|---|---|
| **Autonomous** | The controller answers low- and medium-risk prompts. It needs a working controller model. |
| **Manual** | Medium-risk prompts, such as installing packages, wait for you too. |

High-risk actions (deleting data, pushing, publishing, deploying, touching secrets) wait for a person in both modes. That can't be switched off.

## The project page

![Project page](assets/project.png)

The banner says in one sentence what is happening and offers the action that fits: **Resume** or **Stop**. Anything waiting for you appears below it.

| Tab | Contents |
|---|---|
| **Overview** | The pipeline: each stage with its work, critic and acceptance steps. A linked step opens the report it produced. "Sent back 2×" means reviewers rejected the stage twice; hover to read the latest reason. Below it, the latest reports and the project's agents. |
| **Hypotheses** | One page per experiment: its research questions and hypotheses, where it stands (candidate, chosen, approved, running, done or dropped), and when it last changed. The literature survey writes these pages when it proposes experiments; later stages update them. See [Hypothesis pages](results.md#hypothesis-pages). |
| **Library** | Everything the project produced, by stage, with a reading order for each idea. See [Library](#library). |
| **Reports** | The project's reports by stage, next to a large reader. |
| **Files** | Everything in `outputs/` and `experiments/`, with previews of text, Markdown, JSON, CSV, LaTeX and PDF files. |
| **Terminal** | The live screen of one agent. Type a line, press Enter, Esc or Ctrl-C, pause, stop or restart it, or send it a message. |
| **Activity** | What happened, newest first. **Key events** hides routine noise, **Everything** shows all of it, **Raw JSON** shows what was recorded. |
| **Settings** | Details, side tasks, the project brief, and removing the project. A side task is an extra agent for a one-off job; the pipeline order doesn't change. |

### Sending a message to an agent

| Choice | When to use it |
|---|---|
| **Guide the next step** | The default. The controller reads your note before its next decision; the terminal isn't touched. |
| **Type it now** | The agent is waiting at its prompt and you want to answer directly. |
| **Interrupt, then type** | The agent is going the wrong way. Presses Ctrl-C first. |

## The agent page

Click an agent's name, or **Full record** above its terminal.

| Tab | Contents |
|---|---|
| **Terminal** | The live screen and controls. |
| **Summary** | The result, attempts, times, and the ID of the conversation that a restart resumes. |
| **Output log** | Everything the agent printed. |
| **Screen replay** | The screens the controller saw, one by one. |
| **Decisions** | Each controller decision with its risk, confidence and reason. |
| **Keystrokes** | All input sent, and who sent it: the controller, a person or an automatic startup answer. |
| **Feedback** | Messages sent to the agent. |

The recorded tabs have an **Attempt** picker. Every retry or revision is kept as its own attempt.

## Knowledge

### Library

![Library with the reading order of an idea](assets/library.png)

Everything a project produced, in one place. Pick the project at the top right, then the stage in the bar: Literature survey, Methodology, Experiments, Paper writing, or Project files.

The survey stage has three lists:

- **Ideas**: each research idea with the papers to read for it, in order. *Read first* are the papers the idea names as closest work, with the reason and the page to start at. Then come papers cited in the idea's chapter, then related background. If the survey agent wrote its own order (`reading_lists.json`), that one is used.
- **Papers**: every paper, most cited in the survey first, with search and topics.
- **Reports**: the survey, the critic's and reviewer's reports, and the working files. The other stages show this list only.

A paper opens with these views:

| View | What it shows |
|---|---|
| **Summary** | Starts with the paper's overview or architecture figure, cut from the PDF page where its caption is; click it to open that page next to the text. Below it is the agent's note, laid out for reading: a plain-language explanation first, then the question, how it works, what they found and what to be careful about. Long formulas get their own line. Datasets, baselines and metrics are at the side. |
| **Explained** | A step-by-step explanation written by the assistant from the full paper: each formula with the meaning of its symbols, a small worked example, and the results in a table. Click **Explain this paper** once; it usually takes under a minute and is saved. **Write again** replaces it. |
| **Paper** | The PDF. |
| **Side by side** | The summary or the explanation next to the PDF. |
| **Claims** | What the agents took from the paper. *Open page* jumps to the source. |

**PDF not downloaded** appears only when no PDF was found for the paper. The library uses the path in the paper's record (`local_pdf` or `pdf_path`) when it is a real file inside the project, and otherwise looks in `papers_pdf/`, `outputs/literature/` and the folders under it, matching by arXiv id or file name. A path that leaves the project folder is ignored.

![A paper summary that starts with its architecture figure](assets/overview.png)

The figure is found from the captions in the first pages of the PDF (an early figure whose caption says *overview*, *architecture* or *framework* wins). A paper with no such caption, or no PDF, shows no figure.

**Mark as read** keeps your progress on the server; **Previous** and **Next** follow the reading order. Paper ids and page numbers in the text are links.

![A paper explained step by step](assets/explained.png)

**Resize any pane** by dragging the divider between the list, the text, the PDF and the assistant. With the keyboard, Tab to a divider and use the arrow keys. Double-click it, or press Home, to go back to the default. Sizes are remembered in your browser. On narrow screens text and PDF are stacked, and the divider moves up and down.

![Focus mode with a paper and the assistant](assets/focus.png)

**Focus** fills the screen with what you are reading. Press Esc to leave.

**Ask assistant** opens a chat about the open paper, idea or report. It reads that document, and for a paper also the idea you came from. Page numbers in its answers open that page. Select text in a summary first to ask about that passage; text inside a PDF has to be pasted. Each document keeps its own chat until you clear it. The assistant cannot change files or talk to the agents. Its model is under **Settings**, its instructions under **Prompts**, its tokens under **Usage**.

Focus and the assistant also work under **Reports**.

### Reports

![Report reader](assets/reports.png)

Every report from every project, grouped by project. Search by title, project or stage, or filter by kind: paper, stage report, critique or review.

LaTeX reports open as PDF and Markdown is shown formatted. **Source** shows the text behind a report. **Open** uses a new browser tab, **Download** saves the file.

| Badge | Meaning |
|---|---|
| **PDF out of date** | The source changed after the PDF was built. Click **Rebuild**. |
| **Not built** | There is no PDF yet. Click **Build PDF**, or read the source. |
| **Build failed** | LaTeX reported an error. Open the log above the reader. The last PDF that worked is still shown. |

### Search

Searches papers, code and the web through the local SearXNG, the same source the agents use. The page names engines that didn't answer.

## Administration

### Compute

CPU, memory, disk and GPU use of this machine, and the remote servers agents may use with their limits and allowed commands. Remote servers are defined in `servers.json`; passwords never reach the browser. On MSI laptops it also shows the fans; they can run at full speed whenever a run uses the GPU, see [Operations](OPERATIONS.md#laptop-fans).

### Usage

Tokens per project, for Claude Code agents, their subagents and the controller. Open a project's **Usage** tab to see them by agent, model and subagent. Counts come from Claude Code's own transcripts and are kept with the project's logs. Other CLIs don't report theirs, so they are listed as not counted.

### Prompts

The instructions of every role, of the controller, and those shared by all agents. Edit and **Save**, compare your version with the built-in one, or **Reset**. A change applies the next time an agent starts.

### Services

SearXNG, the controller model and LaTeX, each with its state and a **Test now** button. SearXNG can also be restarted.

### Settings

The orchestrator's runtime settings. Each shows where its value comes from: set here, from `.env`, or the default. **Reset** returns to the value from `.env` or the default. Settings marked "needs restart" apply after the server restarts.

API keys and passwords are only shown as configured or not configured. Set them in `.env` on the server.

### Setup

Readiness checks with a fix for each problem, and the agent CLIs found on the server.

## When to step in

Leave agents alone while they search, download, build or train; interrupting wastes work. Step in when:

- something is listed under **Approvals**
- an agent has been idle at its prompt for a long time
- an agent failed
- you see an evidence problem, such as an unverified source or a metric that doesn't match the claim

Prefer **Guide the next step** over interrupting.

## Checking that a project is really finished

A project is **Completed** only after the reviewer approved every stage. Before trusting the results, check:

1. **Critiques:** every stage has one, and it shows real adversarial checks.
2. **Reviews:** every stage has one, and it approves the right stage.
3. **Files:** the required artifacts exist.
4. **Evidence:** claims lead to primary sources or recorded metrics.
5. **Failures:** failed and negative runs are still recorded.
6. **Paper:** it builds, and the reproduction commands work.

The first two are under **Reports**, the rest under **Files**.

## Recovering a stuck or stopped project

1. Open the project and read the banner.
2. If something is waiting for you, answer it.
3. Look at the agent's **Terminal** and, in its full record, at **Decisions**.
4. If the project is stopped, click **Resume**. The stage continues its earlier conversation if one was recorded. Otherwise it starts again, keeping all files and earlier attempts.
5. Use **Restart** only when the agent clearly can't make progress.

If the header says **Controller error**, open **Services** and test the controller model. Temporary errors are retried by themselves; for others, fix the key in `.env` or the model under **Settings**.

Projects stay listed after the server restarts, but their agents don't start by themselves. Click **Resume** to continue.
