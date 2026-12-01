"""Workflow engine: status machine, approval gate, CRM action execution.

All state transitions go through `_transition`, which (1) refuses any transition that is not in
`TRANSITIONS` (the state machine documented in AGENTS.md) and (2) uses a conditional UPDATE
(`... WHERE status IN (...)`) so concurrent or repeated clicks cannot run the same step twice.
"""

from __future__ import annotations

import logging
import sqlite3
from typing import Any

from pydantic import ValidationError

from ..db import Database, dumps, loads, utcnow
from ..sample_data import SAMPLE_REQUESTS
from ..schemas import (
    ActionOut,
    ApproveBody,
    ApprovedTaskData,
    ExtractionOut,
    ExtractionResult,
    RejectBody,
    RequestDetail,
    RequestSummary,
    ReviewOut,
    suggest_due_date,
)
from . import audit
from .crm_client import CRMClient, CRMError
from .extraction import run_extraction
from .llm import LLMClient

log = logging.getLogger(__name__)


class WorkflowError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


# The ONLY allowed request status transitions (mirrors AGENTS.md section 4).
# `_transition` refuses anything else, so the code cannot drift from the documented state machine.
TRANSITIONS: dict[str, frozenset[str]] = {
    "new": frozenset({"extracting", "rejected"}),
    "extracting": frozenset({"needs_review", "extraction_failed"}),
    "extraction_failed": frozenset({"extracting", "rejected"}),
    "needs_review": frozenset({"extracting", "approved", "rejected"}),
    "approved": frozenset({"completed", "action_failed"}),
    "action_failed": frozenset({"completed", "action_failed"}),
    "completed": frozenset(),
    "rejected": frozenset(),
}

EXTRACTABLE = ("new", "extraction_failed", "needs_review")
REJECTABLE = ("new", "needs_review", "extraction_failed")

# Fields compared to detect human corrections (confidence is the model's own score, not data).
COMPARED_FIELDS = (
    "customer_name",
    "customer_company",
    "customer_email",
    "request_type",
    "urgency",
    "summary",
    "key_dates",
    "required_actions",
    "missing_details",
    "due_date",
)


def _transition(conn: sqlite3.Connection, request_id: str, allowed: tuple[str, ...], new_status: str) -> bool:
    """Atomically move a request from one of `allowed` to `new_status`; False if it was elsewhere."""
    for old in allowed:
        if new_status not in TRANSITIONS[old]:
            raise RuntimeError(f"Illegal status transition {old} -> {new_status}")
    placeholders = ",".join("?" * len(allowed))
    cur = conn.execute(
        f"UPDATE requests SET status = ?, updated_at = ? WHERE id = ? AND status IN ({placeholders})",
        (new_status, utcnow(), request_id, *allowed),
    )
    return cur.rowcount == 1


def corrected_fields(ai: dict[str, Any] | None, final: dict[str, Any]) -> list[str]:
    """Fields where the approved data differs from the AI suggestion (incl. the suggested due date)."""
    if ai is None:
        return list(COMPARED_FIELDS)
    try:
        suggested = suggest_due_date(ExtractionResult.model_validate(ai).key_dates)
    except ValidationError:
        suggested = None
    ai = {**ai, "due_date": suggested}
    return [f for f in COMPARED_FIELDS if ai.get(f) != final.get(f)]


def build_task_payload(request_id: str, data: ApprovedTaskData) -> dict[str, Any]:
    description = data.summary
    if data.missing_details:
        description += "\n\nStill missing from customer:\n" + "\n".join(f"- {m}" for m in data.missing_details)
    description += f"\n\nSource: WorkflowPilot request {request_id} (human-approved AI extraction)."
    title = data.summary if len(data.summary) <= 120 else data.summary[:117].rstrip() + "..."
    return {
        "title": title,
        "description": description,
        "customer_name": data.customer_name,
        "customer_company": data.customer_company,
        "customer_email": data.customer_email,
        "category": data.request_type,
        "priority": data.urgency,
        "due_date": data.due_date,  # chosen by the reviewer; never inferred from other dates
        "checklist": data.required_actions,
        "external_ref": request_id,
    }


def _classification(approved: dict[str, Any] | None, ai: dict[str, Any] | None) -> dict[str, Any]:
    """Human-approved urgency/type are authoritative; the AI suggestion is only a fallback."""
    if approved:
        return {"urgency": approved.get("urgency"), "request_type": approved.get("request_type"),
                "classification_source": "human"}
    if ai:
        return {"urgency": ai.get("urgency"), "request_type": ai.get("request_type"),
                "classification_source": "ai"}
    return {"urgency": None, "request_type": None, "classification_source": None}


