"""Join everything a run stored about each paper.

The files are written by agents and their field names differ between runs, so
every reader here accepts the known variants and skips rows it cannot use.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any, Iterator, Optional

from pydantic import BaseModel, Field

LITERATURE = Path("outputs/literature")
ARXIV_ID = re.compile(r"(?<![\d.])(\d{4}\.\d{4,5})(?:v\d+)?(?![\d])")
_PDF_DIRS = ("papers_pdf", "outputs/literature/pdfs", "outputs/literature/pdf", "outputs/literature/papers")
_MAX_NOTE = 400_000


class Claim(BaseModel):
    text: str
    quote: Optional[str] = None
    location: Optional[str] = None
    page: Optional[int] = None
    confidence: Optional[str] = None
    caveat: Optional[str] = None


class Paper(BaseModel):
    id: str
    title: str
    authors: list[str] = Field(default_factory=list)
    year: Optional[int] = None
    venue: Optional[str] = None
    url: Optional[str] = None
    code_url: Optional[str] = None
    topic: Optional[str] = None
    summary: Optional[str] = None
    note_path: Optional[str] = None
    has_pdf: bool = False
    claims: int = 0
    # How often the survey report cites it.
    citations: int = 0


def json_lines(path: Path) -> Iterator[dict[str, Any]]:
    if not path.is_file():
        return
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                yield row


def _text(row: dict[str, Any], *names: str) -> Optional[str]:
    for name in names:
        value = row.get(name)
        if isinstance(value, (str, int)) and str(value).strip():
            return " ".join(str(value).split())
    return None


def _year(row: dict[str, Any]) -> Optional[int]:
    match = re.search(r"\b(19|20)\d{2}\b", _text(row, "year", "first_submitted", "published", "date") or "")
    return int(match.group()) if match else None


def _web_url(value: Optional[str]) -> Optional[str]:
    """Only http(s) links reach the page; a record could hold anything."""
    return value if value and re.match(r"https?://", value, re.IGNORECASE) else None


def _authors(row: dict[str, Any]) -> list[str]:
    value = row.get("authors")
    names = value if isinstance(value, list) else str(value or "").split(";")
    cleaned = []
    for name in names:
        if isinstance(name, dict):
            name = name.get("name", "")
        last, comma, first = str(name).partition(",")
        name = f"{first.strip()} {last.strip()}" if comma else str(name).strip()
        if name:
            cleaned.append(name)
    return cleaned


def aliases(row: dict[str, Any], paper_id: str) -> set[str]:
    """Every name other files may use for this paper."""
    names = {paper_id, *(str(row[k]) for k in ("key", "arxiv", "arxiv_id", "doi") if row.get(k))}
    names |= {match for name in list(names) for match in ARXIV_ID.findall(name)}
    return {name.lower() for name in names if name}


def note_summary(note: str) -> Optional[str]:
    """The first sentences of the note's problem statement, else its abstract."""
    match = next(filter(None, (re.search(
        rf"^(?:#+\s*(?:\d+[.)]\s*)?|[-*]?\s*\*\*)(?:{heading})[^\n:*]*[:*]*\s*(.+?)(?=\n\s*\n|\n#|\n[-*]\s|\Z)",
        note, re.IGNORECASE | re.MULTILINE | re.DOTALL,
    ) for heading in ("problem|research question|question", "abstract"))), None)
    if not match:
        return None
    text = " ".join(match.group(1).split()).lstrip("*: -")
    if len(text) > 260:
        cut = text[:260]
        end = max(cut.rfind(". "), cut.rfind("? "))
        text = cut[:end + 1] if end > 90 else cut[:cut.rfind(" ")] + "…"
    return text or None


def find_notes(workspace: Path) -> dict[str, Path]:
    """Summary notes by lower-case file stem."""
    folder = workspace / LITERATURE / "papers"
    return {p.stem.lower(): p for p in sorted(folder.glob("*.md")) if p.is_file() and not p.is_symlink()}


def read_note(path: Path) -> str:
    with path.open(encoding="utf-8", errors="replace") as handle:
        return handle.read(_MAX_NOTE)


