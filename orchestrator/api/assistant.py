"""Questions about the open paper, idea, or report."""
from __future__ import annotations

import json
from pathlib import Path
from typing import AsyncGenerator, AsyncIterator, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..assistant import (
    Busy, Explanation, Material, UnknownItem, ask, clear_thread, explain, load_material, read_explanation, read_thread,
)
from ..assistant.threads import Message
from ..config import settings
from .context import ApiContext

_ITEM = Query(..., min_length=3, max_length=600)


class AskRequest(BaseModel):
    item: str = Field(..., min_length=3, max_length=600)
    question: str = Field(..., min_length=1, max_length=4000)
    # The idea whose reading list the paper was opened from.
    idea: Optional[int] = None
    selection: Optional[str] = Field(None, max_length=6000)


class ExplainRequest(BaseModel):
    item: str = Field(..., pattern=r"^paper:.", max_length=600)


class ThreadResponse(BaseModel):
    model: str
    messages: list[Message]


def _stream(events: AsyncGenerator[dict, None], truncated: bool) -> StreamingResponse:
    """One JSON object per line: {"truncated"}, {"delta"}…, then {"done"} or {"error"}."""

    async def lines() -> AsyncIterator[str]:
        if truncated:
            yield json.dumps({"truncated": True}) + "\n"
        try:
            async for event in events:
                yield json.dumps(event, ensure_ascii=False) + "\n"
        except Busy as exc:
            yield json.dumps({"error": str(exc)}) + "\n"
        finally:
            await events.aclose()

    return StreamingResponse(lines(), media_type="application/x-ndjson", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def _material(folder: Path, item: str, idea: Optional[int] = None) -> Material:
    try:
        return await run_in_threadpool(load_material, folder, item, idea)
    except UnknownItem as exc:
        raise HTTPException(status_code=404, detail=str(exc))


def build_router(ctx: ApiContext) -> APIRouter:
    router = APIRouter()

    @router.get("/assistant/{run}/thread")
    def get_thread(run: str, item: str = _ITEM) -> ThreadResponse:
        folder = ctx.run_folder_or_404(run)
        return ThreadResponse(model=settings.assistant_model, messages=read_thread(folder.name, item))

    @router.delete("/assistant/{run}/thread")
    def delete_thread(run: str, item: str = _ITEM) -> dict[str, bool]:
        clear_thread(ctx.run_folder_or_404(run).name, item)
        return {"cleared": True}

    @router.post("/assistant/{run}/ask")
    async def ask_question(run: str, req: AskRequest) -> StreamingResponse:
        folder = ctx.run_folder_or_404(run)
        question = req.question.strip()
        if not question:
            raise HTTPException(status_code=422, detail="the question is empty")
        material = await _material(folder, req.item, req.idea)
        return _stream(ask(folder.name, req.item, material, question, req.selection), material.truncated)

    @router.get("/assistant/{run}/explanation")
    def get_explanation(run: str, item: str = _ITEM) -> Optional[Explanation]:
        """The saved step-by-step explanation of a paper, or null."""
        return read_explanation(ctx.run_folder_or_404(run).name, item)

    @router.post("/assistant/{run}/explain")
    async def explain_paper(run: str, req: ExplainRequest) -> StreamingResponse:
        """Write a new explanation, streamed like an answer, and keep it."""
        folder = ctx.run_folder_or_404(run)
        material = await _material(folder, req.item)
        return _stream(explain(folder.name, req.item, material), material.truncated)

    return router
