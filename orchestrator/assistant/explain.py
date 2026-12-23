"""Saved step-by-step explanations of papers, written once and then reused."""
from __future__ import annotations

import time
from typing import AsyncIterator, Optional

from pydantic import BaseModel, ValidationError

from ..config import settings
from ..prompts import get_prompt
from .context import Material
from .service import stream_answer
from .threads import item_path, write_json


class Explanation(BaseModel):
    text: str
    at: float
    model: str


def read_explanation(run: str, item: str) -> Optional[Explanation]:
    try:
        return Explanation.model_validate_json(item_path(run, item, "explained").read_text(encoding="utf-8"))
    except (OSError, ValidationError):
        return None


async def explain(run: str, item: str, material: Material) -> AsyncIterator[dict]:
    """Stream a new explanation. Only a complete one replaces the saved one."""
    text, model = "", settings.assistant_model
    stream = stream_answer(run, f"{get_prompt('explain')}\n\n{material.text}", "Explain this paper.")
    try:
        async for event in stream:
            text += event.get("delta", "")
            if event.get("done"):
                write_json(item_path(run, item, "explained"), Explanation(text=text, at=time.time(), model=model).model_dump())
            yield event
    finally:
        await stream.aclose()
