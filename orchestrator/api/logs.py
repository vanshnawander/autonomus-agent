"""Recorded runs: manifests, terminals, audits, controller turns."""
from __future__ import annotations

import asyncio
import json
import time
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from ..recorder import _read_jsonl
from .context import ApiContext


def build_router(ctx: ApiContext) -> APIRouter:
    router = APIRouter()

    @router.get("/logs")
    def list_recorded_sessions() -> list[dict]:
        """List every recorded session on disk (project-wise)."""
        return ctx.recorder.list_sessions()

    @router.get("/logs/{sid}")
    def get_recorded_session(sid: str) -> dict:
        """Session manifest + per-agent file listing."""
        sdir = ctx.recorder.session_dir(sid)
        if sdir is None:
            raise HTTPException(status_code=404, detail=f"no logs for session {sid}")
        agents = {}
        agents_dir = sdir / "agents"
        if agents_dir.exists():
            for ad in sorted(agents_dir.iterdir()):
                if ad.is_dir():
                    agents[ad.name] = ctx.recorder.list_agent_files(sid, ad.name)
        events_path = sdir / "events.jsonl"
        events_count = 0
        if events_path.exists():
            with events_path.open(encoding="utf-8", errors="replace") as f:
                events_count = sum(1 for line in f if line.strip())
        return {
            "session_id": sid,
            "path": str(sdir),
            "manifest": json.loads((sdir / "manifest.json").read_text()) if (sdir / "manifest.json").exists() else {},
            "agents": agents,
            "events_count": events_count,
            "events_file": str(events_path),
            "handoffs_file": str(sdir / "handoffs.jsonl"),
        }

    @router.get("/logs/{sid}/events")
    def get_recorded_events(sid: str, tail: Optional[int] = 100) -> list[dict]:
        return ctx.recorder.read_events(sid, tail=tail)

    @router.get("/logs/{sid}/handoffs")
    def get_recorded_handoffs(sid: str) -> list[dict]:
        return ctx.recorder.read_handoffs(sid)

    @router.get("/logs/{sid}/agents/{aid}/sessions")
    def list_agent_sessions(sid: str, aid: str) -> list[dict]:
        """List separately recorded invocations/retries/reviewer gates."""
        sdir = ctx.recorder.session_dir(sid)
        if sdir is None:
            raise HTTPException(status_code=404, detail="session not found")
        sessions_dir = sdir / "agents" / aid / "sessions"
        if not sessions_dir.exists():
            return []
        result = []
        for attempt in sorted(p for p in sessions_dir.iterdir() if p.is_dir()):
            files = {
                p.name: p.stat().st_size
                for p in attempt.iterdir()
                if p.is_file()
            }
            result.append({"attempt_id": attempt.name, "path": str(attempt), "files": files})
        return result

    @router.get("/logs/{sid}/agents/{aid}/raw")
    def get_agent_raw_log(
        sid: str, aid: str, tail_bytes: Optional[int] = None, attempt_id: Optional[str] = None,
    ) -> dict:
        """Raw PTY output for the selected (or latest) invocation."""
        raw_path = ctx.recording_dir_or_404(sid, aid, attempt_id) / "raw.pty.log"
        if not raw_path.exists():
            raise HTTPException(status_code=404, detail="raw log not found")
        size = raw_path.stat().st_size
        if tail_bytes is None:
            content = raw_path.read_text(encoding="utf-8", errors="replace")
        else:
            with raw_path.open("rb") as f:
                f.seek(max(0, size - tail_bytes))
                content = f.read().decode("utf-8", errors="replace")
        return {"agent_id": aid, "attempt_id": raw_path.parent.name, "size_bytes": size, "content": content}

    @router.get("/logs/{sid}/agents/{aid}/audit")
    def get_agent_audit(
        sid: str, aid: str, tail: Optional[int] = 100, attempt_id: Optional[str] = None,
    ) -> list[dict]:
        entries = _read_jsonl(ctx.recording_dir_or_404(sid, aid, attempt_id) / "audit.jsonl", tail=tail)
        return [{**entry, "event": entry.get("event", entry.get("kind", "unknown"))} for entry in entries]

    @router.get("/logs/{sid}/agents/{aid}/screens")
    def get_agent_screens(
        sid: str, aid: str, tail: Optional[int] = 50, attempt_id: Optional[str] = None,
    ) -> list[dict]:
        return _read_jsonl(ctx.recording_dir_or_404(sid, aid, attempt_id) / "screen_snapshots.jsonl", tail=tail)

    @router.get("/logs/{sid}/agents/{aid}/controller")
    def get_agent_controller(
        sid: str, aid: str, tail: Optional[int] = 50, attempt_id: Optional[str] = None,
    ) -> list[dict]:
        entries = _read_jsonl(ctx.recording_dir_or_404(sid, aid, attempt_id) / "controller.jsonl", tail=tail)
        return [{**entry, "decision": entry.get("decision", entry.get("response"))} for entry in entries]

    @router.get("/logs/{sid}/agents/{aid}/feedback")
    def get_agent_feedback(sid: str, aid: str, attempt_id: Optional[str] = None) -> list[dict]:
        return _read_jsonl(ctx.recording_dir_or_404(sid, aid, attempt_id) / "feedback.jsonl")

    @router.get("/logs/{sid}/agents/{aid}/summary")
    def get_agent_summary(sid: str, aid: str, attempt_id: Optional[str] = None) -> dict:
        path = ctx.recording_dir_or_404(sid, aid, attempt_id) / "summary.json"
        if not path.exists():
            raise HTTPException(status_code=404, detail="summary not written yet")
        return json.loads(path.read_text(encoding="utf-8"))

    @router.get("/logs/{sid}/agents/{aid}/live")
    async def stream_agent_live(sid: str, aid: str):
        """Live SSE stream of rendered terminal screens, not raw ANSI chunks."""
        s = ctx.session_or_404(sid)
        if aid not in s.agents:
            raise HTTPException(status_code=404, detail=f"agent {aid} not in session")

        async def gen():
            last_screen: Optional[str] = None
            revision = 0
            last_heartbeat = time.monotonic()
            while True:
                psess = ctx.pty.get(aid, sid)
                if psess is None:
                    yield f"data: {json.dumps({'type': 'eof'})}\n\n"
                    return
                screen = psess.capture_visible_screen()
                if screen != last_screen:
                    revision += 1
                    last_screen = screen
                    payload = {"type": "screen", "data": screen, "revision": revision}
                    yield f"id: {revision}\ndata: {json.dumps(payload)}\n\n"
                if not psess.is_alive():
                    yield f"data: {json.dumps({'type': 'eof'})}\n\n"
                    return
                now = time.monotonic()
                if now - last_heartbeat >= 10:
                    yield f"data: {json.dumps({'type': 'heartbeat'})}\n\n"
                    last_heartbeat = now
                await asyncio.sleep(0.3)

        return StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return router
