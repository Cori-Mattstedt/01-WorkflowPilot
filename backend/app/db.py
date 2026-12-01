"""SQLite schema and connection helper (standard library only)."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    id            TEXT PRIMARY KEY,
    source        TEXT NOT NULL,              -- 'sample' | 'webhook'
    channel       TEXT NOT NULL,              -- 'email' | 'web_form' | ...
    sender_name   TEXT,
    sender_email  TEXT,
    subject       TEXT NOT NULL,
    body          TEXT NOT NULL,
    received_at   TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'new',
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS extractions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id    TEXT NOT NULL REFERENCES requests(id),
    engine        TEXT NOT NULL,              -- e.g. 'ollama:qwen2.5:7b-instruct'
    valid         INTEGER NOT NULL,
    data_json     TEXT,                       -- validated ExtractionResult (null if invalid)
    raw_output    TEXT,                       -- last raw model response, for debugging
    errors_json   TEXT NOT NULL DEFAULT '[]',
    attempts      INTEGER NOT NULL,
    duration_ms   INTEGER NOT NULL,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reviews (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id           TEXT NOT NULL REFERENCES requests(id),
    extraction_id        INTEGER REFERENCES extractions(id),
    decision             TEXT NOT NULL,       -- 'approved' | 'rejected'
    final_data_json      TEXT,
    corrected_fields_json TEXT NOT NULL DEFAULT '[]',
    note                 TEXT,
    created_at           TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS actions (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id       TEXT NOT NULL REFERENCES requests(id),
    review_id        INTEGER NOT NULL REFERENCES reviews(id),
    action_type      TEXT NOT NULL,           -- 'crm.create_task'
    idempotency_key  TEXT NOT NULL UNIQUE,
    payload_json     TEXT NOT NULL,
    status           TEXT NOT NULL,           -- 'pending' | 'succeeded' | 'failed'
    attempts         INTEGER NOT NULL DEFAULT 0,
    external_id      TEXT,
    last_error       TEXT,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id   TEXT,
    event_type   TEXT NOT NULL,
    actor        TEXT NOT NULL,               -- 'user' | 'ai' | 'system' | 'crm'
    summary      TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_request ON audit_events(request_id);

-- Owned by the SIMULATED mock CRM sub-app (stand-in for an external system).
CREATE TABLE IF NOT EXISTS crm_tasks (
    id               TEXT PRIMARY KEY,
    idempotency_key  TEXT UNIQUE,
    title            TEXT NOT NULL,
    description      TEXT NOT NULL,
    customer_name    TEXT NOT NULL,
    customer_company TEXT,
    customer_email   TEXT,
    category         TEXT NOT NULL,
    priority         TEXT NOT NULL,
    due_date         TEXT,
    checklist_json   TEXT NOT NULL DEFAULT '[]',
    external_ref     TEXT,
    status           TEXT NOT NULL DEFAULT 'open',
    created_at       TEXT NOT NULL
);
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA)


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def loads(value: str | None, default: Any = None) -> Any:
    if value is None:
        return default
    return json.loads(value)
