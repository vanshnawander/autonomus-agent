"""Deterministic check that a stage hands over a readable report."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Optional

from .contract import report_path
from .hypotheses import check_hypotheses, page_files
from .latex import _source_files, build_report

# Roles that must also leave hypothesis pages behind.
HYPOTHESIS_ROLES = {"literature-survey"}


def source_fingerprint(workspace: Path, role: str, reviewed_stage: Optional[str]) -> str:
    """Changes whenever the report's sources (or required hypothesis pages) change."""
    relative = report_path(role, reviewed_stage)
    paths: list[Path] = []
    if relative and (workspace / relative).is_file():
        paths += sorted(_source_files((workspace / relative).parent))
    if role in HYPOTHESIS_ROLES:
        paths += page_files(workspace)
    digest = hashlib.sha256()
    for path in paths:
        stat = path.stat()
        digest.update(f"{path}:{stat.st_mtime_ns}:{stat.st_size}\n".encode())
    return digest.hexdigest()


def check_handover(workspace: Path, role: str) -> Optional[str]:
    """What, besides the report, is missing from the stage's hand-over, or None."""
    if role in HYPOTHESIS_ROLES:
        return check_hypotheses(workspace)
    return None


def check_stage_report(workspace: Path, role: str, reviewed_stage: Optional[str]) -> Optional[str]:
    """Build the role's report. Return what is wrong with it, or None."""
    relative = report_path(role, reviewed_stage)
    if relative is None:
        return None
    if not (workspace / relative).is_file():
        return f"the LaTeX report {relative} is missing"
    result = build_report(workspace / relative)
    return None if result.ok else f"{relative} does not build: {result.error}"
