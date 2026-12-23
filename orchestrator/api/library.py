"""Reading library: papers, ideas, reading order, and what has been read."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..config import settings
from ..library import Library, PaperDetail, load_library, paper_detail, paper_pdf, read_papers, set_read
from .context import ApiContext


class LibrarySummary(BaseModel):
    """One run with something to read."""

    run: str
    session_id: Optional[str] = None
    papers: int
    ideas: int
    read: int
    updated_at: float


class LibraryResponse(Library):
    run: str
    # Paper id -> time it was marked as read.
    read: dict[str, float]


class ReadRequest(BaseModel):
    paper: str = Field(..., min_length=1, max_length=200)
    read: bool


def build_router(ctx: ApiContext) -> APIRouter:
    router = APIRouter()

    @router.get("/library")
    def list_libraries() -> list[LibrarySummary]:
        """Every run that wrote anything, newest first."""
        owners = ctx.sessions_by_workspace()
        found = []
        for folder in settings.workspace_root.resolve().iterdir():
            outputs = folder / "outputs"
            if folder.name.startswith(".") or not outputs.is_dir() or not any(outputs.iterdir()):
                continue
            library = load_library(folder)
            known = {paper.id for paper in library.papers}
            found.append(LibrarySummary(
                run=folder.name, session_id=owners.get(str(folder)), papers=len(known), ideas=len(library.ideas),
                read=len(known & read_papers(folder.name).keys()),
                updated_at=max([library.updated_at, *(p.stat().st_mtime for p in outputs.iterdir())]),
            ))
        return sorted(found, key=lambda item: item.updated_at, reverse=True)

    @router.get("/library/{run}")
    def get_library(run: str) -> LibraryResponse:
        library = load_library(ctx.run_folder_or_404(run))
        return LibraryResponse(run=run, read=read_papers(run), **dict(library))

    @router.get("/library/{run}/paper")
    def get_paper(run: str, id: str = Query(..., max_length=200)) -> PaperDetail:
        detail = paper_detail(ctx.run_folder_or_404(run), id)
        if detail is None:
            raise HTTPException(status_code=404, detail=f"paper {id} not found")
        return detail

    @router.get("/library/{run}/pdf")
    def get_pdf(run: str, id: str = Query(..., max_length=200)) -> FileResponse:
        path = paper_pdf(ctx.run_folder_or_404(run), id)
        if path is None:
            raise HTTPException(status_code=404, detail=f"no downloaded PDF for {id}")
        return FileResponse(
            path, media_type="application/pdf", filename=path.name, content_disposition_type="inline",
            headers={"X-Content-Type-Options": "nosniff"},
        )

    @router.put("/library/{run}/read")
    def mark_read(run: str, req: ReadRequest) -> dict[str, float]:
        library = load_library(ctx.run_folder_or_404(run))
        if req.paper not in {paper.id for paper in library.papers}:
            raise HTTPException(status_code=404, detail=f"paper {req.paper} not found")
        return set_read(run, req.paper, req.read)

    return router
