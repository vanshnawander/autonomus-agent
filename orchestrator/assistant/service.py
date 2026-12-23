"""Stream one answer. The model has no tools and sees only the open material."""
from __future__ import annotations

import time
from typing import AsyncIterator, Optional

from .. import claude_completion
from ..agents import get_adapter
from ..config import settings
from ..prompts import get_prompt
from . import threads
from .context import Material

MAX_PARALLEL = 3
_HISTORY = 12
_running = 0


class Busy(RuntimeError):
    pass


def _message(history: list[threads.Message], question: str, selection: Optional[str]) -> str:
    parts = []
    if history:
        turns = "\n\n".join(f"{'Person' if m.role == 'user' else 'You'}: {m.text}" for m in history[-_HISTORY:])
        parts.append(f"<conversation_so_far>\n{turns}\n</conversation_so_far>")
    if selection:
        parts.append(f"The person selected this passage:\n<selection>\n{selection}\n</selection>")
    return "\n\n".join([*parts, question])


async def stream_answer(run: str, system: str, message: str) -> AsyncIterator[dict]:
    """Yield {"delta"} pieces, then {"done"}; {"error"} when the model fails."""
    global _running
    if _running >= MAX_PARALLEL:
        raise Busy(f"{MAX_PARALLEL} answers are already being written; try again in a moment")
    _running += 1
    try:
        async for piece, usage in claude_completion.stream(
            get_adapter("claude-code").command(), settings.assistant_model, system, message,
        ):
            if usage:
                threads.record_usage(run, usage)
            if piece:
                yield {"delta": piece}
        yield {"done": True}
    except RuntimeError as exc:
        yield {"error": str(exc)}
    finally:
        _running -= 1


async def ask(run: str, item: str, material: Material, question: str, selection: Optional[str] = None) -> AsyncIterator[dict]:
    """Answer a question about the open item and save both."""
    asked = threads.Message(role="user", text=question, at=time.time(), selection=selection)
    text, finished = "", False
    # The material goes in the system prompt, where the provider caches it, so
    # follow-up questions about the same document cost little.
    stream = stream_answer(run, f"{get_prompt('assistant')}\n\n{material.text}",
                           _message(threads.read_thread(run, item), question, selection))
    try:
        async for event in stream:
            text += event.get("delta", "")
            finished = finished or "done" in event
            yield event
    finally:
        await stream.aclose()
        # A stopped answer is kept: the person already read part of it.
        if text:
            threads.append(run, item, asked, threads.Message(role="assistant", text=text, at=time.time(), partial=not finished))
