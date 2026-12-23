"""Which papers the person has read, kept outside the agents' workspace."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from ..config import settings

_lock = threading.Lock()


def _path(run: str) -> Path:
    return settings.config_dir / "reading" / f"{run}.json"


def read_papers(run: str) -> dict[str, float]:
    """Paper id -> time it was marked as read."""
    try:
        data = json.loads(_path(run).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): float(v) for k, v in data.items() if isinstance(v, (int, float))} if isinstance(data, dict) else {}


def set_read(run: str, paper_id: str, read: bool) -> dict[str, float]:
    with _lock:
        papers = read_papers(run)
        if read:
            papers.setdefault(paper_id, time.time())
        else:
            papers.pop(paper_id, None)
        path = _path(run)
        path.parent.mkdir(parents=True, exist_ok=True)
        pending = path.with_suffix(".pending")
        pending.write_text(json.dumps(papers, indent=1), encoding="utf-8")
        pending.replace(path)
        return papers