def find_pdfs(workspace: Path) -> dict[str, Path]:
    """Downloaded papers by file stem. Only real files in the known folders."""
    found: dict[str, Path] = {}
    for folder in _PDF_DIRS:
        root = workspace / folder
        if not root.is_dir() or not root.resolve().is_relative_to(workspace):
            continue
        for path in sorted(root.glob("*.pdf")):
            if path.is_file() and not path.is_symlink():
                stem = path.stem.lower()
                for name in {stem, *ARXIV_ID.findall(stem)}:
                    found.setdefault(name, path)
        # One folder per paper, named by its id: pdf/2510.25741/paper.pdf.
        for sub in sorted(root.iterdir()):
            if not sub.is_dir() or sub.is_symlink():
                continue
            files = [f for f in sorted(sub.glob("*.pdf")) if f.is_file() and not f.is_symlink()]
            if files:
                key = sub.name.lower()
                for name in {key, *ARXIV_ID.findall(key)}:
                    found.setdefault(name, files[0])
    # Survey extensions keep PDFs in nested folders such as <topic>/papers/raw.
    literature = workspace / LITERATURE
    if literature.is_dir() and literature.resolve().is_relative_to(workspace):
        for path in sorted(literature.rglob("*.pdf")):
            if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(workspace):
                stem = path.stem.lower()
                for name in {stem, *ARXIV_ID.findall(stem)}:
                    found.setdefault(name, path)
    return found


def record_pdf(workspace: Path, row: dict[str, Any]) -> Optional[Path]:
    """The PDF a record points to, only if it is a real file inside the workspace."""
    for field in ("local_pdf", "pdf_path", "pdf_file", "pdf"):
        value = row.get(field)
        if not isinstance(value, str) or not value.strip() or re.match(r"[a-z]+://", value, re.IGNORECASE):
            continue
        path = Path(value.strip())
        path = path if path.is_absolute() else workspace / path
        try:
            if path.suffix.lower() == ".pdf" and path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(workspace):
                return path
        except OSError:
            continue
    return None


def read_claims(workspace: Path) -> dict[str, list[Claim]]:
    """Extracted claims by lower-case source id."""
    path = workspace / LITERATURE / "claims.csv"
    claims: dict[str, list[Claim]] = {}
    if not path.is_file():
        return claims
    with path.open(encoding="utf-8", errors="replace", newline="") as handle:
        for raw in csv.DictReader(handle):
            row = {k: v for k, v in raw.items() if isinstance(k, str)}
            text = _text(row, "claim")
            sources = _text(row, "source_id", "supporting_sources", "source_ids", "paper_id")
            if not text or not sources:
                continue
            location = _text(row, "location", "exact_supporting_location", "evidence_summary")
            page = re.search(r"\d+", _text(row, "page", "pages") or "") or re.search(
                r"\b(?:pp?\.|page)\s*(\d+)", location or "", re.IGNORECASE)
            claim = Claim(
                text=text, quote=_text(row, "quote"), location=location,
                page=int(page.group(page.lastindex or 0)) if page else None,
                confidence=_text(row, "confidence", "strength"), caveat=_text(row, "caveat"),
            )
            for source in re.split(r"[;|]\s*", sources):
                claims.setdefault(source.strip().lower(), []).append(claim)
    return claims


def read_code_links(workspace: Path) -> dict[str, str]:
    try:
        rows = json.loads((workspace / LITERATURE / "repositories.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if isinstance(rows, dict):
        rows = rows.get("repositories", [])
    links: dict[str, str] = {}
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        url = _web_url(_text(row, "url", "repository_url", "remote_url", "repo_url"))
        ids = row.get("paper_ids") or row.get("linked_paper_ids") or row.get("papers") or []
        for paper_id in [ids] if isinstance(ids, str) else ids if isinstance(ids, list) else []:
            if url:
                links.setdefault(str(paper_id).lower(), url)
    return links


def paper_from_record(row: dict[str, Any]) -> Optional[Paper]:
    paper_id = _text(row, "source_id", "paper_id", "id", "arxiv_id")
    if not paper_id or "/" in paper_id or paper_id.startswith("."):
        return None
    arxiv = ARXIV_ID.search(_text(row, "arxiv", "arxiv_id") or "")
    url = _web_url(_text(row, "url", "source_url")) or (f"https://arxiv.org/abs/{arxiv.group(1)}" if arxiv else None)
    return Paper(
        id=paper_id, title=_text(row, "title") or paper_id, authors=_authors(row), year=_year(row),
        venue=_text(row, "venue", "venue_note", "venue_hint", "journal_ref"), url=url,
        topic=_text(row, "group", "category", "topic", "family"),
    )
