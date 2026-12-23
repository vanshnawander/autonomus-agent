"""Token usage per project, agent, subagent, and model."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..usage import session_usage, total
from .context import ApiContext


def build_router(ctx: ApiContext) -> APIRouter:
    router = APIRouter()

    @router.get("/sessions/{sid}/usage")
    def get_session_usage(sid: str) -> dict:
        ctx.session_or_404(sid)
        try:
            return session_usage(ctx.recorder, sid)
        except (KeyError, ValueError):
            raise HTTPException(status_code=404, detail=f"no usage recorded for {sid}")

    @router.get("/usage")
    def get_usage() -> dict:
        projects = []
        for recorded in ctx.recorder.list_sessions():
            try:
                usage = session_usage(ctx.recorder, recorded["session_id"])
            except (KeyError, ValueError):
                continue
            projects.append({key: usage[key] for key in ("session_id", "total", "models")}
                            | {"controller": usage["controller"]["total"], "assistant": usage["assistant"]["total"],
                               "tracked": any(agent["tracked"] for agent in usage["agents"])})
        return {"total": total(p["total"] for p in projects),
                "controller": total(p["controller"] for p in projects),
                "assistant": total(p["assistant"] for p in projects), "projects": projects}

    return router
