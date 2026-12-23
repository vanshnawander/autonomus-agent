"""Split the idea portfolio and decide what to read for each idea, in order."""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, Field

from .papers import LITERATURE

BACKGROUND_PAPERS = 8
_HEADING = re.compile(r"^(#{1,4})\s+(.*?)\s*#*$", re.MULTILINE)
_IDEA = re.compile(r"^(?:idea\s*|i|rank\s*)?(\d{1,2})\b\s*(?:\((?:rank\s*\d+|primary)\))?\s*[.:)\-–—]*\s*(.+)$", re.IGNORECASE)
_WORD = re.compile(r"[a-z][a-z-]{3,}")

Tier = Literal["core", "cited", "background"]


class Reading(BaseModel):
    paper: str
    # core: named in the idea; cited: used in its report section;
    # background: nearest of the remaining papers by wording.
    tier: Tier
    why: Optional[str] = None
    page: Optional[int] = None


class Idea(BaseModel):
    rank: int
    title: str
    body: str
    reading: list[Reading] = Field(default_factory=list)
    # True when the survey agent chose the order itself.
    curated: bool = False


def split_ideas(markdown: str) -> tuple[list[Idea], str]:
    """Numbered ideas, and the rest of the document (scope, parked ideas, advice)."""
    headings = list(_HEADING.finditer(markdown))
    level = next((len(h.group(1)) for h in headings if len(h.group(1)) > 1 and _IDEA.match(h.group(2))), None)
    if level is None:
        return [], markdown
    ideas: list[Idea] = []
    rest: list[str] = [markdown[:headings[0].start()]]
    for index, heading in enumerate(headings):
        depth = len(heading.group(1))
        if depth > level:
            # Belongs to the section above it, unless there is none.
            if any(len(h.group(1)) <= level for h in headings[:index]):
                continue
        end = next((h.start() for h in headings[index + 1:] if len(h.group(1)) <= level), len(markdown))
        match = _IDEA.match(heading.group(2)) if depth == level else None
        if match and int(match.group(1)) not in {idea.rank for idea in ideas}:
            ideas.append(Idea(rank=int(match.group(1)), title=match.group(2).strip(), body=markdown[heading.end():end].strip()))
        else:
            rest.append(markdown[heading.start():end])
    return sorted(ideas, key=lambda idea: idea.rank), "\n".join(part.strip() for part in rest if part.strip())


def _mentions(body: str, names: dict[str, str]) -> list[Reading]:
    """Papers named in the text, in order, with the page and remark beside them."""
    if not names:
        return []
    known = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    pattern = re.compile(
        rf"(?<![\w.])(?P<id>{known})(?:v\d+)?(?![\w]|\.\d)(?:\s*,?\s*pp?\.\s*(?P<page>\d+)[\d,\s–-]*)?\s*(?:\((?P<why>[^()]{{3,200}})\))?",
        re.IGNORECASE,
    )
    found = list(pattern.finditer(body))
    readings: dict[str, Reading] = {}
    for index, match in enumerate(found):
        why = match.group("why")
        # "A, B (remark)" gives both papers the remark.
        for previous, following in zip(found[index:], found[index + 1:]):
            if why or body[previous.end():following.start()].strip() not in (",", "and", ", and"):
                break
            why = following.group("why")
        paper = names[match.group("id").lower()]
        page = int(match.group("page")) if match.group("page") else None
        if paper in readings:
            readings[paper].why = readings[paper].why or why
            readings[paper].page = readings[paper].page or page
        else:
            readings[paper] = Reading(paper=paper, tier="core", why=why, page=page)
    return list(readings.values())


def report_citations(tex: str, names: dict[str, str]) -> Counter[str]:
    counts: Counter[str] = Counter()
    for group in re.findall(r"\\cite[a-z]*\*?(?:\[[^\]]*\])*\{([^}]*)\}", tex):
        for key in group.split(","):
            paper = names.get(key.strip().lower())
            if paper:
                counts[paper] += 1
    return counts


def _report_section(tex: str, rank: int) -> str:
    parts = re.split(r"\\(?:sub)*section\*?\{", tex)
    wanted = re.compile(rf"^(?:rank|idea)?\s*{rank}\b", re.IGNORECASE)
    return "\n".join(part for part in parts if wanted.match(part))


def _similar(ideas: list[Idea], texts: dict[str, str]) -> dict[int, list[str]]:
    """Papers per idea by TF-IDF cosine between the idea and the paper's note."""
    papers = {key: Counter(_WORD.findall(text.lower())) for key, text in texts.items()}
    seen_in: Counter[str] = Counter(word for counts in papers.values() for word in counts)
    total = len(papers) or 1

    def vector(counts: Counter[str]) -> dict[str, float]:
        weights = {w: (1 + math.log(n)) * math.log(total / seen_in[w]) for w, n in counts.items() if seen_in.get(w)}
        size = math.sqrt(sum(v * v for v in weights.values())) or 1.0
        return {w: v / size for w, v in weights.items()}

    vectors = {key: vector(counts) for key, counts in papers.items()}
    ranked: dict[int, list[str]] = {}
    for idea in ideas:
        query = vector(Counter(_WORD.findall(f"{idea.title} {idea.body}".lower())))
        scores = {key: sum(weight * vec.get(word, 0.0) for word, weight in query.items()) for key, vec in vectors.items()}
        ranked[idea.rank] = [key for key in sorted(scores, key=lambda k: (-scores[k], k)) if scores[key] > 0]
    return ranked


def _curated(workspace: Path, names: dict[str, str]) -> dict[int, list[Reading]]:
    """`reading_lists.json`, the survey agent's own order: {"1": [{"paper", "why", "page"}]}."""
    try:
        data = json.loads((workspace / LITERATURE / "reading_lists.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    lists: dict[int, list[Reading]] = {}
    for rank, rows in data.items() if isinstance(data, dict) else []:
        if not str(rank).isdigit() or not isinstance(rows, list):
            continue
        for row in rows:
            row = row if isinstance(row, dict) else {"paper": row}
            paper = names.get(str(row.get("paper", "")).lower())
            if paper and paper not in {r.paper for r in lists.get(int(rank), [])}:
                page, why = row.get("page"), row.get("why")
                lists.setdefault(int(rank), []).append(Reading(
                    paper=paper, tier="core", why=why if isinstance(why, str) else None,
                    page=page if isinstance(page, int) and page > 0 else None,
                ))
    return lists


def order_reading(workspace: Path, ideas: list[Idea], tex: str, names: dict[str, str], texts: dict[str, str]) -> None:
    """Fill each idea's reading list: named papers, then cited, then background."""
    curated = _curated(workspace, names)
    similar = _similar(ideas, texts)
    for idea in ideas:
        chosen = curated.get(idea.rank)
        idea.curated = bool(chosen)
        reading = chosen or _mentions(idea.body, names)
        listed = {r.paper for r in reading}
        cited = report_citations(_report_section(tex, idea.rank), names)
        reading += [Reading(paper=p, tier="cited") for p in cited if p not in listed]
        listed |= set(cited)
        nearest = [p for p in similar[idea.rank] if p not in listed][:BACKGROUND_PAPERS]
        idea.reading = reading + [Reading(paper=p, tier="background") for p in nearest]
