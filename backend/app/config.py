"""Environment-driven settings. No secrets are hard-coded; see .env.example."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader (KEY=VALUE lines) so we don't need python-dotenv.

    Existing environment variables always win over the file.
    """
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _resolve_db_path(value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else BACKEND_DIR / p


@dataclass(frozen=True)
class Settings:
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b-instruct"
    ollama_timeout_seconds: float = 180.0
    db_path: Path = field(default_factory=lambda: BACKEND_DIR / "data" / "workflowpilot.db")
    crm_base_url: str = ""  # empty → in-process mock CRM
    crm_timeout_seconds: float = 10.0
    cors_origins: tuple[str, ...] = ("http://localhost:5189",)
    seed_sample_data: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        _load_dotenv(BACKEND_DIR / ".env")
        env = os.environ
        return cls(
            ollama_base_url=env.get("OLLAMA_BASE_URL", cls.ollama_base_url).rstrip("/"),
            ollama_model=env.get("OLLAMA_MODEL", cls.ollama_model),
            ollama_timeout_seconds=float(env.get("OLLAMA_TIMEOUT_SECONDS", cls.ollama_timeout_seconds)),
            db_path=_resolve_db_path(env.get("WP_DB_PATH", "data/workflowpilot.db")),
            crm_base_url=env.get("CRM_BASE_URL", "").rstrip("/"),
            crm_timeout_seconds=float(env.get("CRM_TIMEOUT_SECONDS", cls.crm_timeout_seconds)),
            cors_origins=tuple(
                o.strip() for o in env.get("CORS_ORIGINS", "http://localhost:5189").split(",") if o.strip()
            ),
        )
