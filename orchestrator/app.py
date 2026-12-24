"""FastAPI application: wires the services together and serves the dashboard.

Endpoints live in ``orchestrator/api/`` (sessions, agents, approvals, reports,
admin, events, logs, system). Interactive API docs are at ``/docs``.
"""
from __future__ import annotations

import logging
import signal
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import ApiContext, build_routers
from .config import settings
from .control_loop import Orchestrator
from .cooling import FanControl
from .pty_manager import PTYManager
from .recorder import Recorder
from .safety import SafetyGate
from .session_store import SessionStore
from .version import __version__

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def _mount_dashboard(app: FastAPI) -> None:
    """Serve the React build (dashboard/dist) when it exists.

    The assets folder is briefly missing while the dashboard is being rebuilt,
    which must not stop the server from starting.

    In development, run ``npm run dev`` inside dashboard/ instead.
    """
    dist = Path(__file__).resolve().parent.parent / "dashboard" / "dist"
    if not dist.is_dir():
        return
    app.mount("/assets", StaticFiles(directory=str(dist / "assets"), check_dir=False), name="assets")

    @app.get("/", include_in_schema=False)
    def dashboard_root():
        # The page names hashed assets, so a cached copy breaks after a rebuild.
        return FileResponse(str(dist / "index.html"), headers={"Cache-Control": "no-cache"})

    @app.get("/favicon.svg", include_in_schema=False)
    def dashboard_favicon():
        icon = dist / "favicon.svg"
        if icon.is_file():
            return FileResponse(str(icon))
        raise HTTPException(status_code=404)


_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _guard_origin(app: FastAPI) -> None:
    """Refuse changes requested by other websites open in the same browser.

    The API has no login because it only listens locally, but a web page can
    still send requests to a local port. Browsers label those with Origin.
    """

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and request.method not in ("GET", "HEAD", "OPTIONS"):
            source = urlsplit(origin)
            if source.hostname not in _LOCAL_HOSTS and source.netloc != request.headers.get("host"):
                return JSONResponse({"detail": "request from another site refused"}, status_code=403)
        return await call_next(request)


def _stop_agents_on_signal(orch: Orchestrator) -> None:
    """Stop the agents as soon as the server is told to stop.

    Uvicorn first waits for open connections to close, and the dashboard keeps
    event streams open, so a server asked to stop could keep driving its agents
    for a long time while a new server drove the same runs. The server's own
    handler still runs afterwards.
    """
    if threading.current_thread() is not threading.main_thread():
        return  # tests run the app in a thread, where signals cannot be set
    for signum in (signal.SIGTERM, signal.SIGINT):
        previous = signal.getsignal(signum)

        def handler(number, frame, previous=previous):
            threading.Thread(target=orch.shutdown, name="stop-agents", daemon=True).start()
            if callable(previous):
                previous(number, frame)

        try:
            signal.signal(signum, handler)
        except (ValueError, OSError):
            return


def build_app() -> FastAPI:
    recorder = Recorder()
    pty_manager = PTYManager()
    sessions = SessionStore(recorder=recorder)
    safety = SafetyGate(allow_auto_approve=settings.allow_auto_approve)
    orch = Orchestrator(pty_manager, sessions, safety, recorder=recorder)
    fan = FanControl()
    ctx = ApiContext(recorder=recorder, pty=pty_manager, sessions=sessions, safety=safety, orch=orch, fan=fan)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        fan.start()
        _stop_agents_on_signal(orch)
        yield
        orch.shutdown()
        fan.stop()

    app = FastAPI(title="CLI Agent Research Orchestrator", version=__version__, lifespan=lifespan)
    _guard_origin(app)
    _mount_dashboard(app)
    for router in build_routers(ctx):
        app.include_router(router)

    # Stash refs for tests / smoke test.
    app.state.orch = orch
    app.state.sessions = sessions
    app.state.pty = pty_manager
    app.state.safety = safety
    app.state.recorder = recorder
    return app


app = build_app()


def main() -> None:
    import uvicorn

    # Open event streams must not keep a stopping server alive.
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info", timeout_graceful_shutdown=10)


if __name__ == "__main__":
    main()
