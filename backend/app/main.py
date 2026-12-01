"""WorkflowPilot FastAPI application factory.

Run:  uvicorn app.main:create_app --factory --reload --port 8089   (from the backend/ folder)
"""

from __future__ import annotations

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import Settings
from .db import Database
from .mock_crm.app import create_mock_crm_app
from .routers import audit, requests, system
from .services.crm_client import CRMClient
from .services.llm import LLMClient, OllamaClient
from .services.workflow import Workflow, WorkflowError


def create_app(
    settings: Settings | None = None,
    llm: LLMClient | None = None,
    crm_client: CRMClient | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    db = Database(settings.db_path)
    db.init_schema()

    mock_crm = create_mock_crm_app(db)
    if crm_client is None:
        if settings.crm_base_url:
            crm_client = CRMClient(settings.crm_base_url, timeout_seconds=settings.crm_timeout_seconds)
        else:
            crm_client = CRMClient(
                "http://mock-crm.internal",
                transport=httpx.ASGITransport(app=mock_crm),
                timeout_seconds=settings.crm_timeout_seconds,
            )
    llm = llm or OllamaClient(settings.ollama_base_url, settings.ollama_model, settings.ollama_timeout_seconds)

    workflow = Workflow(db, llm, crm_client)
    # Single-process app: anything still "in progress" before we serve can never finish.
    workflow.recover_interrupted()
    if settings.seed_sample_data:
        workflow.seed_if_empty()

    app = FastAPI(
        title="WorkflowPilot API",
        version="0.1.0",
        description="AI-assisted business request intake for the fictional company 19-AI-89. "
        "Extraction uses a real local LLM (Ollama); the CRM is simulated.",
    )
    app.state.settings = settings
    app.state.workflow = workflow
    app.state.mock_crm = mock_crm

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(WorkflowError)
    async def _workflow_error(_: Request, exc: WorkflowError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    app.include_router(requests.router)
    app.include_router(audit.router)
    app.include_router(system.router)
    app.mount("/mock-crm", mock_crm)
    return app
