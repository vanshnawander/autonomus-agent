"""Build the library of one run, cached until one of its files changes."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import NamedTuple, Optional

from pydantic import BaseModel

from .figures import figure_page
from .ideas import Idea, order_reading, report_citations, split_ideas
from .papers import (
    LITERATURE, Claim, Paper, aliases, find_notes, find_pdfs, json_lines, note_summary, paper_from_record,
    read_claims, record_pdf, read_code_links, read_note,
)


class Library(BaseModel):
    papers: list[Paper]
    ideas: list[Idea]
    # Parts of the portfolio that are not a numbered idea.
    ideas_notes: str = ""
    # The survey the ideas come from, for a link to the full argument.
    report_path: Optional[str] = None
    updated_at: float = 0.0


class PaperDetail(BaseModel):
    paper: Paper
    note: Optional[str] = None
    abstract: Optional[str] = None
    claims: list[Claim]
    # Page of the PDF that shows the overview or architecture figure.
    figure_page: Optional[int] = None


class _Loaded(NamedTuple):
    signature: tuple
    library: Library
    pdfs: dict[str, Path]
    notes: dict[str, Path]
    claims: dict[str, list[Claim]]
    abstracts: dict[str, str]


_cache: dict[Path, _Loaded] = {}
_lock = threading.Lock()


def _tex_files(workspace: Path) -> list[Path]:
    root = workspace / LITERATURE
    return sorted(p for p in [*root.glob("*.tex"), *root.glob("sections/*.tex")] if not p.is_symlink())


def _signature(workspace: Path) -> tuple:
    root = workspace / LITERATURE
    watched = [
        *(root / name for name in ("sources.jsonl", "ideas.md", "claims.csv", "repositories.json", "reading_lists.json")),
        *_tex_files(workspace), *sorted((root / "papers").glob("*.md")), root / "papers", workspace / "papers_pdf", root / "pdfs",
    ]
    return tuple((str(p), p.stat().st_mtime_ns) for p in watched if p.exists())


def _build(workspace: Path, signature: tuple) -> _Loaded:
    pdf_files, note_files = find_pdfs(workspace), find_notes(workspace)
    all_claims, code = read_claims(workspace), read_code_links(workspace)
    papers: dict[str, Paper] = {}
    names: dict[str, str] = {}
    texts: dict[str, str] = {}
    pdfs: dict[str, Path] = {}
    notes: dict[str, Path] = {}
    claims: dict[str, list[Claim]] = {}
    abstracts: dict[str, str] = {}
    for row in json_lines(workspace / LITERATURE / "sources.jsonl"):
        paper = paper_from_record(row)
        if paper is None or paper.id in papers:
            continue
        known = sorted(aliases(row, paper.id))
        note_file = next((note_files[n] for n in known if n in note_files), None)
        note = read_note(note_file) if note_file else ""
        abstract = row.get("abstract") if isinstance(row.get("abstract"), str) else ""
        if note_file:
            notes[paper.id] = note_file
            paper.note_path = note_file.relative_to(workspace).as_posix()
            paper.summary = note_summary(note)
        if abstract:
            abstracts[paper.id] = abstract
        listed = record_pdf(workspace, row)
        if listed:
            pdfs.setdefault(paper.id, listed)
        for name in known:
            names.setdefault(name, paper.id)
            if name in pdf_files:
                pdfs.setdefault(paper.id, pdf_files[name])
        # Aliases may repeat a claim list; take the first that has any.
        claims[paper.id] = next((all_claims[n] for n in known if n in all_claims), [])
        paper.code_url = next((code[n] for n in known if n in code), None)
        paper.has_pdf, paper.claims = paper.id in pdfs, len(claims[paper.id])
        papers[paper.id] = paper
        texts[paper.id] = f"{paper.title} {abstract} {note}"

    tex = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in _tex_files(workspace))
    for paper_id, count in report_citations(tex, names).items():
        papers[paper_id].citations = count
    ideas_file = workspace / LITERATURE / "ideas.md"
    ideas, rest = split_ideas(ideas_file.read_text(encoding="utf-8", errors="replace")) if ideas_file.is_file() else ([], "")
    order_reading(workspace, ideas, tex, names, texts)
    report = workspace / LITERATURE / "report.tex"
    library = Library(
        report_path=report.relative_to(workspace).as_posix() if report.is_file() else None,
        papers=sorted(papers.values(), key=lambda p: (-p.citations, p.title.lower())), ideas=ideas, ideas_notes=rest,
        updated_at=max((stamp for _, stamp in signature), default=0) / 1e9,
    )
    return _Loaded(signature, library, pdfs, notes, claims, abstracts)


def _load(workspace: Path) -> _Loaded:
    workspace = workspace.resolve()
    signature = _signature(workspace)
    with _lock:
        cached = _cache.get(workspace)
        if cached is None or cached.signature != signature:
            cached = _cache[workspace] = _build(workspace, signature)
        return cached


def load_library(workspace: Path) -> Library:
    return _load(workspace).library


def paper_detail(workspace: Path, paper_id: str) -> Optional[PaperDetail]:
    loaded = _load(workspace)
    paper = next((p for p in loaded.library.papers if p.id == paper_id), None)
    if paper is None:
        return None
    note = loaded.notes.get(paper.id)
    return PaperDetail(
        paper=paper, note=read_note(note) if note else None, abstract=loaded.abstracts.get(paper.id), claims=loaded.claims[paper.id],
        figure_page=figure_page(loaded.pdfs[paper.id]) if paper.id in loaded.pdfs else None,
    )


def paper_pdf(workspace: Path, paper_id: str) -> Optional[Path]:
    """The downloaded PDF. The path comes from a folder scan, never from a record."""
    path = _load(workspace).pdfs.get(paper_id)
    return path if path is not None and path.is_file() else None
