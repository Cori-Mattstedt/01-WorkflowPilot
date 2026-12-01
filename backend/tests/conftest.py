from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.crm_client import CRMClient

VALID_EXTRACTION: dict[str, Any] = {
    "customer_name": "Dana Whitfield",
    "customer_company": "Maple Ridge Dental",
    "customer_email": "dana.whitfield@mapleridgedental.example",
    "request_type": "support_issue",
    "urgency": "critical",
    "summary": "All three front-desk printers are offline; clinic cannot print intake forms.",
    "key_dates": [
        {"label": "Issue started", "date": "2026-11-30", "kind": "other", "original_text": "this morning"},
        {"label": "Printers needed working", "date": "2026-12-04", "kind": "deadline", "original_text": "by Friday"},
    ],
    "required_actions": ["Remote in to diagnose print server", "Call Dana at 555-0142"],
    "missing_details": ["Printer models"],
    "confidence": 0.92,
}


class FakeLLM:
    """Deterministic stand-in for Ollama. Each call pops the next scripted response."""

    engine_name = "fake:test-model"

    def __init__(self, responses: list[str | Exception]):
        self.responses = list(responses)
        self.calls: list[list[dict[str, str]]] = []

    async def complete_json(self, messages, schema):  # noqa: ANN001
        self.calls.append(messages)
        if not self.responses:
            raise AssertionError("FakeLLM ran out of scripted responses")
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    async def status(self) -> dict[str, Any]:
        return {"engine": self.engine_name, "model": "test-model", "reachable": True, "model_available": True}


def valid_json(**overrides: Any) -> str:
    return json.dumps({**VALID_EXTRACTION, **overrides})


@pytest.fixture
def make_client(tmp_path: Path) -> Callable[..., tuple[TestClient, FakeLLM]]:
    def _make(responses: list[str | Exception] | None = None, crm_client: CRMClient | None = None):
        llm = FakeLLM(responses or [])
        app = create_app(Settings(db_path=tmp_path / "test.db"), llm=llm, crm_client=crm_client)
        return TestClient(app), llm

    return _make
