"""Regression tests for Priority 2 reliability fixes:
recovery of interrupted work, reset coordination, side-effect-free approval preview,
and explicit approval recorded in the audit log.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.conftest import VALID_EXTRACTION, FakeLLM, valid_json

RID = "REQ-1001"


def approve_body(**data_overrides: Any) -> dict[str, Any]:
    return {"data": {**VALID_EXTRACTION, "due_date": "2026-12-04", **data_overrides}, "confirm": True}


def restart(tmp_path: Path, responses: list[Any] | None = None) -> TestClient:
    """A new app instance on the same database = a backend restart."""
    return TestClient(create_app(Settings(db_path=tmp_path / "test.db"), llm=FakeLLM(responses or [])))


def audit(client: TestClient, rid: str = RID) -> list[dict[str, Any]]:
    return client.get("/api/audit", params={"request_id": rid}).json()


def sql(client: TestClient, query: str, *params: Any) -> None:
    with client.app.state.workflow.db.connect() as conn:
        conn.execute(query, params)


# ---------- recovery of interrupted work ----------

def test_interrupted_extraction_is_recovered_on_restart(make_client, tmp_path):
    client, _ = make_client()
    sql(client, "UPDATE requests SET status = 'extracting' WHERE id = ?", RID)  # process died mid-call

    client = restart(tmp_path, [valid_json()])
    body = client.get(f"/api/requests/{RID}").json()
    assert body["status"] == "extraction_failed"
    assert body["extraction"]["valid"] is False and "Interrupted" in body["extraction"]["errors"][0]
    assert audit(client)[0]["event_type"] == "extraction.interrupted"
    # ...and the normal retry path works afterwards.
    assert client.post(f"/api/requests/{RID}/extract").json()["status"] == "needs_review"


def test_interrupted_first_crm_call_is_recovered_and_retry_is_safe(make_client, tmp_path):
    client, _ = make_client([valid_json()])
    client.post(f"/api/requests/{RID}/extract")
    client.post(f"/api/requests/{RID}/approve", json=approve_body())
    assert len(client.get("/mock-crm/api/v1/tasks").json()) == 1
    # Simulate: CRM created the task, but the process died before recording the result.
    sql(client, "UPDATE requests SET status = 'approved' WHERE id = ?", RID)
    sql(client, "UPDATE actions SET status = 'pending', external_id = NULL WHERE request_id = ?", RID)

    client = restart(tmp_path)
    body = client.get(f"/api/requests/{RID}").json()
    assert body["status"] == "action_failed"
    assert body["action"]["status"] == "failed" and "Interrupted" in body["action"]["last_error"]
    assert audit(client)[0]["event_type"] == "crm.call_interrupted"

    body = client.post(f"/api/requests/{RID}/retry-action").json()
    assert body["status"] == "completed"
    tasks = client.get("/mock-crm/api/v1/tasks").json()
    assert len(tasks) == 1 and body["action"]["external_id"] == tasks[0]["id"]  # no duplicate


def test_interrupted_retry_is_recovered(make_client, tmp_path):
    client, _ = make_client([valid_json()])
    client.post(f"/api/requests/{RID}/extract")
    client.put("/mock-crm/api/v1/_simulate", json={"outage": True})
    client.post(f"/api/requests/{RID}/approve", json=approve_body())
    sql(client, "UPDATE actions SET status = 'pending' WHERE request_id = ?", RID)  # died during retry

    client = restart(tmp_path)
    body = client.get(f"/api/requests/{RID}").json()
    assert body["status"] == "action_failed" and body["action"]["status"] == "failed"
    assert client.post(f"/api/requests/{RID}/retry-action").json()["status"] == "completed"


def test_recovery_leaves_healthy_requests_alone(make_client, tmp_path):
    client, _ = make_client([valid_json()])
    client.post(f"/api/requests/{RID}/extract")
    client.post(f"/api/requests/{RID}/approve", json=approve_body())
    before = {r["id"]: r["status"] for r in client.get("/api/requests").json()}

    client = restart(tmp_path)
    assert {r["id"]: r["status"] for r in client.get("/api/requests").json()} == before
    assert not [e for e in client.get("/api/audit").json() if "interrupted" in e["event_type"]]


# ---------- reset coordination ----------

def test_reset_is_refused_while_work_is_in_progress(make_client):
    client, _ = make_client()
    sql(client, "UPDATE requests SET status = 'extracting' WHERE id = ?", RID)
    r = client.post("/api/demo/reset")
    assert r.status_code == 409 and RID in r.json()["detail"]
    assert client.get(f"/api/requests/{RID}").json()["status"] == "extracting"


def test_extraction_result_is_discarded_if_request_changed_meanwhile(make_client):
    """A result arriving after the request left 'extracting' must not be attached to it."""

    class ResetDuringCall(FakeLLM):
        async def complete_json(self, messages, schema):  # noqa: ANN001
            sql(client, "UPDATE requests SET status = 'extraction_failed' WHERE id = ?", RID)
            return valid_json()

    client, _ = make_client()
    client.app.state.workflow.llm = ResetDuringCall([])
    body = client.post(f"/api/requests/{RID}/extract").json()
    assert body["status"] == "extraction_failed" and body["extraction"] is None
    assert "extraction.succeeded" not in [e["event_type"] for e in audit(client)]


# ---------- approval preview ----------

def test_preview_returns_exact_payload_without_side_effects(make_client):
    client, _ = make_client([valid_json()])
    client.post(f"/api/requests/{RID}/extract")
    events_before = len(audit(client))

    r = client.post(f"/api/requests/{RID}/preview-task", json={"data": approve_body(urgency="high")["data"]})
    assert r.status_code == 200
    preview = r.json()
    assert preview["corrected_fields"] == ["urgency"]
    assert preview["payload"]["priority"] == "high" and preview["payload"]["due_date"] == "2026-12-04"
    assert "Still missing from customer:\n- Printer models" in preview["payload"]["description"]

    assert client.get(f"/api/requests/{RID}").json()["status"] == "needs_review"
    assert len(audit(client)) == events_before
    assert client.get("/mock-crm/api/v1/tasks").json() == []

    approved = client.post(f"/api/requests/{RID}/approve", json=approve_body(urgency="high")).json()
    assert approved["action"]["payload"] == preview["payload"]  # preview == what was sent


def test_preview_validates_and_checks_state(make_client):
    client, _ = make_client([valid_json()])
    data = approve_body()["data"]
    assert client.post(f"/api/requests/{RID}/preview-task", json={"data": data}).status_code == 409  # not extracted
    client.post(f"/api/requests/{RID}/extract")
    bad = {**data, "due_date": "2026-02-30"}
    assert client.post(f"/api/requests/{RID}/preview-task", json={"data": bad}).status_code == 422
    assert client.post("/api/requests/REQ-9999/preview-task", json={"data": data}).status_code == 404


# ---------- explicit approval in the audit log ----------

def test_approval_event_records_explicit_confirmation_and_payload(make_client):
    client, _ = make_client([valid_json()])
    client.post(f"/api/requests/{RID}/extract")
    body = client.post(f"/api/requests/{RID}/approve", json={**approve_body(), "note": "Checked"}).json()
    event = next(e for e in audit(client) if e["event_type"] == "review.approved")
    assert event["actor"] == "user"
    assert event["details"]["confirmed"] is True
    assert event["details"]["note"] == "Checked"
    assert event["details"]["idempotency_key"] == body["action"]["idempotency_key"]
    assert event["details"]["approved_payload"] == body["action"]["payload"]
    assert "explicitly confirmed" in event["summary"]
