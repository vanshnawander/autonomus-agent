"""Server-sent event streams."""
from __future__ import annotations

import asyncio
import json
import time
from typing import Optional

from fastapi import APIRouter, Header
from fastapi.responses import StreamingResponse

from ..schemas import Event
from .context import ApiContext


def _events_after_cursor(events: list[Event], cursor: Optional[str]) -> list[Event]:
    """Return strictly newer events; replay the bounded buffer for an unknown cursor."""
    if not cursor:
        return events
    ids = [event.event_id for event in events]
    try:
        return events[ids.index(cursor) + 1:]
    except ValueError:
        return events


def build_router(ctx: ApiContext) -> APIRouter:
    router = APIRouter()

    @router.get("/sessions/{sid}/events")
    async def stream_events(sid: str, last_event_id: Optional[str] = Header(None)):
        s = ctx.session_or_404(sid)

        async def gen():
            cursor = last_event_id
            last_heartbeat = 0.0
            while True:
                events = s.recent_events(2000)
                events = _events_after_cursor(events, cursor)
                for ev in events:
                    payload = json.dumps(ev.model_dump(), default=str)
                    yield f"id: {ev.event_id}\ndata: {payload}\n\n"
                    cursor = ev.event_id
                # Comment heartbeats keep idle streams alive through proxies.
                now = time.time()
                if now - last_heartbeat >= 10:
                    yield f": heartbeat {now}\n\n"
                    last_heartbeat = now
                await asyncio.sleep(0.5)

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @router.get("/events")
    async def stream_all_events(last_event_id: Optional[str] = Header(None)):
        async def gen():
            cursor = last_event_id
            last_heartbeat = 0.0
            while True:
                events = sorted(
                    (ev for session in ctx.sessions.all().values() for ev in session.recent_events(2000)),
                    key=lambda ev: int((ev.event_id or ":0").rsplit(":", 1)[-1]),
                )
                events = _events_after_cursor(events, cursor)
                for ev in events:
                    payload = json.dumps(ev.model_dump(), default=str)
                    yield f"id: {ev.event_id}\ndata: {payload}\n\n"
                    cursor = ev.event_id
                now = time.time()
                if now - last_heartbeat >= 10:
                    yield f": heartbeat {now}\n\n"
                    last_heartbeat = now
                await asyncio.sleep(0.5)

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    return router
