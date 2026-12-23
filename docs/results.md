# Results and recovery

Every run has two folders. Nothing is overwritten: retries get new numbered attempts.

~~~text
runs/<workspace>/            ← the research itself
  PROJECT_BRIEF.md
  outputs/literature/        report.pdf, sources, search log, per-paper notes, ideas
  outputs/methodology/       report.pdf, plan, experiment manifest
  outputs/experiments/       report.pdf
  outputs/critiques/<stage>/ report.pdf from the critic
  outputs/reviews/<stage>/   report.pdf from the reviewer
  outputs/paper/             paper.pdf, references, claim traceability
  experiments/ …             code, configs, tests
  repositories/ …            cloned reference code (commit SHAs recorded)

logs/<run-id>/               ← the audit trail
  manifest.json              stage, agents, CLIs, models, approval mode, brief hash
  events.jsonl               everything that happened, in order
  handoffs.jsonl             stage transitions and rejections
  traces/<agent>/            each CLI's own transcript (Devin, Claude Code, Codex, OpenCode)
  agents/<agent>/sessions/<attempt>/
    raw.pty.log              exact terminal output
    screen_snapshots.jsonl   what the controller saw
    controller.jsonl         every controller decision
    audit.jsonl              every keystroke sent, and by whom
~~~

## Reports

Every stage, critique, and review is written in LaTeX with the style in `report_template/` and compiled to PDF. When an agent says it is done, the orchestrator builds the report itself. A report that is missing, does not compile, or has undefined citations sends the agent back to fix it. Read them all on the **Reports** page. To build one by hand:

~~~bash
python orchestrator/build_report.py runs/<workspace>/outputs/literature/report.tex
~~~

Builds run without shell access and can only read and write inside the report's own folder.

## Resuming after a restart

Run state is saved continuously. After a crash, reboot, or server restart:

1. Start the server again.
2. Open the project and click **Resume**, or call:

   ~~~bash
   curl -fsS -X POST http://127.0.0.1:8765/sessions/RUN_ID/resume
   ~~~

The active stage's agent picks up its previous CLI conversation (`devin -r`, `claude --resume`, `codex resume`, `opencode --session`). If no saved conversation ID exists, the API returns `409` instead of guessing. Add `?fresh_if_missing=true` to restart just that stage. The dashboard's **Resume** does this for you. Existing artifacts and attempts are kept. Completed runs cannot be resumed.
