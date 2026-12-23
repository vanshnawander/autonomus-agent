"""Health, readiness, and agent CLI discovery."""
from __future__ import annotations

import importlib.util
import os
import shutil
from pathlib import Path

from fastapi import APIRouter

from ..agents import get_adapter, list_adapters
from ..config import settings
from ..reports import latex_available
from ..searxng import health as search_health
from ..server_inventory import redacted_inventory
from ..version import __version__
from .context import ApiContext


def build_router(ctx: ApiContext) -> APIRouter:
    router = APIRouter()

    @router.get("/preflight")
    def preflight() -> dict:
        checks = {
            "controller": {"ok": bool(settings.llm_api_key and settings.llm_api_key != "missing"), "detail": settings.llm_model},
            "python": {"ok": Path(settings.python_executable).is_file(), "detail": settings.python_executable},
            "conda": {"ok": settings.conda_env == "research-agents", "detail": settings.conda_env or "not detected"},
            "workspace": {"ok": settings.workspace_root.is_dir() and os.access(settings.workspace_root, os.W_OK), "detail": str(settings.workspace_root)},
            "trace_export": {"ok": settings.devin_export_traces, "detail": "enabled" if settings.devin_export_traces else "disabled"},
        }
        latex = latex_available()
        checks["latex"] = {
            "ok": latex, "detail": "pdflatex and bibtex found" if latex else "install TeX Live (pdflatex, bibtex)",
        }
        search = search_health(settings.searxng_url)
        checks["searxng"] = {"ok": search["status"] == "ok", "detail": search["detail"]}
        try:
            inventory = redacted_inventory(settings.server_inventory_file)
            password_auth = any(server["auth"] == "password" for server in inventory)
            inventory_ok = not password_auth or shutil.which("sshpass") is not None or importlib.util.find_spec("pexpect") is not None
            inventory_detail = f"{len(inventory)} server(s), secret-safe broker ready"
            if password_auth and not inventory_ok:
                inventory_detail += "; sshpass and pexpect are missing"
        except (ValueError, OSError) as exc:
            inventory_ok = not settings.server_inventory_file.exists()
            inventory_detail = "optional; not configured" if inventory_ok else str(exc)
        checks["server_inventory"] = {"ok": inventory_ok, "detail": inventory_detail}
        default_cli = get_adapter(None).name
        for adapter in list_adapters():
            installed = adapter.is_installed()
            marker = " (default)" if adapter.name == default_cli else ""
            checks[f"cli:{adapter.name}"] = {
                "ok": installed,
                "detail": (f"{adapter.command()}{marker}" if installed
                           else f"{adapter.command()} not found on PATH{marker}"),
            }
        # Only the default CLI is required; others are optional plugins.
        required = (
            "controller", f"cli:{default_cli}", "python", "conda", "workspace", "trace_export",
            "searxng", "server_inventory", "latex",
        )
        return {"ready": all(checks[name]["ok"] for name in required), "checks": checks}

    @router.get("/agent-clis")
    def agent_clis() -> dict:
        return {"default": get_adapter(None).name, "clis": [adapter.info() for adapter in list_adapters()]}


    @router.get("/health")
    def health() -> dict:
        return {
            "version": __version__,
            "status": "degraded" if getattr(ctx.orch.controller, "last_error", None) else "ok",
            "controller_error": getattr(ctx.orch.controller, "last_error", None),
            "controller_consecutive_errors": getattr(ctx.orch.controller, "consecutive_errors", 0),
            "devin_command": settings.devin_command,
            "devin_model": settings.devin_model,
            "llm_model": settings.llm_model,
            "llm_max_tokens": settings.llm_max_tokens or None,
            "llm_configured": bool(settings.llm_api_key and settings.llm_api_key != "missing"),
            "auto_approve": settings.allow_auto_approve,
            "python_executable": settings.python_executable,
            "conda_env": settings.conda_env,
            "workspace_root": str(settings.workspace_root),
            "searxng_url": settings.searxng_url,
            "server_inventory_configured": settings.server_inventory_file.is_file(),
            "server_inventory_file": str(settings.server_inventory_file),
            "trace_export": settings.devin_export_traces,
            "default_agent_cli": get_adapter(None).name,
            "agent_clis": {adapter.name: adapter.is_installed() for adapter in list_adapters()},
            "sessions": len(ctx.sessions.all()),
        }

    # Stash refs for tests / smoke test.

    return router
