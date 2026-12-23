"""Find reports and other artifacts in a run workspace."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import BaseModel

from .contract import classify
from .latex import BUILD_DIR, last_build, source_mtime

# Directories that hold other people's documents, not this run's reports.
_SKIP_DIRS = {BUILD_DIR, "papers", "pdf", "pdfs", "text", "search_raw", "sources", "node_modules", "__pycache__"}
_REPORT_ROOTS = ("outputs",)
_ARTIFACT_ROOTS = ("outputs", "experiments")
_MARKDOWN_NAMES = {
    "survey.md", "report.md", "final_report.md", "methodology.md", "ideas.md", "paper.md",
    "idea_decisions.md",
}
_ROOT_DOCS = ("RUN_SUMMARY.md",)
ARTIFACT_TYPES: dict[str, str] = {
    ".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    **{ext: "text/plain; charset=utf-8" for ext in (
        ".tex", ".bib", ".md", ".txt", ".log", ".csv", ".json", ".jsonl", ".yaml", ".yml", ".py", ".sh", ".toml",
    )},
}
_MAX_ARTIFACTS = 3000


class ReportEntry(BaseModel):
    run: str
    session_id: Optional[str] = None
    path: str
    title: str
    stage: Optional[str] = None
    kind: str
    format: str
    pdf_path: Optional[str] = None
    build_status: str
    build_error: Optional[str] = None
    pages: Optional[int] = None
    updated_at: float
    size_bytes: int


def _walk(root: Path, skip: set[str]):
    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in skip and not d.startswith("."))
        for name in sorted(files):
            if not name.startswith("."):
                yield Path(current) / name


def _head(path: Path, size: int = 60_000) -> str:
    with path.open("rb") as handle:
        return handle.read(size).decode("utf-8", "replace")


def _plain(tex: str) -> str:
    tex = re.sub(r"\\\\(?:\[[^\]]*\])?|~", " ", tex)
    tex = re.sub(r"\\(?:thanks|footnote)\{[^{}]*\}", "", tex)
    tex = re.sub(r"\\[A-Za-z]+\*?|[{}$]", "", tex)
    return " ".join(tex.split())


def _tex_title(source: str) -> Optional[str]:
    match = re.search(r"\\(?:reporttitle|title)\s*\{((?:[^{}]|\{[^{}]*\})*)\}", source)
    return (_plain(match.group(1)) or None) if match else None


def _markdown_title(source: str) -> Optional[str]:
    match = re.search(r"^#\s+(.+?)\s*#*$", source, re.MULTILINE)
    return match.group(1).strip() if match else None


@lru_cache(maxsize=512)
def _pdf_pages(path: str, mtime: float) -> Optional[int]:
    if shutil.which("pdfinfo") is None:
        return None
    try:
        out = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=10, check=False).stdout
    except (subprocess.TimeoutExpired, OSError):
        return None
    match = re.search(r"^Pages:\s+(\d+)", out, re.MULTILINE)
    return int(match.group(1)) if match else None


def describe(workspace: Path, path: Path, session_id: Optional[str] = None) -> ReportEntry:
    """Build the catalog entry for one document."""
    rel = path.relative_to(workspace).as_posix()
    kind, stage = classify(rel)
    stat = path.stat()
    entry = ReportEntry(
        run=workspace.name, session_id=session_id, path=rel, title=path.stem.replace("_", " "),
        stage=stage, kind=kind, format="pdf", build_status="none",
        updated_at=stat.st_mtime, size_bytes=stat.st_size,
    )
    if path.suffix == ".tex":
        entry.format = "latex"
        entry.title = _tex_title(_head(path)) or entry.title
        pdf = path.with_suffix(".pdf")
        build = last_build(path)
        changed = source_mtime(path)
        if pdf.is_file():
            entry.pdf_path = pdf.relative_to(workspace).as_posix()
            entry.pages = _pdf_pages(str(pdf), pdf.stat().st_mtime)
            entry.size_bytes = pdf.stat().st_size
        if build is not None and not build.ok and build.source_mtime >= changed:
            entry.build_status, entry.build_error = "failed", build.error
        elif not pdf.is_file():
            entry.build_status = "missing"
        else:
            built_from = build.source_mtime if build is not None and build.ok else pdf.stat().st_mtime
            entry.build_status = "ok" if built_from >= changed else "stale"
        entry.updated_at = max(stat.st_mtime, pdf.stat().st_mtime if pdf.is_file() else 0.0)
    elif path.suffix == ".md":
        entry.format = "markdown"
        entry.title = _markdown_title(_head(path)) or entry.title
    else:
        entry.pdf_path = rel
        entry.pages = _pdf_pages(str(path), stat.st_mtime)
    return entry


def find_reports(workspace: Path, session_id: Optional[str] = None) -> list[ReportEntry]:
    """Every report in a workspace, newest first."""
    latex: list[Path] = []
    pdfs: list[Path] = []
    markdown: list[Path] = [workspace / name for name in _ROOT_DOCS if (workspace / name).is_file()]
    for root in _REPORT_ROOTS:
        for path in _walk(workspace / root, _SKIP_DIRS):
            if path.is_symlink():
                continue
            if path.suffix == ".tex" and "\\documentclass" in _head(path, 4000):
                latex.append(path)
            elif path.suffix == ".pdf":
                pdfs.append(path)
            elif path.suffix == ".md":
                kind, _ = classify(path.relative_to(workspace).as_posix())
                if path.name.lower() in _MARKDOWN_NAMES or kind in ("critique", "review"):
                    markdown.append(path)
    entries = [describe(workspace, p, session_id) for p in latex]
    built = {e.pdf_path for e in entries}
    entries += [
        describe(workspace, p, session_id) for p in pdfs
        if p.relative_to(workspace).as_posix() not in built and p.parent.name != "figures"
    ]
    # Working notes stay in Files once the stage has a real report.
    covered = {(e.kind, e.stage) for e in entries if e.format == "latex"}
    entries += [
        e for e in (describe(workspace, p, session_id) for p in markdown)
        if e.kind == "other" or (e.kind, e.stage) not in covered
    ]
    return sorted(entries, key=lambda e: e.updated_at, reverse=True)


def list_artifacts(workspace: Path) -> list[dict]:
    found = []
    for root in _ARTIFACT_ROOTS:
        for path in _walk(workspace / root, {BUILD_DIR, "__pycache__", "node_modules"}):
            if path.is_symlink() or not path.is_file():
                continue
            stat = path.stat()
            rel = path.relative_to(workspace).as_posix()
            kind, stage = classify(rel)
            found.append({
                "path": rel, "kind": kind,
                "stage": stage or ("experiment-executor" if root == "experiments" else None),
                "size_bytes": stat.st_size, "updated_at": stat.st_mtime,
            })
            if len(found) >= _MAX_ARTIFACTS:
                return found
    return found


def resolve_artifact(workspace: Path, relative: str) -> Path:
    """Resolve a servable file. Raises ValueError outside the allowed area."""
    if not relative or "\x00" in relative or Path(relative).is_absolute():
        raise ValueError("path must be relative to the run workspace")
    root = workspace.resolve()
    path = (root / relative).resolve()
    try:
        parts = path.relative_to(root).parts
    except ValueError as exc:
        raise ValueError("path escapes the run workspace") from exc
    in_area = parts and (parts[0] in _ARTIFACT_ROOTS or "/".join(parts) in _ROOT_DOCS)
    if not in_area or any(part.startswith(".") for part in parts):
        raise ValueError("only files under outputs/ and experiments/ can be opened")
    if path.suffix.lower() not in ARTIFACT_TYPES:
        raise ValueError(f"files of type {path.suffix or 'unknown'} cannot be opened here")
    return path
