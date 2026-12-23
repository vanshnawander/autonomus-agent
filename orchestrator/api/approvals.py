"""Human approval queue."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..schemas import ApprovalRequest, Event
from .context import ApiContext


def build_router(ctx: ApiContext) -> APIRouter:
    router = APIRouter()

    @router.get("/sessions/{sid}/approvals")
    def list_approvals(sid: str) -> list[dict]:
        ctx.session_or_404(sid)
        return [a.model_dump() for a in ctx.safety.pending(session_id=sid)]

    @router.post("/sessions/{sid}/approvals/{apid}")
    def resolve_approval(sid: str, apid: str, req: ApprovalRequest) -> dict:
        s = ctx.session_or_404(sid)
        item = ctx.safety.resolve(apid, req.approved, session_id=sid)
        if item is None:
            raise HTTPException(status_code=404, detail="approval not found or already resolved")
        s.emit(Event(
            type="human_approval_resolved",
            session_id=sid,
            agent_id=item.agent_id,
            data={"approval_id": apid, "approved": req.approved, "reason": req.reason},
        ))
        return {"approval_id": apid, "approved": req.approved}

    return router
