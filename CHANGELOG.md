# Changelog

What changed in each version. New work is listed under *Unreleased* until its version is published.

## Unreleased

- Docs: links to the documentation show a title, description and picture when shared on X, Slack and similar, including the site's root address. `docs/demo/social_card.py` redraws the picture.
- Docs: diagrams of the pipeline, the architecture and the approval path, new screenshots of a paper's overview figure and the agent-CLI picker, a retaken demo GIF, and Antigravity added to every CLI list. `docs/demo/diagrams.py` redraws the diagrams and `docs/demo/capture.py` retakes the images.
- Added the Antigravity CLI (`agy`, key `antigravity`) as a fifth agent CLI: folder-trust and approval-menu handling, resume with `--conversation`, trace copy, and a pause when the model stays unavailable. See `docs/AGENT_PLUGINS.md`.
- Fixed: the Library showed papers as not downloaded when a record named its PDF (`local_pdf`, `pdf_path`) or the file sat in a nested survey folder such as `<topic>/papers/raw`. Both now count, for files inside the run only.
- A paper's summary now opens with its overview or architecture figure, taken from the PDF page whose caption describes it. Click it to open that page beside the text.
- Critics reject when a repair is still needed, even a small one, because an approval goes straight to the reviewer and the listed repairs were never made.
- Fixed: the Library missed downloaded papers kept in one folder per paper (`pdf/<id>/paper.pdf`) and showed them as not downloaded.
- Fixed: a server asked to stop kept driving its agents while the dashboard held event streams open, so a restarted server and the old one could run the same agents twice. Agents now stop at once, and the start command limits the wait for open connections to 10 seconds.
- Surveys search in at most three rounds per area, then read the code of the closest works for mistakes and room for improvement (`code_analysis.md`). Methodology and experiments build on existing code instead of writing it from scratch.
- The fans of an MSI laptop run at full speed while a run uses its GPU, and return to automatic a minute after. Needs `scripts/setup_fan_control.sh` once; the switch is under **Settings > This machine**.
- Critics have a command that lists the risky commands agents ran, so their audit no longer waits for an approval.
- Agents are told to write prose with their file tool, because text that only mentions a dangerous command inside a shell command stops the run for an approval.
- Fixed: while the controller waited, up to five minutes, nobody read the agent's terminal. Agents that woke up meanwhile were blocked and finished stages were noticed late.
- The controller knows the project's own helper scripts and no longer rejects the critics' audit command.
- The safety gate takes `truncate` for a dangerous command only where it is one: the SQL statement or the file tool, not a word in a name or an option.
- Each experiment has a hypothesis page with its research questions and hypotheses, written by the literature survey and kept up to date by later stages. The survey cannot finish without one. Read them in the project's new **Hypotheses** tab.

## 0.1.0 - 2026-12-23

The first numbered version.

### Research pipeline

- Four stages, each followed by a critic and a reviewer: literature survey, methodology, experiments and paper.
- Works with Claude Code, Devin, Codex and OpenCode, including OpenCode 2. Other CLIs can be added as plugins.
- Every stage must hand over a compiled LaTeX report before the next one starts.
- Extra agents can work on their own task beside the pipeline. The controller judges them by that task.
- Runs continue after a restart from the saved conversation, and tokens are tracked per project and agent.

### Dashboard

- One portal for projects, approvals, agents, reports, search, compute, usage, prompts, services and settings.
- Library with papers in reading order for each idea, summaries laid out for reading, PDFs, and claims linked to their page.
- Step-by-step explanations of papers, and an assistant that answers questions about the open document.
- Full-screen focus mode, resizable panes, light and dark themes, and layouts for phones and tablets.

### Safety

- Risky actions always wait for a person. The whole request is judged, and nothing around it.
- Permission menus are recognised even when leftover text is drawn over them.
- Remote servers are reached only through a helper with fixed folders, commands and time limits.

### Documentation

- Documentation site with a guide to every page, and a demo project with scripted agents.
- One version number for the server, the dashboard and the documentation, and a version menu on the site.
