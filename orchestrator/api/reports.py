"""Report library: list, read, and rebuild the documents runs produced."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..config import settings
from ..reports import (
    HypothesisPage, ReportEntry, build_report, find_reports, list_artifacts, list_hypotheses, resolve_artifact,
)
from ..reports.catalog import ARTIFACT_TYPES, describe
from .context import ApiContext


class CompileRequest(BaseModel):
    path: str = Field(..., min_length=1, max_length=500)


def build_router(ctx: ApiContext) -> APIRouter:
    router = APIRouter()

    def _file_or_error(workspace: Path, relative: str) -> Path:
        try:
            path = resolve_artifact(workspace, relative)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if not path.is_file():
            raise HTTPException(status_code=404, detail=f"{relative} not found")
        return path

    @router.get("/reports")
    def list_reports() -> list[ReportEntry]:
        """Reports of every folder below the workspace root, newest first."""
        owners = ctx.sessions_by_workspace()
        found: list[ReportEntry] = []
        for child in sorted(settings.workspace_root.resolve().iterdir()):
            if child.is_dir() and not child.name.startswith("."):
                found += find_reports(child, owners.get(str(child)))
        return sorted(found, key=lambda entry: entry.updated_at, reverse=True)

    @router.get("/sessions/{sid}/reports")
    def list_session_reports(sid: str) -> list[ReportEntry]:
        session = ctx.session_or_404(sid)
        if not session.workspace or not Path(session.workspace).is_dir():
            return []
        return find_reports(Path(session.workspace).resolve(), sid)

    @router.get("/sessions/{sid}/hypotheses")
    def list_session_hypotheses(sid: str) -> list[HypothesisPage]:
        """One page per experiment: research questions, hypotheses, status."""
        session = ctx.session_or_404(sid)
        if not session.workspace or not Path(session.workspace).is_dir():
            return []
        return list_hypotheses(Path(session.workspace).resolve())

    @router.get("/reports/{run}/files")
    def list_files(run: str) -> list[dict]:
        return list_artifacts(ctx.run_folder_or_404(run))

    @router.get("/reports/{run}/file")
    def read_file(run: str, path: str) -> FileResponse:
        target = _file_or_error(ctx.run_folder_or_404(run), path)
        return FileResponse(
            target, media_type=ARTIFACT_TYPES[target.suffix.lower()], filename=target.name,
            content_disposition_type="inline",
            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"},
        )

    @router.post("/reports/{run}/compile")
    def compile_report(run: str, req: CompileRequest) -> ReportEntry:
        workspace = ctx.run_folder_or_404(run)
        target = _file_or_error(workspace, req.path)
        if target.suffix != ".tex":
            raise HTTPException(status_code=400, detail="only .tex documents can be built")
        build_report(target)
        return describe(workspace, target, ctx.sessions_by_workspace().get(str(workspace)))

    return router
