"""Turn the open item into text for the model.

Items: ``paper:<id>``, ``idea:<rank>``, ``file:<workspace path>``.
"""
from __future__ import annotations

import re
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple, Optional

from ..library import Idea, load_library, paper_detail, paper_pdf
from ..library.papers import LITERATURE
from ..reports import resolve_artifact

# About 100k tokens. Longer documents are cut and the reader is told.
MAX_CHARS = 400_000
_MAX_NOTE = 12_000
_MAX_NOTES = 12


class UnknownItem(LookupError):
    pass


class Material(NamedTuple):
    title: str
    text: str
    truncated: bool


@lru_cache(maxsize=32)
def _pdf_text(path: str, mtime_ns: int) -> str:
    try:
        out = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True,
                             errors="replace", timeout=60, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""
    out = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]{3,}", "   ", out))
    return "\n".join(f"[page {n}]\n{page}" for n, page in enumerate(out.split("\f"), 1) if page.strip())


def pdf_text(path: Path) -> str:
    return _pdf_text(str(path), path.stat().st_mtime_ns)


def _block(tag: str, text: str) -> str:
    return f"<{tag}>\n{text.strip()}\n</{tag}>"


def _idea_block(idea: Idea) -> str:
    return _block("idea", f"Idea {idea.rank}: {idea.title}\n\n{idea.body}")


def _paper(workspace: Path, paper_id: str, idea: Optional[Idea]) -> Material:
    detail = paper_detail(workspace, paper_id)
    if detail is None:
        raise UnknownItem(f"paper {paper_id} not found")
    pdf = paper_pdf(workspace, paper_id)
    text = pdf_text(pdf) if pdf else ""
    parts = [f"The person is reading the paper \"{detail.paper.title}\" (id {paper_id})."]
    if idea:
        parts.append("They read it to judge this research idea, written by an agent:\n" + _idea_block(idea))
    if detail.note:
        parts.append("Summary written by an agent; the paper itself wins if they differ:\n" + _block("agent_summary", detail.note))
    if text:
        parts.append(_block("paper", text[:MAX_CHARS]))
    else:
        parts.append("The full text is not available" + (": only the summary above and this abstract.\n" + _block("abstract", detail.abstract) if detail.abstract else "; only the summary is."))
    return Material(detail.paper.title, "\n\n".join(parts), len(text) > MAX_CHARS)


def _idea(workspace: Path, rank: int) -> Material:
    library = load_library(workspace)
    idea = next((i for i in library.ideas if i.rank == rank), None)
    if idea is None:
        raise UnknownItem(f"idea {rank} not found")
    parts = [f"The person is reading research idea {rank}, written by an agent.\n" + _idea_block(idea)]
    others = "\n".join(f"{i.rank}. {i.title}" for i in library.ideas if i.rank != rank)
    if others:
        parts.append(_block("other_ideas", others))
    sections = workspace / LITERATURE / "sections"
    chapters = [p for p in sorted(sections.glob("*idea*.tex")) if not p.is_symlink()] if sections.is_dir() else []
    if chapters:
        parts.append("The report chapter on all ideas:\n" + _block(
            "chapter", "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in chapters)[:60_000]))
    for reading in [r for r in idea.reading if r.tier != "background"][:_MAX_NOTES]:
        detail = paper_detail(workspace, reading.paper)
        if detail and detail.note:
            parts.append(f"Agent's summary of {reading.paper}, \"{detail.paper.title}\":\n" + _block("agent_summary", detail.note[:_MAX_NOTE]))
    return Material(idea.title, "\n\n".join(parts), False)


def _file(workspace: Path, relative: str) -> Material:
    try:
        path = resolve_artifact(workspace, relative)
    except ValueError as exc:
        raise UnknownItem(str(exc)) from None
    if not path.is_file():
        raise UnknownItem(f"{relative} not found")
    # The PDF has page numbers and every included section; the source has neither.
    pdf = path.with_suffix(".pdf") if path.suffix == ".tex" else path
    if pdf.suffix == ".pdf" and pdf.is_file():
        text = pdf_text(pdf)
    elif path.suffix.lower() in (".png", ".jpg", ".jpeg"):
        raise UnknownItem("the assistant cannot read images")
    else:
        with path.open(encoding="utf-8", errors="replace") as handle:
            text = handle.read(MAX_CHARS + 1)
    intro = f"The person is reading `{relative}`, written by the project's research agents."
    return Material(relative, f"{intro}\n\n{_block('document', text[:MAX_CHARS])}", len(text) > MAX_CHARS)


def load_material(workspace: Path, item: str, idea_rank: Optional[int] = None) -> Material:
    """Raises UnknownItem when the item does not exist or may not be read."""
    kind, _, name = item.partition(":")
    if kind == "paper":
        idea = next((i for i in load_library(workspace).ideas if i.rank == idea_rank), None)
        return _paper(workspace, name, idea)
    if kind == "idea" and name.isdigit():
        return _idea(workspace, int(name))
    if kind == "file":
        return _file(workspace, name)
    raise UnknownItem(f"unknown item {item!r}")
