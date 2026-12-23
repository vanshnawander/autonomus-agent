"""Which report each role must hand over, relative to the run workspace."""
from __future__ import annotations

from typing import Optional

STAGE_REPORTS: dict[str, str] = {
    "literature-survey": "outputs/literature/report.tex",
    "methodology": "outputs/methodology/report.tex",
    "experiment-executor": "outputs/experiments/report.tex",
    "paper-writer": "outputs/paper/paper.tex",
}
GATE_DIRS: dict[str, str] = {"critic": "outputs/critiques", "reviewer": "outputs/reviews"}


def report_path(role: str, reviewed_stage: Optional[str] = None) -> Optional[str]:
    """Path of the .tex main document ``role`` must deliver, or None."""
    if role in GATE_DIRS:
        return f"{GATE_DIRS[role]}/{reviewed_stage}/report.tex" if reviewed_stage else None
    return STAGE_REPORTS.get(role)


def classify(path: str) -> tuple[str, Optional[str]]:
    """Return (kind, work stage) for a workspace-relative document path."""
    for stage, report in STAGE_REPORTS.items():
        directory = report.rsplit("/", 1)[0] + "/"
        if path.startswith(directory):
            return ("paper" if stage == "paper-writer" else "stage"), stage
    for role, directory in GATE_DIRS.items():
        if path.startswith(directory + "/"):
            rest = path[len(directory) + 1:]
            stage = next((s for s in STAGE_REPORTS if rest.startswith(s)), None)
            return ("critique" if role == "critic" else "review"), stage
    return "other", None
