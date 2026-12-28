# Results and recovery

Every run has two folders. Nothing is overwritten: retries get new numbered attempts.

~~~text
runs/<workspace>/            ← the research itself
  PROJECT_BRIEF.md
  outputs/literature/        report.pdf, sources, search log, per-paper notes, ideas
  outputs/hypotheses/        one page per experiment: research questions, hypotheses, status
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
  traces/<agent>/            each CLI's own transcript (Claude Code, Codex, OpenCode, Antigravity, Devin)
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

## Hypothesis pages

Each experiment has its own page, `outputs/hypotheses/<experiment-id>.md`, so you can follow what is being tested from the first idea to the result. The template is `report_template/hypothesis.md`. A page lists the research questions, then each hypothesis with its prediction, the evidence for and against it, what would count as support or refutation, and the result.

| Stage | What it does to the pages |
|---|---|
| Literature survey | Writes one page per proposed experiment at the end of the survey, status *candidate*. The stage cannot finish until at least one page with research questions and hypotheses exists. |
| Methodology | Adds exact decision rules and sets the status to *chosen* or *approved*. |
| Experiments | Sets *running* and *done*, and fills in each result with a link to the run that shows it. |
| Paper | Reports every hypothesis, including refuted and dropped ones. |

Critics and reviewers check the pages against the stage report. Every change is listed under **Changes** with the date, stage and reason. Hypotheses are never deleted; one that is given up is marked *dropped* with the reason. The check on the survey is switched off together with the report check (`DEVIN_ORCH_REQUIRE_LATEX_REPORTS`). Read the pages in the project's **Hypotheses** tab.

## Resuming after a restart

Run state is saved continuously. After a crash, reboot, or server restart:

1. Start the server again.
2. Open the project and click **Resume**, or call:

   ~~~bash
   curl -fsS -X POST http://127.0.0.1:8765/sessions/RUN_ID/resume
   ~~~

The active stage's agent picks up its previous CLI conversation (`devin -r`, `claude --resume`, `codex resume`, `opencode --session`). If no saved conversation ID exists, the API returns `409` instead of guessing. Add `?fresh_if_missing=true` to restart just that stage. The dashboard's **Resume** does this for you. Existing artifacts and attempts are kept. Completed runs cannot be resumed.
