"""Operator controls: settings, prompts, services, servers, search, machine."""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from .. import prompts
from ..config import settings
from ..reports import latex_available
from ..runtime_settings import RuntimeSettings
from ..searxng import discover, health as search_health
from ..server_inventory import redacted_inventory
from .context import ApiContext

_PROMPT_TITLES = {
    "base": ("Rules for every agent", "base"),
    "report_standard": ("Report standard for every agent", "base"),
    "literature-survey": ("Literature survey", "work"),
    "methodology": ("Methodology", "work"),
    "experiment-executor": ("Experiments", "work"),
    "paper-writer": ("Paper writing", "work"),
    "critic": ("Critic", "gate"),
    "reviewer": ("Reviewer", "gate"),
    "controller": ("Controller", "controller"),
    "assistant": ("Reading assistant", "controller"),
    "explain": ("Paper explanations", "controller"),
}


class SettingsUpdate(BaseModel):
    values: dict[str, Any]


class PromptUpdate(BaseModel):
    prompt: Optional[str] = Field(None, max_length=200_000)


def _prompt_entry(name: str) -> dict:
    title, kind = _PROMPT_TITLES[name]
    return {
        "role": name, "title": title, "kind": kind, "prompt": prompts.get_prompt(name),
        "default_prompt": prompts.default_prompt(name), "customized": prompts.is_customized(name),
    }


