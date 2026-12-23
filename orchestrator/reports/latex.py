"""Build one LaTeX document with pdfLaTeX and BibTeX.

Report sources are written by agents, so a build is treated as untrusted:
shell escape is off, TeX may only read and write below the report's own
directory (plus the system tree and our templates), and every pass has a time
limit. Intermediate files stay in ``_build/``; the PDF is moved next to the
source only when the whole build succeeded.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

BUILD_DIR = "_build"
_REPO = Path(__file__).resolve().parents[2]
_TEMPLATE_DIRS = (_REPO / "report_template", _REPO / "paper_template")
_PASS_TIMEOUT_S = 120
_UNRESOLVED = re.compile(
    r"^(?:LaTeX|Package natbib) Warning: ((?:Citation|Reference) [`'].+?)(?: on (?:page|input)|$)", re.MULTILINE)
_PAGES = re.compile(r"Output written on .*?\((\d+) pages?", re.DOTALL)
_locks: dict[Path, threading.Lock] = {}
_locks_guard = threading.Lock()


@dataclass
class BuildResult:
    ok: bool
    error: Optional[str] = None
    pages: Optional[int] = None
    built_at: float = 0.0
    source_mtime: float = 0.0


def latex_available() -> bool:
    return shutil.which("pdflatex") is not None and shutil.which("bibtex") is not None


def source_mtime(tex: Path) -> float:
    """Newest change to anything the document is built from."""
    newest = 0.0
    for path in _source_files(tex.parent):
        newest = max(newest, path.stat().st_mtime)
    return newest


def _source_files(directory: Path):
    for root, dirs, files in os.walk(directory):
        dirs[:] = [d for d in dirs if d != BUILD_DIR and not d.startswith(".")]
        for name in files:
            if name.endswith((".tex", ".bib", ".sty", ".png", ".jpg", ".dat")):
                yield Path(root) / name


def _status_path(tex: Path) -> Path:
    return tex.parent / BUILD_DIR / f"{tex.stem}.status.json"


def last_build(tex: Path) -> Optional[BuildResult]:
    try:
        return BuildResult(**json.loads(_status_path(tex).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return None


def _environment() -> dict[str, str]:
    keep = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "TEXMFVAR", "TEXMFHOME")}
    search = ":".join([".", *(str(d) for d in _TEMPLATE_DIRS), ""])
    return {
        **keep, "TEXINPUTS": search, "BSTINPUTS": search, "BIBINPUTS": ".:",
        "openin_any": "p", "openout_any": "p", "max_print_line": "1000",
    }


def _first_errors(log: str) -> str:
    lines = log.splitlines()
    chunks = []
    for index, line in enumerate(lines):
        if line.startswith("!") or re.match(r"^[^ ]+\.(?:tex|sty):\d+: ", line):
            chunks.append("\n".join(lines[index:index + 4]))
        if len(chunks) == 3:
            break
    return "\n---\n".join(chunks) or "\n".join(lines[-12:])


def build_report(tex: Path) -> BuildResult:
    """Build ``tex`` and place the PDF beside it. Never raises for bad input."""
    tex = tex.resolve()
    with _locks_guard:
        lock = _locks.setdefault(tex, threading.Lock())
    with lock:
        started_from = source_mtime(tex) if tex.is_file() else 0.0
        result = _build(tex)
        result.built_at = time.time()
        result.source_mtime = started_from
        if tex.is_file():
            status = _status_path(tex)
            status.parent.mkdir(exist_ok=True)
            status.write_text(json.dumps(asdict(result)), encoding="utf-8")
        return result


def _build(tex: Path) -> BuildResult:
    if not tex.is_file():
        return BuildResult(False, f"{tex.name} does not exist")
    if not latex_available():
        return BuildResult(False, "pdflatex and bibtex are not installed")
    cwd, stem = tex.parent, tex.stem
    out = cwd / BUILD_DIR
    if out.is_symlink():
        return BuildResult(False, f"{BUILD_DIR} must be a real directory")
    out.mkdir(exist_ok=True)
    for suffix in (".aux", ".bbl", ".toc", ".out", ".log", ".pdf"):
        (out / f"{stem}{suffix}").unlink(missing_ok=True)
    env = _environment()

    def run(argv: list[str]) -> tuple[int, str]:
        proc = subprocess.run(
            argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True,
            timeout=_PASS_TIMEOUT_S, check=False,
        )
        return proc.returncode, (proc.stdout + proc.stderr).decode("utf-8", "replace")

    latex = [
        "pdflatex", "-no-shell-escape", "-interaction=nonstopmode", "-halt-on-error",
        "-file-line-error", f"-output-directory={BUILD_DIR}", tex.name,
    ]
    log_path = out / f"{stem}.log"
    try:
        code, text = run(latex)
        if code == 0:
            aux = (out / f"{stem}.aux").read_text(encoding="utf-8", errors="replace")
            if "\\bibdata" in aux:
                bib_code, bib_text = run(["bibtex", f"{BUILD_DIR}/{stem}"])
                if bib_code >= 2:
                    return BuildResult(False, "BibTeX failed:\n" + bib_text[-1500:])
            for _ in range(3):
                code, text = run(latex)
                if code != 0:
                    break
                if "Rerun to get" not in log_path.read_text(encoding="utf-8", errors="replace"):
                    break
    except subprocess.TimeoutExpired:
        return BuildResult(False, f"LaTeX did not finish within {_PASS_TIMEOUT_S} seconds")
    log = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else text
    if code != 0:
        return BuildResult(False, _first_errors(log)[:4000])
    unresolved = sorted(set(_UNRESOLVED.findall(log)))
    pages = _PAGES.search(log)
    pdf = out / f"{stem}.pdf"
    if pages is None or not pdf.is_file():
        return BuildResult(False, "LaTeX produced no pages")
    if unresolved:
        return BuildResult(False, "Undefined citations or references:\n" + "\n".join(unresolved[:30]))
    pdf.replace(cwd / f"{stem}.pdf")
    return BuildResult(True, pages=int(pages.group(1)))
