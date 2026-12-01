"""LLM client abstraction + the real Ollama implementation.

The workflow only depends on the `LLMClient` protocol, so tests can inject a fake client and the
real app uses `OllamaClient` (local inference via Ollama's HTTP API).
"""

from __future__ import annotations

from typing import Any, Protocol

import httpx


class LLMError(Exception):
    """The model could not be called (unreachable, timeout, model missing, HTTP error)."""


Message = dict[str, str]


class LLMClient(Protocol):
    engine_name: str

    async def complete_json(self, messages: list[Message], schema: dict[str, Any]) -> str:
        """Return the raw text of the model's reply. Must raise LLMError on transport failures."""
        ...

    async def status(self) -> dict[str, Any]:
        ...


class OllamaClient:
    def __init__(self, base_url: str, model: str, timeout_seconds: float = 180.0):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.engine_name = f"ollama:{model}"

    async def complete_json(self, messages: list[Message], schema: dict[str, Any]) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            # Ollama structured outputs: constrains decoding to this JSON schema.
            # We STILL validate the result ourselves — constrained decoding is not a guarantee.
            "format": schema,
            "options": {"temperature": 0},
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(f"{self.base_url}/api/chat", json=payload)
        except httpx.TimeoutException as exc:
            raise LLMError(f"Ollama did not respond within {self.timeout_seconds:.0f}s") from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"Could not reach Ollama at {self.base_url} ({exc.__class__.__name__})") from exc

        if resp.status_code == 404:
            raise LLMError(f"Model '{self.model}' is not installed. Run: ollama pull {self.model}")
        if resp.status_code >= 400:
            raise LLMError(f"Ollama returned HTTP {resp.status_code}: {resp.text[:300]}")
        try:
            return str(resp.json()["message"]["content"])
        except (ValueError, KeyError, TypeError) as exc:
            raise LLMError("Ollama returned an unexpected response shape") from exc

    async def status(self) -> dict[str, Any]:
        info: dict[str, Any] = {
            "engine": self.engine_name,
            "model": self.model,
            "base_url": self.base_url,
            "reachable": False,
            "model_available": False,
        }
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
            resp.raise_for_status()
            names = {m.get("name") for m in resp.json().get("models", [])}
            info["reachable"] = True
            info["model_available"] = self.model in names or f"{self.model}:latest" in names
        except (httpx.HTTPError, ValueError):
            pass
        return info
