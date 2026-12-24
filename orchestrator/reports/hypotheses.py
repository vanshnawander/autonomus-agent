"""Hypothesis pages: one Markdown file per experiment, started by the survey.

Each run keeps ``outputs/hypotheses/<experiment-id>.md``. The survey writes
them, later stages update them, and the portal lists them.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from pydantic import BaseModel

HYPOTHESIS_DIR = "outputs/hypotheses"
TEMPLATE = Path(__file__).resolve().parent.parent.parent / "report_template" / "hypothesis.md"
# Large enough for any real page; stops a runaway file from filling a response.
_MAX_BYTES = 512 * 1024

_TITLE_RE = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)
_STATUS_RE = re.compile(r"^\|\s*Status\s*\|\s*([^|\n]*?)\s*\|", re.MULTILINE | re.IGNORECASE)
_QUESTIONS_RE = re.compile(r"^##\s+Research questions\s*$", re.MULTILINE | re.IGNORECASE)
_HYPOTHESES_RE = re.compile(r"^##\s+Hypotheses\s*$", re.MULTILINE | re.IGNORECASE)


class HypothesisPage(BaseModel):
    id: str
    title: str
    status: str
    path: str
    markdown: str
    updated_at: float


def parse_page(page_id: str, markdown: str) -> tuple[str, str]:
    """Return (title, status) of a hypothesis page."""
    title = _TITLE_RE.search(markdown)
    status = _STATUS_RE.search(markdown)
    value = status.group(1).strip("`*_ ").lower() if status else ""
    return (title.group(1) if title else page_id), (value or "unknown")


def is_complete(markdown: str) -> bool:
    """A page counts once it has both required sections."""
    return bool(_QUESTIONS_RE.search(markdown) and _HYPOTHESES_RE.search(markdown))


def page_files(workspace: Path) -> list[Path]:
    """Regular ``.md`` files in the folder that stay inside the workspace."""
    root = workspace.resolve()
    folder = workspace / HYPOTHESIS_DIR
    if not folder.is_dir():
        return []
    found = []
    for path in sorted(folder.glob("*.md")):
        target = path.resolve()
        if target.is_file() and target.is_relative_to(root):
            found.append(path)
    return found


def list_hypotheses(workspace: Path) -> list[HypothesisPage]:
    """Every hypothesis page of a run, sorted by experiment id."""
    pages = []
    for path in page_files(workspace):
        try:
            with path.open("rb") as handle:
                markdown = handle.read(_MAX_BYTES).decode("utf-8", errors="replace")
            updated = path.stat().st_mtime
        except OSError:
            continue
        title, status = parse_page(path.stem, markdown)
        pages.append(HypothesisPage(
            id=path.stem, title=title, status=status, path=f"{HYPOTHESIS_DIR}/{path.name}",
            markdown=markdown, updated_at=updated,
        ))
    return pages


def check_hypotheses(workspace: Path) -> Optional[str]:
    """What is wrong with the run's hypothesis pages, or None."""
    pages = list_hypotheses(workspace)
    if any(is_complete(page.markdown) for page in pages):
        return None
    problem = f"no page in {HYPOTHESIS_DIR}/ has" if pages else f"{HYPOTHESIS_DIR}/ has no hypothesis page with"
    return f"{problem} both a '## Research questions' and a '## Hypotheses' section"