class Workflow:
    def __init__(self, db: Database, llm: LLMClient, crm: CRMClient):
        self.db = db
        self.llm = llm
        self.crm = crm

    # ---------- seeding ----------

    def seed_if_empty(self) -> int:
        with self.db.connect() as conn:
            if conn.execute("SELECT COUNT(*) FROM requests").fetchone()[0]:
                return 0
            return self._seed(conn)

    def reset_demo(self) -> int:
        with self.db.connect() as conn:
            # Take the database write lock BEFORE the busy check, so check + delete + reseed are
            # one atomic transaction. Every workflow claim (new -> extracting, needs_review ->
            # approved, failed -> pending action) is a write, so it either committed before this
            # point (and the check below sees it → 409) or waits until the reset has committed
            # (and then runs against the fresh data). Nothing started meanwhile can be erased.
            conn.execute("BEGIN IMMEDIATE")
            busy = conn.execute(
                "SELECT id FROM requests WHERE status IN ('extracting', 'approved')"
                " UNION SELECT request_id FROM actions WHERE status = 'pending' ORDER BY 1"
            ).fetchall()
            if busy:
                ids = ", ".join(r[0] for r in busy)
                raise WorkflowError(409, f"Cannot reset while work is in progress ({ids}). Try again in a moment.")
            for table in ("actions", "reviews", "extractions", "audit_events", "crm_tasks", "requests"):
                conn.execute(f"DELETE FROM {table}")
            n = self._seed(conn)
            audit.record(conn, None, "demo.reset", "user", f"Demo data reset ({n} sample requests)")
            return n

    def _seed(self, conn: sqlite3.Connection) -> int:
        now = utcnow()
        for r in SAMPLE_REQUESTS:
            conn.execute(
                "INSERT INTO requests (id, source, channel, sender_name, sender_email, subject, body,"
                " received_at, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (r["id"], "sample", r["channel"], r["sender_name"], r["sender_email"], r["subject"],
                 r["body"], r["received_at"], "new", now, now),
            )
        audit.record(conn, None, "demo.seeded", "system", f"Loaded {len(SAMPLE_REQUESTS)} fictional sample requests")
        return len(SAMPLE_REQUESTS)

    # ---------- recovery ----------

    def recover_interrupted(self) -> list[str]:
        """Repair work left half-done by a previous process (crash, Ctrl+C, power loss).

        Must run at startup, before requests are served: the app is single-process, so anything
        still 'in progress' at that moment can no longer finish. Only documented transitions are
        used, and every repair is written to the audit log. Returns the affected request ids.
        """
        recovered: list[str] = []
        msg_extract = "Interrupted: the backend stopped before the AI result was saved. Run the extraction again."
        msg_action = ("Interrupted: the backend stopped before the CRM result was recorded. The CRM may or may "
                      "not have created the task; retrying is safe because it reuses the same idempotency key.")
        with self.db.connect() as conn:
            for (rid,) in conn.execute("SELECT id FROM requests WHERE status = 'extracting'").fetchall():
                if not _transition(conn, rid, ("extracting",), "extraction_failed"):
                    continue
                conn.execute(
                    "INSERT INTO extractions (request_id, engine, valid, data_json, raw_output, errors_json,"
                    " attempts, duration_ms, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (rid, self.llm.engine_name, 0, None, None, dumps([msg_extract]), 0, 0, utcnow()),
                )
                audit.record(conn, rid, "extraction.interrupted", "system",
                             "Recovered interrupted AI extraction → extraction_failed (retry available)")
                recovered.append(rid)

            pending = conn.execute(
                "SELECT a.id, a.request_id, a.idempotency_key, r.status FROM actions a"
                " JOIN requests r ON r.id = a.request_id WHERE a.status = 'pending'"
            ).fetchall()
            for a in pending:
                conn.execute(
                    "UPDATE actions SET status = 'failed', last_error = ?, updated_at = ? WHERE id = ?",
                    (msg_action, utcnow(), a["id"]),
                )
                if a["status"] == "approved":
                    _transition(conn, a["request_id"], ("approved",), "action_failed")
                elif a["status"] == "action_failed":
                    _transition(conn, a["request_id"], ("action_failed",), "action_failed")
                audit.record(conn, a["request_id"], "crm.call_interrupted", "system",
                             "Recovered interrupted CRM call → action_failed (safe retry available)",
                             {"idempotency_key": a["idempotency_key"]})
                recovered.append(a["request_id"])
        if recovered:
            log.warning("Recovered interrupted work for: %s", ", ".join(recovered))
        return recovered

    # ---------- reads ----------

    def list_requests(self) -> list[RequestSummary]:
        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT r.*, e.data_json, rv.final_data_json FROM requests r
                LEFT JOIN extractions e ON e.id = (
                    SELECT id FROM extractions WHERE request_id = r.id AND valid = 1 ORDER BY id DESC LIMIT 1)
                LEFT JOIN reviews rv ON rv.id = (
                    SELECT id FROM reviews WHERE request_id = r.id AND decision = 'approved'
                    ORDER BY id DESC LIMIT 1)
                ORDER BY r.received_at DESC
                """
            ).fetchall()
        return [
            RequestSummary(
                id=r["id"], source=r["source"], channel=r["channel"], sender_name=r["sender_name"],
                sender_email=r["sender_email"], subject=r["subject"], received_at=r["received_at"],
                status=r["status"],
                **_classification(loads(r["final_data_json"]), loads(r["data_json"])),
            )
            for r in rows
        ]

    def get_request(self, request_id: str) -> RequestDetail:
        with self.db.connect() as conn:
            return self._detail(conn, request_id)

    def _detail(self, conn: sqlite3.Connection, request_id: str) -> RequestDetail:
        r = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
        if not r:
            raise WorkflowError(404, f"Request {request_id} not found")
        e = conn.execute(
            "SELECT * FROM extractions WHERE request_id = ? ORDER BY id DESC LIMIT 1", (request_id,)
        ).fetchone()
        rv = conn.execute(
            "SELECT * FROM reviews WHERE request_id = ? ORDER BY id DESC LIMIT 1", (request_id,)
        ).fetchone()
        a = conn.execute(
            "SELECT * FROM actions WHERE request_id = ? ORDER BY id DESC LIMIT 1", (request_id,)
        ).fetchone()
        extraction = None
        if e:
            valid, errors, data = bool(e["valid"]), loads(e["errors_json"], []), None
            if e["data_json"]:
                try:
                    data = ExtractionResult.model_validate(loads(e["data_json"]))
                except ValidationError:
                    # Stored under an older schema version: never act on it, ask for a re-run.
                    valid = False
                    errors = ["Stored extraction does not match the current schema; re-run AI extraction"]
            extraction = ExtractionOut(
                id=e["id"], engine=e["engine"], valid=valid, data=data,
                suggested_due_date=suggest_due_date(data.key_dates) if data else None,
                raw_output=e["raw_output"], errors=errors, attempts=e["attempts"],
                duration_ms=e["duration_ms"], created_at=e["created_at"],
            )
        review = None
        if rv:
            review = ReviewOut(
                id=rv["id"], decision=rv["decision"], final_data=loads(rv["final_data_json"]),
                corrected_fields=loads(rv["corrected_fields_json"], []), note=rv["note"],
                created_at=rv["created_at"],
            )
        action = None
        if a:
            action = ActionOut(
                id=a["id"], action_type=a["action_type"], idempotency_key=a["idempotency_key"],
                payload=loads(a["payload_json"], {}), status=a["status"], attempts=a["attempts"],
                external_id=a["external_id"], last_error=a["last_error"], updated_at=a["updated_at"],
            )
        valid_data = extraction.data if extraction and extraction.valid else None
        approved_data = review.final_data if review and review.decision == "approved" else None
        return RequestDetail(
            id=r["id"], source=r["source"], channel=r["channel"], sender_name=r["sender_name"],
            sender_email=r["sender_email"], subject=r["subject"], received_at=r["received_at"],
            status=r["status"], body=r["body"],
            **_classification(approved_data, valid_data.model_dump() if valid_data else None),
            extraction=extraction, review=review, action=action,
        )

    # ---------- AI extraction ----------

    async def extract(self, request_id: str) -> RequestDetail:
        with self.db.connect() as conn:
            req = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
            if not req:
                raise WorkflowError(404, f"Request {request_id} not found")
            if not _transition(conn, request_id, EXTRACTABLE, "extracting"):
                raise WorkflowError(409, f"Cannot run extraction while request is '{req['status']}'")
            audit.record(conn, request_id, "extraction.started", "system",
                         f"AI extraction started ({self.llm.engine_name})")
            req = dict(req)

        outcome = await run_extraction(self.llm, req)

        with self.db.connect() as conn:
            new_status = "needs_review" if outcome.valid else "extraction_failed"
            if not _transition(conn, request_id, ("extracting",), new_status):
                # The request left 'extracting' meanwhile (demo reset or interrupted-run recovery):
                # discard this result rather than attach it to a request it no longer belongs to.
                log.warning("Discarding extraction result for %s: request is no longer extracting", request_id)
                return self._detail(conn, request_id)
            conn.execute(
                "INSERT INTO extractions (request_id, engine, valid, data_json, raw_output, errors_json,"
                " attempts, duration_ms, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (request_id, outcome.engine, int(outcome.valid),
                 dumps(outcome.data.model_dump()) if outcome.data else None,
                 outcome.raw_output, dumps(outcome.errors), outcome.attempts, outcome.duration_ms, utcnow()),
            )
            if outcome.valid:
                assert outcome.data is not None
                audit.record(
                    conn, request_id, "extraction.succeeded", "ai",
                    f"Extracted {outcome.data.request_type} / {outcome.data.urgency} urgency "
                    f"(confidence {outcome.data.confidence:.2f})",
                    {"engine": outcome.engine, "attempts": outcome.attempts, "duration_ms": outcome.duration_ms},
                )
            else:
                kind = "AI engine unavailable" if outcome.llm_unavailable else "Model output failed schema validation"
                audit.record(
                    conn, request_id, "extraction.failed", "system" if outcome.llm_unavailable else "ai",
                    f"{kind} after {outcome.attempts} attempt(s)",
                    {"engine": outcome.engine, "errors": outcome.errors[:10], "duration_ms": outcome.duration_ms},
                )
            return self._detail(conn, request_id)

    # ---------- human decisions ----------

    def preview_task(self, request_id: str, data: ApprovedTaskData) -> dict[str, Any]:
        """Exactly the CRM payload that approving `data` would send. No side effects, no audit."""
        with self.db.connect() as conn:
            req = conn.execute("SELECT status FROM requests WHERE id = ?", (request_id,)).fetchone()
            if not req:
                raise WorkflowError(404, f"Request {request_id} not found")
            if req["status"] != "needs_review":
                raise WorkflowError(409, f"Request is '{req['status']}' and cannot be approved")
            ext = conn.execute(
                "SELECT data_json FROM extractions WHERE request_id = ? AND valid = 1 ORDER BY id DESC LIMIT 1",
                (request_id,),
            ).fetchone()
        return {
            "payload": build_task_payload(request_id, data),
            "corrected_fields": corrected_fields(loads(ext["data_json"]) if ext else None, data.model_dump()),
            "crm_mode": self.crm.mode,
        }

    async def approve(self, request_id: str, body: ApproveBody) -> RequestDetail:
        if body.confirm is not True:
            raise WorkflowError(400, "Explicit confirmation is required: set confirm=true to approve this action")
        final = body.data.model_dump()
        with self.db.connect() as conn:
            req = conn.execute("SELECT status FROM requests WHERE id = ?", (request_id,)).fetchone()
            if not req:
                raise WorkflowError(404, f"Request {request_id} not found")
            if not _transition(conn, request_id, ("needs_review",), "approved"):
                raise WorkflowError(409, f"Request is '{req['status']}' and cannot be approved")
            ext = conn.execute(
                "SELECT id, data_json FROM extractions WHERE request_id = ? AND valid = 1 ORDER BY id DESC LIMIT 1",
                (request_id,),
            ).fetchone()
            changed = corrected_fields(loads(ext["data_json"]) if ext else None, final)
            cur = conn.execute(
                "INSERT INTO reviews (request_id, extraction_id, decision, final_data_json, corrected_fields_json,"
                " note, created_at) VALUES (?,?,?,?,?,?,?)",
                (request_id, ext["id"] if ext else None, "approved", dumps(final), dumps(changed), body.note, utcnow()),
            )
            review_id = cur.lastrowid
            payload = build_task_payload(request_id, body.data)
            key = f"wp-{request_id}-review-{review_id}"
            audit.record(
                conn, request_id, "review.approved", "user",
                "Human explicitly confirmed CRM task creation"
                + (f" with corrections to: {', '.join(changed)}" if changed else " (no corrections)"),
                {"review_id": review_id, "confirmed": True, "corrected_fields": changed, "note": body.note,
                 "idempotency_key": key, "approved_payload": payload},
            )
            now = utcnow()
            conn.execute(
                "INSERT INTO actions (request_id, review_id, action_type, idempotency_key, payload_json, status,"
                " attempts, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (request_id, review_id, "crm.create_task", key, dumps(payload), "pending", 0, now, now),
            )
        return await self._execute_action(request_id, from_status="approved")

    async def reject(self, request_id: str, body: RejectBody) -> RequestDetail:
        with self.db.connect() as conn:
            req = conn.execute("SELECT status FROM requests WHERE id = ?", (request_id,)).fetchone()
            if not req:
                raise WorkflowError(404, f"Request {request_id} not found")
            if not _transition(conn, request_id, REJECTABLE, "rejected"):
                raise WorkflowError(409, f"Request is '{req['status']}' and cannot be rejected")
            ext = conn.execute(
                "SELECT id FROM extractions WHERE request_id = ? ORDER BY id DESC LIMIT 1", (request_id,)
            ).fetchone()
            conn.execute(
                "INSERT INTO reviews (request_id, extraction_id, decision, final_data_json, corrected_fields_json,"
                " note, created_at) VALUES (?,?,?,?,?,?,?)",
                (request_id, ext["id"] if ext else None, "rejected", None, "[]", body.reason, utcnow()),
            )
            audit.record(conn, request_id, "review.rejected", "user", f"Human rejected: {body.reason}",
                         {"reason": body.reason})
            return self._detail(conn, request_id)

    async def retry_action(self, request_id: str) -> RequestDetail:
        with self.db.connect() as conn:
            req = conn.execute("SELECT status FROM requests WHERE id = ?", (request_id,)).fetchone()
            if not req:
                raise WorkflowError(404, f"Request {request_id} not found")
            if req["status"] != "action_failed":
                raise WorkflowError(409, f"Request is '{req['status']}'; only failed actions can be retried")
            # Claim the failed action (failed -> pending). The request itself stays 'action_failed'
            # until the CRM answers (AGENTS.md: action_failed -> completed | action_failed), and a
            # concurrent second retry finds nothing left to claim.
            cur = conn.execute(
                "UPDATE actions SET status = 'pending', updated_at = ? WHERE id = ("
                " SELECT id FROM actions WHERE request_id = ? ORDER BY id DESC LIMIT 1) AND status = 'failed'",
                (utcnow(), request_id),
            )
            if cur.rowcount != 1:
                raise WorkflowError(409, "A retry of this CRM action is already in progress")
            audit.record(conn, request_id, "action.retry_requested", "user", "Human requested retry of CRM action")
        return await self._execute_action(request_id, from_status="action_failed")

    # ---------- external action ----------

    async def _execute_action(self, request_id: str, from_status: str) -> RequestDetail:
        """Call the CRM for the request's latest (pending) action and record the outcome.

        `from_status` is the request status during the call: 'approved' for the first attempt,
        'action_failed' for a retry.
        """
        with self.db.connect() as conn:
            a = conn.execute(
                "SELECT * FROM actions WHERE request_id = ? ORDER BY id DESC LIMIT 1", (request_id,)
            ).fetchone()
            conn.execute("UPDATE actions SET attempts = attempts + 1, updated_at = ? WHERE id = ?", (utcnow(), a["id"]))
            payload, key, action_id = loads(a["payload_json"]), a["idempotency_key"], a["id"]
            attempt = a["attempts"] + 1

        error: str | None = None
        status_code: int | None = None
        task: dict[str, Any] = {}
        try:
            task = await self.crm.create_task(payload, key)
        except CRMError as exc:
            error, status_code = str(exc), exc.status_code
        except Exception as exc:  # noqa: BLE001 - a bug or odd response must never leave the request stuck
            log.exception("Unexpected error during CRM call for %s", request_id)
            error = f"Unexpected error during CRM call ({exc.__class__.__name__})"

        with self.db.connect() as conn:
            if error is not None:
                conn.execute(
                    "UPDATE actions SET status = 'failed', last_error = ?, updated_at = ? WHERE id = ?",
                    (error, utcnow(), action_id),
                )
                _transition(conn, request_id, (from_status,), "action_failed")
                audit.record(conn, request_id, "crm.call_failed", "crm", f"CRM task creation failed: {error}",
                             {"idempotency_key": key, "status_code": status_code, "attempt": attempt})
                return self._detail(conn, request_id)

            conn.execute(
                "UPDATE actions SET status = 'succeeded', external_id = ?, last_error = NULL, updated_at = ? WHERE id = ?",
                (task["id"], utcnow(), action_id),
            )
            _transition(conn, request_id, (from_status,), "completed")
            audit.record(conn, request_id, "crm.task_created", "crm",
                         f"Mock CRM task {task['id']} created ({payload['priority']} priority)",
                         {"task_id": task["id"], "idempotency_key": key, "crm_mode": self.crm.mode,
                          "attempt": attempt})
            return self._detail(conn, request_id)
