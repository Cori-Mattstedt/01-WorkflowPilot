from __future__ import annotations

from fastapi import APIRouter, Query, Request

from ..schemas import AuditEventOut
from ..services import audit

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("", response_model=list[AuditEventOut])
def list_audit_events(
    request: Request,
    request_id: str | None = None,
    limit: int = Query(default=500, ge=1, le=2000),
) -> list[AuditEventOut]:
    with request.app.state.workflow.db.connect() as conn:
        return audit.list_events(conn, request_id=request_id, limit=limit)
