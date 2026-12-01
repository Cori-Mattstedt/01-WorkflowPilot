from __future__ import annotations

from fastapi import APIRouter, Request

from ..schemas import ApproveBody, PreviewBody, RejectBody, RequestDetail, RequestSummary, TaskPreviewOut
from ..services.workflow import Workflow

router = APIRouter(prefix="/api/requests", tags=["requests"])


def _wf(request: Request) -> Workflow:
    return request.app.state.workflow


@router.get("", response_model=list[RequestSummary])
def list_requests(request: Request) -> list[RequestSummary]:
    return _wf(request).list_requests()


@router.get("/{request_id}", response_model=RequestDetail)
def get_request(request_id: str, request: Request) -> RequestDetail:
    return _wf(request).get_request(request_id)


@router.post("/{request_id}/extract", response_model=RequestDetail)
async def extract(request_id: str, request: Request) -> RequestDetail:
    """Run REAL local AI extraction (Ollama) and validate the result against the schema."""
    return await _wf(request).extract(request_id)


@router.post("/{request_id}/preview-task", response_model=TaskPreviewOut)
def preview_task(request_id: str, body: PreviewBody, request: Request) -> TaskPreviewOut:
    """Dry run: validate reviewed data and return the exact CRM payload approval would send.

    No side effects: nothing is stored, nothing is sent, nothing is audited.
    """
    return TaskPreviewOut(**_wf(request).preview_task(request_id, body.data))


@router.post("/{request_id}/approve", response_model=RequestDetail)
async def approve(request_id: str, body: ApproveBody, request: Request) -> RequestDetail:
    """Human approval gate. Requires `confirm: true`; then creates a task in the (mock) CRM."""
    return await _wf(request).approve(request_id, body)


@router.post("/{request_id}/reject", response_model=RequestDetail)
async def reject(request_id: str, body: RejectBody, request: Request) -> RequestDetail:
    return await _wf(request).reject(request_id, body)


@router.post("/{request_id}/retry-action", response_model=RequestDetail)
async def retry_action(request_id: str, request: Request) -> RequestDetail:
    """Retry a failed CRM action. Reuses the same Idempotency-Key, so no duplicates."""
    return await _wf(request).retry_action(request_id)