def _gpus() -> list[dict]:
    if shutil.which("nvidia-smi") is None:
        return []
    query = "index,name,utilization.gpu,memory.used,memory.total"
    try:
        out = subprocess.run(
            ["nvidia-smi", f"--query-gpu={query}", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, check=False,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    gpus = []
    for line in out.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 5:
            continue
        try:
            gpus.append({
                "index": int(parts[0]), "name": parts[1], "utilization": float(parts[2]),
                "memory_used": int(parts[3]) << 20, "memory_total": int(parts[4]) << 20,
            })
        except ValueError:
            continue
    return gpus


def _memory() -> dict:
    values = {}
    try:
        with open("/proc/meminfo", encoding="ascii") as handle:
            for line in handle:
                name, _, rest = line.partition(":")
                values[name] = int(rest.split()[0]) << 10
    except (OSError, ValueError, IndexError):
        return {"total": 0, "used": 0}
    total = values.get("MemTotal", 0)
    return {"total": total, "used": total - values.get("MemAvailable", total)}


def build_router(ctx: ApiContext) -> APIRouter:
    router = APIRouter()
    runtime = RuntimeSettings()

    # ---------------------------------------------------------------- settings

    @router.get("/settings")
    def get_settings() -> dict:
        return runtime.describe()

    @router.put("/settings")
    def put_settings(req: SettingsUpdate) -> dict:
        try:
            runtime.update(req.values)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return runtime.describe()

    # ---------------------------------------------------------------- prompts

    @router.get("/prompts")
    def list_prompts() -> list[dict]:
        return [_prompt_entry(name) for name in prompts.PROMPT_NAMES]

    @router.put("/prompts/{name}")
    def put_prompt(name: str, req: PromptUpdate) -> dict:
        try:
            prompts.set_prompt(name, req.prompt)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc.args[0]))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return _prompt_entry(name)

    # ---------------------------------------------------------------- services

    def _search_service(fresh: bool = False) -> dict:
        can_restart = bool(settings.searxng_container) and shutil.which("docker") is not None
        return {
            "id": "searxng", "name": "SearXNG search",
            "actions": ["test", "restart"] if can_restart else ["test"],
            **search_health(settings.searxng_url, fresh=fresh),
        }

    def _controller_service() -> dict:
        error = getattr(ctx.orch.controller, "last_error", None)
        configured = bool(settings.llm_api_key and settings.llm_api_key != "missing")
        status = "down" if not configured else ("degraded" if error else "ok")
        detail = "No API key configured." if not configured else (error or f"Using {settings.llm_model}.")
        return {"id": "controller", "name": "Controller model", "status": status, "detail": detail, "actions": ["test"]}

    def _latex_service() -> dict:
        ok = latex_available()
        return {
            "id": "latex", "name": "LaTeX", "status": "ok" if ok else "down", "actions": ["test"],
            "detail": "pdflatex and bibtex are installed." if ok else "Install TeX Live; pdflatex or bibtex is missing.",
        }

    checks = {"searxng": _search_service, "controller": _controller_service, "latex": _latex_service}

    @router.get("/services")
    def list_services() -> list[dict]:
        return [check() for check in checks.values()]

    @router.post("/services/{service}/{action}")
    def service_action(service: str, action: str) -> dict:
        if service not in checks or action not in ("test", "restart"):
            raise HTTPException(status_code=404, detail="unknown service or action")
        if action == "restart":
            if service != "searxng" or not settings.searxng_container or shutil.which("docker") is None:
                raise HTTPException(status_code=400, detail="this service cannot be restarted from here")
            try:
                done = subprocess.run(
                    ["docker", "restart", settings.searxng_container],
                    capture_output=True, text=True, timeout=60, check=False,
                )
            except subprocess.TimeoutExpired:
                return {"ok": False, "detail": "docker did not finish within 60 seconds"}
            if done.returncode != 0:
                return {"ok": False, "detail": done.stderr.strip()[:400]}
            return {"ok": True, "detail": "Restarted. It needs a few seconds before it answers searches."}
        if service == "controller":
            ok, detail = ctx.orch.controller.ping()
            return {"ok": ok, "detail": detail}
        entry = _search_service(fresh=True) if service == "searxng" else checks[service]()
        return {"ok": entry["status"] == "ok", "detail": entry["detail"]}

    # ---------------------------------------------------------------- search

    @router.get("/search")
    def run_search(q: str = Query(..., min_length=2, max_length=400), limit: int = Query(20, ge=1, le=50)) -> dict:
        try:
            return discover(q, base_url=settings.searxng_url, limit=limit, timeout=20)
        except Exception as exc:  # noqa: BLE001 - upstream failure, not ours
            raise HTTPException(status_code=502, detail=f"search service failed: {type(exc).__name__}: {exc}")

    # ---------------------------------------------------------------- compute

    @router.get("/servers")
    def list_servers() -> list[dict]:
        if not settings.server_inventory_file.is_file():
            return []
        try:
            return redacted_inventory(settings.server_inventory_file)
        except (ValueError, OSError) as exc:
            raise HTTPException(status_code=500, detail=str(exc))

    @router.get("/system")
    def system() -> dict:
        disk = shutil.disk_usage(settings.workspace_root)
        return {
            "hostname": socket.gethostname(), "cpu_count": os.cpu_count() or 0, "load_1m": os.getloadavg()[0],
            "memory": _memory(), "disk": {"total": disk.total, "used": disk.used, "free": disk.free}, "gpus": _gpus(),
            "fan": ctx.fan.status() if ctx.fan else None,
        }

    # ---------------------------------------------------------------- workforce

    @router.get("/agents")
    def list_all_agents() -> list[dict]:
        """Agents of every run that is loaded in this server and not archived."""
        rows = []
        for sid, session in ctx.sessions.all().items():
            if ctx.recorder.is_archived(sid):
                continue
            alive = set(ctx.active_agents(session))
            for aid, mem in session.agents.items():
                rows.append({
                    "session_id": sid, "agent_id": aid, "role": mem.role, "status": mem.status.value,
                    "alive": aid in alive, "agent_cli": session.cli_for(aid), "model": mem.model, "kind": mem.kind,
                    "attention": mem.attention, "attempt_count": mem.attempt_count,
                    "started_at": mem.started_at, "finished_at": mem.finished_at,
                })
        return rows

    return router
