"""Shared state and helpers for the API routers."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from fastapi import HTTPException

from ..agents import get_adapter
from ..config import settings
from ..control_loop import Orchestrator
from ..cooling import FanControl
from ..pty_manager import PTYManager
from ..recorder import Recorder
from ..safety import SafetyGate
from ..schemas import AgentStateResponse, CreateSessionRequest, SessionResponse
from ..session_store import SessionStore


@dataclass
class ApiContext:
    """The live services every router works on."""

    recorder: Recorder
    pty: PTYManager
    sessions: SessionStore
    safety: SafetyGate
    orch: Orchestrator
    fan: Optional[FanControl] = None

    def session_or_404(self, sid: str):
        s = self.sessions.get(sid)
        if s is None:
            try:
                s = self.sessions.restore(sid)
            except (RuntimeError, ValueError, KeyError, json.JSONDecodeError):
                raise HTTPException(status_code=404, detail=f"session {sid} not found")
        return s

    def run_folder_or_404(self, run: str) -> Path:
        """A folder directly below the workspace root."""
        root = settings.workspace_root.resolve()
        path = (root / run).resolve()
        if path.parent != root or not path.is_dir():
            raise HTTPException(status_code=404, detail=f"run folder {run} not found")
        return path

    def sessions_by_workspace(self) -> dict[str, str]:
        owners: dict[str, str] = {}
        for record in self.recorder.list_sessions():
            workspace = record["manifest"].get("workspace")
            if workspace:
                owners[str(Path(workspace).resolve())] = record["session_id"]
        return owners

    def recording_dir_or_404(self, sid: str, aid: str, attempt_id: Optional[str] = None):
        if attempt_id is not None:
            if not attempt_id.isdigit():
                raise HTTPException(status_code=400, detail="attempt_id must be numeric")
            sdir = self.recorder.session_dir(sid)
            path = sdir / "agents" / aid / "sessions" / attempt_id if sdir else None
            if path is None or not path.is_dir():
                raise HTTPException(status_code=404, detail=f"recording attempt {attempt_id} not found")
            return path
        path = self.recorder.latest_agent_dir(sid, aid)
        if path is None:
            raise HTTPException(status_code=404, detail=f"no recorded invocation for agent {aid}")
        return path

    def agent_state_response(self, sid: str, aid: str) -> AgentStateResponse:
        s = self.session_or_404(sid)
        mem = s.get_agent(aid)
        if mem is None:
            raise HTTPException(status_code=404, detail=f"agent {aid} not in session {sid}")
        psess = self.pty.get(aid, sid)
        visible = psess.capture_visible_screen() if psess else ""
        recent = psess.recent_output(20) if psess else ""
        pending = self.safety.pending_for_agent(sid, aid)
        alive = bool(psess and psess.is_alive())
        cli = s.cli_for(aid)
        try:
            default_model = get_adapter(cli).default_model()
        except KeyError:
            default_model = None
        return AgentStateResponse(
            agent_id=aid,
            role=mem.role,
            status=mem.status,
            visible_screen=visible,
            recent_output=recent,
            last_decision=mem.last_decision,
            devin_session_id=mem.devin_session_id,
            cli_session_id=mem.devin_session_id,
            agent_cli=cli,
            attention=mem.attention,
            attempt_count=mem.attempt_count,
            retry_count=mem.retry_count,
            pending_approval=pending.question if pending else None,
            kind=mem.kind,
            model=mem.model or default_model,
            started_at=mem.started_at,
            finished_at=mem.finished_at,
            alive=alive,
        )

    def active_agents(self, s) -> list[str]:
        return sorted(
            aid for aid in s.agents
            if (psess := self.pty.get(aid, s.session_id)) is not None and psess.is_alive()
        )

    def session_response(self, s) -> SessionResponse:
        return SessionResponse(
            session_id=s.session_id, goal=s.goal,
            agents={aid: self.agent_state_response(s.session_id, aid) for aid in s.agents},
            active_agent=s.active_agent, active_agents=self.active_agents(s),
            done=s.done, approval_mode=s.approval_mode, workspace=s.workspace,
            pipeline=s.pipeline, stage_index=s.stage_index,
            agent_cli=s.agent_cli, current_stage=s.current_stage(),
            controller_error=getattr(self.orch.controller, "last_error", None),
        )

    def live_status(self, s) -> tuple[str, bool]:
        """Return (status, needs_attention) for a live session."""
        needs = bool(self.safety.pending(session_id=s.session_id)) or any(
            mem.attention for mem in s.agents.values()
        )
        if needs:
            return "needs_attention", True
        if self.active_agents(s):
            return "running", False
        if s.done:
            return "done", False
        if any(mem.status.value == "error" for mem in s.agents.values()):
            return "error", False
        return "stopped", False

    def validate_cli(self, name: Optional[str]) -> str:
        try:
            adapter = get_adapter(name)
        except KeyError as exc:
            raise HTTPException(status_code=400, detail=str(exc.args[0]))
        if not adapter.is_installed():
            raise HTTPException(
                status_code=400,
                detail=(f"{adapter.display_name} is not installed or not on PATH (command "
                        f"{adapter.command()!r}). Install it or set {adapter.env_prefix}_COMMAND."),
            )
        return adapter.name

    def prepare_workspace(self, req: CreateSessionRequest) -> tuple[Path, Path, str]:
        root = settings.workspace_root.resolve()
        requested = Path(req.workspace or req.session_id)
        if requested.is_absolute():
            raise HTTPException(status_code=400, detail="workspace must be relative to DEVIN_ORCH_WORKSPACE_ROOT")
        workspace = (root / requested).resolve()
        try:
            workspace.relative_to(root)
        except ValueError:
            raise HTTPException(status_code=400, detail="workspace escapes DEVIN_ORCH_WORKSPACE_ROOT")
        workspace.mkdir(parents=True, exist_ok=True)
        brief = req.project_brief or (
            f"# Project Brief\n\n## Goal\n{req.goal}\n\n## Constraints\n"
            + ("\n".join(f"- {item}" for item in req.constraints) or "- None declared")
            + "\n"
        )
        brief_path = workspace / "PROJECT_BRIEF.md"
        if brief_path.exists() and brief_path.read_text(encoding="utf-8") != brief:
            raise HTTPException(status_code=409, detail="PROJECT_BRIEF.md already exists with different content")
        if not brief_path.exists():
            pending = workspace / ".PROJECT_BRIEF.md.pending"
            pending.write_text(brief, encoding="utf-8")
            pending.replace(brief_path)
        digest = hashlib.sha256(brief.encode("utf-8")).hexdigest()
        return workspace, brief_path, digest

    def validate_cli_name(self, name: Optional[str]) -> Optional[str]:
        """Validate a CLI name without requiring it on PATH (custom commands)."""
        if name is None:
            return None
        try:
            return get_adapter(name).name
        except KeyError as exc:
            raise HTTPException(status_code=400, detail=str(exc.args[0]))

    def latest_trace_session_id(self, sid: str, aid: str) -> Optional[str]:
        sdir = self.recorder.session_dir(sid)
        trace_dir = sdir / "traces" / aid if sdir else None
        traces = sorted(trace_dir.glob("*.json")) if trace_dir and trace_dir.is_dir() else []
        for path in reversed(traces):
            try:
                value = json.loads(path.read_text(encoding="utf-8")).get("session_id")
            except (OSError, json.JSONDecodeError, AttributeError):
                continue
            if isinstance(value, str) and value and all(c.isalnum() or c in "-_" for c in value):
                return value
        return None
