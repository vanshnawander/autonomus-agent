"""Saved conversations, one file per run and item, outside the agents' workspace."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, ValidationError

from ..config import settings
from ..usage import ASSISTANT_USAGE

_lock = threading.Lock()


class Message(BaseModel):
    role: Literal["user", "assistant"]
    text: str
    at: float
    # The passage the person selected before asking.
    selection: Optional[str] = None
    # Stopped before the answer was complete.
    partial: bool = False


def item_path(run: str, item: str, kind: str = "") -> Path:
    name = hashlib.sha256(item.encode()).hexdigest()[:24]
    return settings.config_dir / "assistant" / run / f"{name}{kind and '.' + kind}.json"


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Replace the file in one step, so that a reader never sees half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".pending")
    pending.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    pending.replace(path)


def read_thread(run: str, item: str) -> list[Message]:
    try:
        data = json.loads(item_path(run, item).read_text(encoding="utf-8"))
        return [Message.model_validate(m) for m in data["messages"]]
    except (OSError, ValueError, KeyError, TypeError, ValidationError):
        return []


def append(run: str, item: str, *messages: Message) -> None:
    with _lock:
        thread = [*read_thread(run, item), *messages]
        write_json(item_path(run, item), {"item": item, "messages": [m.model_dump() for m in thread]})


def clear_thread(run: str, item: str) -> None:
    with _lock:
        item_path(run, item).unlink(missing_ok=True)


def record_usage(run: str, counts: dict[str, Any]) -> None:
    path = settings.config_dir / "assistant" / run / ASSISTANT_USAGE
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"timestamp": time.time(), **counts}) + "\n")
