"""Append-only audit log."""

from __future__ import annotations

import sqlite3
from typing import Any, Literal

from ..db import dumps, loads, utcnow
from ..schemas import AuditEventOut

Actor = Literal["user", "ai", "system", "crm"]


def record(
    conn: sqlite3.Connection,
    request_id: str | None,
    event_type: str,
    actor: Actor,
    summary: str,
    details: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        "INSERT INTO audit_events (request_id, event_type, actor, summary, details_json, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (request_id, event_type, actor, summary, dumps(details or {}), utcnow()),
    )


def list_events(conn: sqlite3.Connection, request_id: str | None = None, limit: int = 500) -> list[AuditEventOut]:
    sql = "SELECT * FROM audit_events"
    params: list[Any] = []
    if request_id:
        sql += " WHERE request_id = ?"
        params.append(request_id)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    return [
        AuditEventOut(
            id=r["id"],
            request_id=r["request_id"],
            event_type=r["event_type"],
            actor=r["actor"],
            summary=r["summary"],
            details=loads(r["details_json"], {}),
            created_at=r["created_at"],
        )
        for r in conn.execute(sql, params)
    ]
