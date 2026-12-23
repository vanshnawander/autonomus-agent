"""HTTP API, one router module per area.

``context.ApiContext`` carries the live services; each module exposes
``build_router(ctx)`` and app.py mounts them all.
"""
from fastapi import APIRouter

from . import admin, agents, approvals, assistant, events, library, logs, reports, sessions, system, usage
from .context import ApiContext

_MODULES = (sessions, agents, approvals, reports, library, assistant, admin, events, logs, system, usage)


def build_routers(ctx: ApiContext) -> list[APIRouter]:
    return [module.build_router(ctx) for module in _MODULES]


__all__ = ["ApiContext", "build_routers"]
