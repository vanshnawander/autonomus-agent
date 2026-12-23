"""Agent control: side tasks, pause/resume/stop/restart, input, feedback, screen."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException

from ..config import settings
from ..roles import get_role
from ..schemas import (
    AgentStateResponse,
    FeedbackRequest,
    ForceInputRequest,
    LaunchAuxiliaryAgentRequest,
)
from .context import ApiContext


def build_router(ctx: ApiContext) -> APIRouter:
    router = APIRouter()

    @router.post("/sessions/{sid}/agents", response_model=AgentStateResponse)
    def launch_auxiliary_agent(sid: str, req: LaunchAuxiliaryAgentRequest) -> AgentStateResponse:
        s = ctx.session_or_404(sid)
        try:
            get_role(req.role)
        except KeyError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        cli = ctx.validate_cli(req.agent_cli or s.agent_cli)
        cwd = req.cwd or s.workspace
        if cwd:
            candidate = Path(cwd).resolve()
            try:
                candidate.relative_to(settings.workspace_root.resolve())
            except ValueError:
                raise HTTPException(status_code=400, detail="agent cwd escapes workspace root")
            if not candidate.is_dir():
                raise HTTPException(status_code=400, detail="agent cwd does not exist")
            cwd = str(candidate)
        try:
            ctx.orch.launch_auxiliary_agent(
                s, req.agent_id, req.role, req.prompt, cwd=cwd,
                model=req.model, resume_session_id=req.resume_session_id, cli=cli,
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        return ctx.agent_state_response(sid, req.agent_id)

    @router.post("/sessions/{sid}/agents/{aid}/pause")
    def pause_agent(sid: str, aid: str) -> dict:
        s = ctx.session_or_404(sid)
        if aid not in s.agents:
            raise HTTPException(status_code=404, detail=f"agent {aid} not in session")
        try:
            ctx.orch.pause_agent(s, aid)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        return {"agent_id": aid, "status": "paused"}

    @router.post("/sessions/{sid}/agents/{aid}/resume-process")
    def resume_agent_process(sid: str, aid: str) -> dict:
        s = ctx.session_or_404(sid)
        if aid not in s.agents:
            raise HTTPException(status_code=404, detail=f"agent {aid} not in session")
        try:
            ctx.orch.resume_agent_process(s, aid)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        return {"agent_id": aid, "status": "running"}

    @router.post("/sessions/{sid}/agents/{aid}/stop")
    def stop_managed_agent(sid: str, aid: str) -> dict:
        s = ctx.session_or_404(sid)
        if aid not in s.agents:
            raise HTTPException(status_code=404, detail=f"agent {aid} not in session")
        ctx.orch.stop_agent(s, aid)
        return {"agent_id": aid, "status": "stopped"}

    @router.post("/sessions/{sid}/feedback")
    def send_feedback(sid: str, req: FeedbackRequest) -> dict:
        s = ctx.session_or_404(sid)
        active = ctx.active_agents(s)
        target = req.target_agent or (active[0] if len(active) == 1 else None)
        if req.target_agent is None and len(active) > 1:
            raise HTTPException(status_code=409, detail="Multiple tasks are active; select the feedback target")
        if target is None and not s.done:
            target = s.active_agent
        if target is None:
            raise HTTPException(status_code=400, detail="no target_agent and no active agent")
        if target not in s.agents:
            raise HTTPException(status_code=404, detail=f"agent {target} not in session")
        try:
            ctx.orch.inject_feedback(s, target, req.message, req.mode)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        return {"target_agent": target, "mode": req.mode.value}

    @router.post("/sessions/{sid}/agents/{aid}/input")
    def force_input(sid: str, aid: str, req: ForceInputRequest) -> dict:
        s = ctx.session_or_404(sid)
        if aid not in s.agents:
            raise HTTPException(status_code=404, detail=f"agent {aid} not in session")
        try:
            ctx.orch.force_input(s, aid, req.type, req.text, req.key)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        return {"agent_id": aid, "action": req.type.value}

    @router.get("/sessions/{sid}/agents/{aid}/screen", response_model=AgentStateResponse)
    def get_screen(sid: str, aid: str) -> AgentStateResponse:
        return ctx.agent_state_response(sid, aid)

    @router.post("/sessions/{sid}/agents/{aid}/restart")
    def restart_agent(
        sid: str,
        aid: str,
        resume: bool = True,
        extra_prompt: Optional[str] = None,
    ) -> dict:
        s = ctx.session_or_404(sid)
        if aid not in s.agents:
            raise HTTPException(status_code=404, detail=f"agent {aid} not in session")
        ctx.orch.restart_agent(s, aid, resume=resume, extra_prompt=extra_prompt)
        return {"agent_id": aid, "restarted": True, "resume": resume}

    @router.post("/sessions/{sid}/agents/{aid}/resize")
    def resize_agent(sid: str, aid: str, cols: int = 120, rows: int = 40) -> dict:
        s = ctx.session_or_404(sid)
        psess = ctx.pty.get(aid, sid)
        if psess is None:
            raise HTTPException(status_code=404, detail=f"agent {aid} PTY not found")
        psess.resize(cols, rows)
        return {"agent_id": aid, "cols": cols, "rows": rows}

    return router
