"""API-level tests for the full vertical slice:
sample request → AI extraction → human review → mock CRM action → audit log.
"""

from __future__ import annotations

from app.services.crm_client import CRMClient
from app.services.llm import LLMError
from tests.conftest import VALID_EXTRACTION, valid_json

RID = "REQ-1001"


def approve_body(**data_overrides):
    data = {**VALID_EXTRACTION, "due_date": "2026-12-04", **data_overrides}
    return {"data": data, "confirm": True, "note": "Looks right"}


def audit_types(client, rid=RID):
    return [e["event_type"] for e in client.get("/api/audit", params={"request_id": rid}).json()]


def crm_tasks(client):
    return client.get("/mock-crm/api/v1/tasks").json()


def set_outage(client, on: bool):
    assert client.put("/mock-crm/api/v1/_simulate", json={"outage": on}).status_code == 200


# ---------- seed / read ----------

def test_sample_requests_are_seeded(make_client):
    client, _ = make_client()
    items = client.get("/api/requests").json()
    assert len(items) == 18
    assert all(i["status"] == "new" and i["source"] == "sample" for i in items)
    assert {i["id"] for i in items} >= {"REQ-1001", "REQ-1018"}


def test_request_detail_and_404(make_client):
    client, _ = make_client()
    detail = client.get(f"/api/requests/{RID}").json()
    assert "printers" in detail["body"] and detail["extraction"] is None
    assert client.get("/api/requests/REQ-9999").status_code == 404


def test_health_labels_real_vs_simulated(make_client):
    client, _ = make_client()
    h = client.get("/api/health").json()
    assert h["demo_mode"] is True
    assert h["crm"]["simulated"] is True and h["crm"]["outage"] is False
    assert h["ai"]["engine"] == "fake:test-model"


# ---------- extraction ----------

def test_extraction_success_moves_to_review(make_client):
    client, llm = make_client([valid_json()])
    r = client.post(f"/api/requests/{RID}/extract")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "needs_review"
    assert body["extraction"]["valid"] is True and body["extraction"]["attempts"] == 1
    assert body["extraction"]["data"]["urgency"] == "critical"
    assert body["urgency"] == "critical"
    assert audit_types(client)[:2] == ["extraction.succeeded", "extraction.started"]
    assert len(llm.calls) == 1


def test_invalid_output_is_retried_once_with_errors_fed_back(make_client):
    client, llm = make_client(["not json at all", valid_json()])
    body = client.post(f"/api/requests/{RID}/extract").json()
    assert body["status"] == "needs_review"
    assert body["extraction"]["attempts"] == 2
    repair_turn = llm.calls[1][-1]["content"]
    assert "failed validation" in repair_turn


def test_invalid_output_twice_fails_safely(make_client):
    client, _ = make_client([valid_json(urgency="whenever"), "{broken"])
    body = client.post(f"/api/requests/{RID}/extract").json()
    assert body["status"] == "extraction_failed"
    ext = body["extraction"]
    assert ext["valid"] is False and ext["data"] is None and ext["errors"]
    assert ext["raw_output"] == "{broken"
    assert "extraction.failed" in audit_types(client)
    assert crm_tasks(client) == []
    # failed requests cannot be approved...
    assert client.post(f"/api/requests/{RID}/approve", json=approve_body()).status_code == 409


def test_failed_extraction_can_be_retried(make_client):
    client, _ = make_client(["x", "y", valid_json()])
    assert client.post(f"/api/requests/{RID}/extract").json()["status"] == "extraction_failed"
    assert client.post(f"/api/requests/{RID}/extract").json()["status"] == "needs_review"


def test_llm_unavailable_is_reported_and_retryable(make_client):
    client, _ = make_client([LLMError("Could not reach Ollama at http://localhost:11434")])
    body = client.post(f"/api/requests/{RID}/extract").json()
    assert body["status"] == "extraction_failed"
    assert body["extraction"]["attempts"] == 1
    assert "Could not reach Ollama" in body["extraction"]["errors"][0]
    events = client.get("/api/audit", params={"request_id": RID}).json()
    assert events[0]["summary"].startswith("AI engine unavailable")


# ---------- approval gate ----------

def _ready(make_client, **kw):
    client, llm = make_client([valid_json()], **kw)
    client.post(f"/api/requests/{RID}/extract")
    return client, llm


def test_approve_requires_explicit_confirmation(make_client):
    client, _ = _ready(make_client)
    r = client.post(f"/api/requests/{RID}/approve", json={**approve_body(), "confirm": False})
    assert r.status_code == 400 and "confirm" in r.json()["detail"]
    assert client.get(f"/api/requests/{RID}").json()["status"] == "needs_review"
    assert crm_tasks(client) == []


def test_approve_with_missing_required_data_is_refused(make_client):
    client, _ = _ready(make_client)
    r = client.post(f"/api/requests/{RID}/approve", json=approve_body(customer_name=None))
    assert r.status_code == 422
    assert client.get(f"/api/requests/{RID}").json()["status"] == "needs_review"
    assert crm_tasks(client) == []


