from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    """Liveness plus honest labels for what is real and what is simulated."""
    wf = request.app.state.workflow
    return {
        "status": "ok",
        "demo_mode": True,
        "ai": await wf.llm.status(),
        "crm": {
            "mode": wf.crm.mode,
            "simulated": wf.crm.mode == "mock-in-process",
            "outage": request.app.state.mock_crm.state.simulation.outage,
        },
    }


@router.post("/demo/reset")
def reset_demo(request: Request) -> dict[str, Any]:
    """Delete all workflow + mock CRM data and reload the fictional sample requests."""
    n = request.app.state.workflow.reset_demo()
    return {"reset": True, "sample_requests": n}
