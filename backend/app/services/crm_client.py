"""HTTP client for the CRM/ticketing API.

By default it talks to the SIMULATED mock CRM in-process (httpx ASGITransport), which still
exercises real HTTP semantics: status codes, headers, JSON bodies, timeouts.
Set CRM_BASE_URL to call any server that implements the same contract over the network.

The CRM is an external system, so its responses are treated as untrusted: anything other than
HTTP 200/201 with a JSON object carrying a non-empty string `id` becomes a `CRMError`.
"""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, StrictStr, ValidationError


class CRMError(Exception):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class CRMTaskResponse(BaseModel):
    """Minimum we rely on from a successful create-task response."""

    model_config = ConfigDict(extra="allow")

    id: StrictStr = Field(min_length=1, max_length=100, pattern=r"^\S+$")


def _error_detail(resp: httpx.Response) -> str:
    """Best-effort, never-raising description of an error response body."""
    try:
        body = resp.json()
    except ValueError:
        return resp.text.strip() or "(empty body)"
    if isinstance(body, dict) and "detail" in body:
        return str(body["detail"])
    return str(body)


class CRMClient:
    def __init__(self, base_url: str, transport: httpx.AsyncBaseTransport | None = None, timeout_seconds: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.transport = transport
        self.timeout_seconds = timeout_seconds

    @property
    def mode(self) -> str:
        return "mock-in-process" if self.transport is not None else "http"

    async def create_task(self, payload: dict[str, Any], idempotency_key: str) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url, transport=self.transport, timeout=self.timeout_seconds
            ) as client:
                resp = await client.post(
                    "/api/v1/tasks", json=payload, headers={"Idempotency-Key": idempotency_key}
                )
        except httpx.TimeoutException as exc:
            raise CRMError(f"CRM did not respond within {self.timeout_seconds:.0f}s") from exc
        except httpx.HTTPError as exc:
            raise CRMError(f"Could not reach CRM ({exc.__class__.__name__})") from exc

        if resp.status_code not in (200, 201):
            kind = "error" if resp.status_code >= 400 else "unexpected status"
            raise CRMError(
                f"CRM returned HTTP {resp.status_code} ({kind}): {_error_detail(resp)[:300]}", resp.status_code
            )
        try:
            body = resp.json()
        except ValueError as exc:
            raise CRMError("CRM returned a success status but the body is not JSON", resp.status_code) from exc
        if not isinstance(body, dict):
            raise CRMError("CRM returned a success status but the body is not a JSON object", resp.status_code)
        try:
            CRMTaskResponse.model_validate(body)
        except ValidationError as exc:
            raise CRMError(
                "CRM returned a success status without a valid task id", resp.status_code
            ) from exc
        return body
