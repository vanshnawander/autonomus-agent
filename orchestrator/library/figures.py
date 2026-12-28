"""Find and render the page of a paper that shows its overview figure.

An architecture or overview figure explains a paper faster than any text, so
the reader shows it first. The page is found from the figure captions in the
first pages of the PDF and drawn with poppler; nothing is written to disk.
"""
from __future__ import annotations

import functools
import html
import re
import subprocess
from pathlib import Path
from typing import NamedTuple, Optional

_CAPTION = re.compile(r"^\s*(?:figure|fig\.)\s*(\d+)\s*[.:|]", re.IGNORECASE | re.MULTILINE)
_OVERVIEW = re.compile(
    r"overview|architecture|framework|pipeline|schematic|illustration|our (?:method|approach|model)|diagram", re.IGNORECASE)
_PAGES = 12
_TIMEOUT = 20


def _run(command: list[str]) -> Optional[bytes]:
    try:
        done = subprocess.run(command, capture_output=True, timeout=_TIMEOUT, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout


def pick_page(pages: list[str]) -> Optional[int]:
    """1-based page with the best overview caption: an overview-like one among the first figures, else Figure 1."""
    best: Optional[tuple[int, int, int]] = None
    for number, text in enumerate(pages, start=1):
        for match in _CAPTION.finditer(text):
            figure = int(match.group(1))
            caption = text[match.start():match.start() + 300]
            score = (3 if figure == 1 else 2 if figure <= 3 else 0) + (2 if _OVERVIEW.search(caption) else 0)
            if score and (best is None or score > best[0]):
                best = (score, number, figure)
    return best[1] if best else None


@functools.lru_cache(maxsize=512)
def _figure_page(path: str, stamp: int) -> Optional[int]:
    out = _run(["pdftotext", "-l", str(_PAGES), "-layout", path, "-"])
    return pick_page(out.decode("utf-8", errors="replace").split("\f")) if out else None


def figure_page(pdf: Path) -> Optional[int]:
    try:
        return _figure_page(str(pdf), pdf.stat().st_mtime_ns)
    except OSError:
        return None


class Box(NamedTuple):
    """A region of a page in PDF points, from its top left corner."""

    x: float
    y: float
    width: float
    height: float


_BLOCK_CAPTION = re.compile(r"(?:figure|fig\.)\s*\d+\s*[.:|]", re.IGNORECASE)
_PAGE = re.compile(r'<page width="([\d.]+)" height="([\d.]+)"')
_BLOCK = re.compile(r'<block xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</block>', re.DOTALL)
_WORD = re.compile(r">([^<]*)</word>")


def figure_box(pdf: Path, page: int) -> Optional[Box]:
    """The figure and its caption: from the paragraph above to the end of the caption.

    Figures are captioned below. Text blocks inside the figure (labels) are narrow or short; the first wide
    paragraph above the caption, in its column, ends the figure's top edge.
    """
    out = _run(["pdftotext", "-bbox-layout", "-f", str(page), "-l", str(page), str(pdf), "-"])
    if not out:
        return None
    text = out.decode("utf-8", errors="replace")
    size = _PAGE.search(text)
    if not size:
        return None
    width, height = float(size.group(1)), float(size.group(2))
    blocks = []
    for match in _BLOCK.finditer(text):
        x0, y0, x1, y1 = (float(v) for v in match.groups()[:4])
        words = [html.unescape(w) for w in _WORD.findall(match.group(5))]
        blocks.append((x0, y0, x1, y1, " ".join(words), len(re.findall(r"<line ", match.group(5)))))
    captions = [b for b in blocks if _BLOCK_CAPTION.match(b[4])]
    if not captions:
        return None
    caption = min(captions, key=lambda b: b[1])
    top = 0.0
    for x0, y0, x1, y1, words, lines in blocks:
        overlap = min(x1, caption[2]) - max(x0, caption[0])
        paragraph = (x1 - x0) > 0.35 * width and lines >= 3 and overlap > 0.5 * (caption[2] - caption[0])
        if paragraph and y1 <= caption[1] and y1 > top:
            top = y1
    # With no paragraph above, the figure starts at the page's top margin.
    top = max(top - 4, 0.0) if top else 0.06 * height
    bottom = min(caption[3] + 6, height)
    if bottom - top < 0.08 * height:
        return None
    return Box(0.0, top, width, bottom - top)


def render_page(pdf: Path, page: int, dpi: int = 130, crop: Optional[Box] = None) -> Optional[bytes]:
    """The page as a PNG, or only the region ``crop``."""
    command = ["pdftoppm", "-png", "-r", str(dpi), "-f", str(page), "-l", str(page), "-singlefile"]
    if crop:
        scale = dpi / 72
        command += ["-x", str(int(crop.x * scale)), "-y", str(int(crop.y * scale)), "-W", str(int(crop.width * scale)), "-H", str(int(crop.height * scale))]
    out = _run([*command, str(pdf)])
    return out if out and out.startswith(b"\x89PNG") else None
