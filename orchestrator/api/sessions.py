"""Run lifecycle: create, list, inspect, resume, remove."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException

from ..agents import get_adapter
from ..config import settings
from ..roles import get_role
from ..schemas import CreateSessionRequest, SessionResponse, SessionSummary
from .context import ApiContext

log = logging.getLogger(__name__)


def build_router(ctx: ApiContext) -> APIRouter:
    router = APIRouter()

    @router.post("/sessions", response_model=SessionResponse)
    def create_session(req: CreateSessionRequest) -> SessionResponse:
        agent_ids = [a.agent_id for a in req.agents]
        if len(agent_ids) != len(set(agent_ids)):
            raise HTTPException(status_code=400, detail="agent_id values must be unique within a session")
        agent_roles = [agent.role for agent in req.agents]
        if len(agent_roles) != len(set(agent_roles)):
            raise HTTPException(status_code=400, detail="only one agent may own each pipeline role")

        for spec in req.agents:
            try:
                get_role(spec.role)
            except KeyError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
        if req.approval_mode.value == "autonomous" and (not settings.llm_api_key or settings.llm_api_key == "missing"):
            raise HTTPException(status_code=400, detail="autonomous mode requires DEVIN_ORCH_LLM_API_KEY or OPENROUTER_API_KEY")
        # Fail before anything is written if a CLI an agent will launch is unknown
        # or missing; previously this surfaced as a 500 after the session existed.
        session_cli = ctx.validate_cli_name(req.agent_cli) or get_adapter(None).name
        agent_clis: dict[str, Optional[str]] = {}
        for spec in req.agents:
            if spec.command:
                agent_clis[spec.agent_id] = ctx.validate_cli_name(spec.agent_cli)
            elif spec.agent_cli:
                agent_clis[spec.agent_id] = ctx.validate_cli(spec.agent_cli)
            else:
                agent_clis[spec.agent_id] = None
        if any(not spec.command and not spec.agent_cli for spec in req.agents):
            ctx.validate_cli(session_cli)
        workspace, brief_path, brief_sha256 = ctx.prepare_workspace(req)
        root = settings.workspace_root.resolve()
        for spec in req.agents:
            if spec.cwd is None:
                spec.cwd = str(workspace)
                continue
            candidate = Path(spec.cwd).resolve()
            try:
                candidate.relative_to(root)
            except ValueError:
                raise HTTPException(status_code=400, detail=f"agent cwd escapes workspace root: {spec.cwd}")
            if not candidate.is_dir():
                raise HTTPException(status_code=400, detail=f"agent cwd does not exist: {spec.cwd}")
            spec.cwd = str(candidate)
        try:
            sess = ctx.sessions.create(
                req.session_id,
                req.goal,
                req.constraints,
                [
                    (a.agent_id, a.role, a.command, a.cwd, a.extra_prompt, agent_clis[a.agent_id], a.model)
                    for a in req.agents
                ],
                approval_mode=req.approval_mode,
                agent_cli=session_cli,
                workspace=str(workspace),
                project_brief_path=str(brief_path),
                project_brief_sha256=brief_sha256,
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except KeyError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

        # Spawn the first stage of the pipeline.
        first_stage = sess.current_stage()
        if first_stage:
            # Find the agent_id whose role matches the first stage.
            first_agent = next(
                (a.agent_id for a in req.agents if a.role == first_stage),
                None,
            )
            if first_agent is None:
                raise HTTPException(
                    status_code=400,
                    detail=f"first pipeline stage {first_stage!r} has no matching agent",
                )
            spec = next(a for a in req.agents if a.agent_id == first_agent)
            try:
                ctx.orch.start_agent(
                    sess, first_agent,
                    resume_session_id=spec.resume_session_id,
                )
            except Exception as exc:  # noqa: BLE001 - report launch failures to the caller
                log.exception("First agent of %s failed to start", sess.session_id)
                ctx.sessions.remove(sess.session_id)
                raise HTTPException(
                    status_code=500,
                    detail=f"session recorded but {first_agent} failed to start: {exc}",
                )
        return ctx.session_response(sess)

    @router.get("/sessions")
    def list_sessions() -> list[SessionResponse]:
        out = []
        for sid, s in ctx.sessions.all().items():
            out.append(ctx.session_response(s))
        return out

    @router.get("/sessions/all", response_model=list[SessionSummary])
    def list_all_sessions() -> list[SessionSummary]:
        """Unified list merging live (in-memory) and recorded (on-disk) ctx.sessions.

        The dashboard sidebar uses this so past runs survive orchestrator
        restarts. Live sessions win on key conflicts; their richer state is
        preserved. Recorded-only sessions get goal/agents/counts from the
        manifest + events file on disk.
        """
        out: dict[str, SessionSummary] = {}
        # Recorded sessions first (so live state can override below).
        for rec in ctx.recorder.list_sessions():
            sid = rec["session_id"]
            manifest = rec.get("manifest", {}) or {}
            agent_roles: list[str] = []
            agents_meta = manifest.get("agents", {}) or {}
            if isinstance(agents_meta, dict):
                for ainfo in agents_meta.values():
                    if isinstance(ainfo, dict) and "role" in ainfo:
                        agent_roles.append(str(ainfo["role"]))
            elif isinstance(agents_meta, list):
                for ainfo in agents_meta:
                    if isinstance(ainfo, dict) and "role" in ainfo:
                        agent_roles.append(str(ainfo["role"]))
            # Fallback: use the agents dir listing.
            if not agent_roles:
                agent_roles = list(rec.get("agents", []) or [])
            events_count, last_event_at = ctx.recorder.event_stats(sid)
            runtime = manifest.get("agents_runtime", {}) or {}
            recorded_done = bool(manifest.get("done", False))
            recorded_error = any(
                isinstance(state, dict) and state.get("status") == "error" for state in runtime.values()
            )
            pipeline = list(manifest.get("pipeline", []))
            stage_index = int(manifest.get("stage_index", 0))
            out[sid] = SessionSummary(
                session_id=sid,
                goal=str(manifest.get("goal", "") or ""),
                active_agent=None,
                done=bool(manifest.get("done", False)),
                live=False,
                agent_roles=agent_roles,
                agent_count=len(agent_roles),
                events_count=events_count,
                created_at=float(manifest["created_at"]) if manifest.get("created_at") else None,
                last_event_at=last_event_at,
                approval_mode=manifest.get("approval_mode", "manual"),
                workspace=manifest.get("workspace"),
                pipeline=pipeline,
                stage_index=stage_index,
                agent_cli=str(manifest.get("agent_cli") or "devin"),
                current_stage=pipeline[stage_index] if 0 <= stage_index < len(pipeline) else None,
                status="done" if recorded_done else ("error" if recorded_error else "stopped"),
            )
        # Live sessions override / supplement.
        for sid, s in ctx.sessions.all().items():
            live_roles = [m.role for m in s.agents.values()]
            existing = out.get(sid)
            status, needs_attention = ctx.live_status(s)
            live_summary = SessionSummary(
                session_id=sid,
                goal=s.goal,
                active_agent=s.active_agent,
                done=s.done,
                live=bool(ctx.active_agents(s)),
                agent_roles=live_roles or (existing.agent_roles if existing else []),
                agent_count=len(s.agents) or (existing.agent_count if existing else 0),
                events_count=len(s.events),
                created_at=existing.created_at if existing else None,
                last_event_at=s.events[-1].timestamp if s.events else (existing.last_event_at if existing else None),
                approval_mode=s.approval_mode,
                workspace=s.workspace,
                pipeline=s.pipeline,
                stage_index=s.stage_index,
                agent_cli=s.agent_cli,
                current_stage=s.current_stage(),
                needs_attention=needs_attention,
                status=status,
            )
            out[sid] = live_summary
        # Reading an archived project loads it again, so the marker decides, not
        # whether it is in memory.
        for sid, item in out.items():
            item.archived = ctx.recorder.is_archived(sid)

        # Newest first by last_event_at (fallback created_at, then name).
        def _key(item: SessionSummary) -> float:
            return item.last_event_at or item.created_at or 0.0

        return sorted(out.values(), key=_key, reverse=True)

    @router.get("/sessions/{sid}", response_model=SessionResponse)
    def get_session(sid: str) -> SessionResponse:
        s = ctx.session_or_404(sid)
        return ctx.session_response(s)

    @router.get("/sessions/{sid}/brief")
    def get_brief(sid: str) -> dict:
        s = ctx.session_or_404(sid)
        path = Path(s.project_brief_path) if s.project_brief_path else None
        if path is None or not path.is_file():
            raise HTTPException(status_code=404, detail="this run has no project brief")
        return {"path": str(path), "content": path.read_text(encoding="utf-8", errors="replace")}

    @router.delete("/sessions/{sid}")
    def delete_session(sid: str) -> dict:
        """Stop a project and archive it. Its files and logs stay on disk."""
        s = ctx.session_or_404(sid)
        for aid in list(s.agents):
            psess = ctx.pty.get(aid, sid)
            if psess is not None and psess.is_alive():
                ctx.orch.stop_agent(s, aid)
        for item in ctx.safety.pending(session_id=sid):
            ctx.safety.resolve(item.id, False, session_id=sid)
        ctx.recorder.set_archived(sid, True)
        ctx.sessions.remove(sid)
        return {"deleted": sid}

    @router.post("/sessions/{sid}/unarchive")
    def unarchive_session(sid: str) -> dict:
        ctx.session_or_404(sid)
        ctx.recorder.set_archived(sid, False)
        return {"unarchived": sid}

    @router.post("/sessions/{sid}/resume", response_model=SessionResponse)
    def resume_session(sid: str, fresh_if_missing: bool = False) -> SessionResponse:
        s = ctx.session_or_404(sid)
        if s.done:
            raise HTTPException(status_code=409, detail="completed sessions cannot be resumed")
        stage = s.current_stage()
        # active_agent is observational state and may be stale after a crash or
        # interrupted handoff. The persisted pipeline index is authoritative.
        target = next(
            (aid for aid, mem in s.agents.items() if mem.role == stage),
            None,
        )
        if target is None:
            raise HTTPException(status_code=409, detail="no resumable active stage")
        running = ctx.pty.get(target, sid)
        if running is not None and running.is_alive():
            raise HTTPException(status_code=409, detail=f"agent {target} is already running")
        mem = s.get_agent(target)
        try:
            adapter = get_adapter(s.cli_for(target))
        except KeyError as exc:
            raise HTTPException(status_code=409, detail=str(exc.args[0]))
        resume_id = None
        if adapter.capabilities.resume:
            resume_id = mem.devin_session_id if mem else None
            if not resume_id and adapter.name == "devin":
                resume_id = ctx.latest_trace_session_id(sid, target)
        if resume_id and mem:
            s.set_devin_session_id(target, resume_id)
        if not resume_id and not fresh_if_missing:
            raise HTTPException(
                status_code=409,
                detail=(f"no validated {adapter.display_name} session id to resume; retry with "
                        "fresh_if_missing=true to restart the stage"),
            )
        if not mem or not mem.command:
            ctx.validate_cli(adapter.name)
        ctx.orch.start_agent(
            s, target, resume_session_id=resume_id,
            extra_prompt=(
                "Recover this interrupted stage from the persisted workspace and audit records. "
                "Inspect existing artifacts and logs before continuing; do not repeat completed work."
            ),
        )
        ctx.recorder.set_archived(sid, False)
        s.persist_runtime()
        return ctx.session_response(s)

    return router