def test_approve_creates_exactly_one_crm_task_and_records_corrections(make_client):
    client, _ = _ready(make_client)
    r = client.post(
        f"/api/requests/{RID}/approve",
        json=approve_body(urgency="high", required_actions=["Dispatch technician on site"]),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "completed"
    assert body["action"]["status"] == "succeeded" and body["action"]["external_id"] == "TCK-5001"
    assert body["action"]["idempotency_key"].startswith("wp-REQ-1001-review-")
    assert set(body["review"]["corrected_fields"]) == {"urgency", "required_actions"}

    tasks = crm_tasks(client)
    assert len(tasks) == 1
    t = tasks[0]
    assert t["priority"] == "high" and t["category"] == "support_issue"
    assert t["customer_name"] == "Dana Whitfield" and t["external_ref"] == RID
    assert t["checklist"] == ["Dispatch technician on site"]
    assert t["due_date"] == "2026-12-04"  # the reviewer's due date, not the earliest date
    assert "Printer models" in t["description"]

    types = audit_types(client)
    assert types[:2] == ["crm.task_created", "review.approved"]


def test_double_approval_is_refused(make_client):
    client, _ = _ready(make_client)
    assert client.post(f"/api/requests/{RID}/approve", json=approve_body()).status_code == 200
    assert client.post(f"/api/requests/{RID}/approve", json=approve_body()).status_code == 409
    assert len(crm_tasks(client)) == 1


def test_cannot_approve_before_extraction(make_client):
    client, _ = make_client()
    assert client.post(f"/api/requests/{RID}/approve", json=approve_body()).status_code == 409


# ---------- CRM failures ----------

def test_crm_outage_then_retry_without_duplicates(make_client):
    client, _ = _ready(make_client)
    set_outage(client, True)
    body = client.post(f"/api/requests/{RID}/approve", json=approve_body()).json()
    assert body["status"] == "action_failed"
    assert body["action"]["status"] == "failed" and "503" in body["action"]["last_error"]
    assert "crm.call_failed" in audit_types(client)
    key = body["action"]["idempotency_key"]

    # retry while still down → still failed, still no task
    body = client.post(f"/api/requests/{RID}/retry-action").json()
    assert body["status"] == "action_failed" and body["action"]["attempts"] == 2

    set_outage(client, False)
    body = client.post(f"/api/requests/{RID}/retry-action").json()
    assert body["status"] == "completed"
    assert body["action"]["attempts"] == 3 and body["action"]["idempotency_key"] == key
    assert len(crm_tasks(client)) == 1


def test_crm_unreachable_fails_safely(make_client):
    dead = CRMClient("http://127.0.0.1:9", timeout_seconds=2)
    client, _ = _ready(make_client, crm_client=dead)
    body = client.post(f"/api/requests/{RID}/approve", json=approve_body()).json()
    assert body["status"] == "action_failed"
    # Windows tends to time out on a closed port; Linux refuses the connection. Both are handled.
    err = body["action"]["last_error"]
    assert "Could not reach CRM" in err or "did not respond" in err


def test_retry_only_allowed_for_failed_actions(make_client):
    client, _ = _ready(make_client)
    assert client.post(f"/api/requests/{RID}/retry-action").status_code == 409


def test_mock_crm_idempotency_key_replay_returns_same_task(make_client):
    client, _ = make_client()
    payload = {"title": "t", "description": "d", "customer_name": "c", "category": "other", "priority": "low"}
    h = {"Idempotency-Key": "test-key-123"}
    first = client.post("/mock-crm/api/v1/tasks", json=payload, headers=h)
    second = client.post("/mock-crm/api/v1/tasks", json=payload, headers=h)
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["id"] == second.json()["id"]
    assert len(crm_tasks(client)) == 1
    assert client.post("/mock-crm/api/v1/tasks", json=payload).status_code == 422  # key required


# ---------- rejection / demo reset ----------

def test_reject_records_reason_and_calls_nothing(make_client):
    client, _ = _ready(make_client)
    assert client.post(f"/api/requests/{RID}/reject", json={"reason": ""}).status_code == 422
    body = client.post(f"/api/requests/{RID}/reject", json={"reason": "Spam / not a customer"}).json()
    assert body["status"] == "rejected"
    assert body["review"]["decision"] == "rejected" and body["review"]["note"] == "Spam / not a customer"
    assert body["action"] is None and crm_tasks(client) == []
    assert audit_types(client)[0] == "review.rejected"
    assert client.post(f"/api/requests/{RID}/approve", json=approve_body()).status_code == 409


def test_demo_reset_restores_clean_state(make_client):
    client, _ = _ready(make_client)
    client.post(f"/api/requests/{RID}/approve", json=approve_body())
    assert client.post("/api/demo/reset").json() == {"reset": True, "sample_requests": 18}
    assert crm_tasks(client) == []
    assert all(i["status"] == "new" for i in client.get("/api/requests").json())
    assert [e["event_type"] for e in client.get("/api/audit").json()] == ["demo.reset", "demo.seeded"]
