"""Regression tests for the 2026-11-30 audit findings (Priority 1 correctness fixes).

1. Human-corrected classification is authoritative everywhere.
2. Due dates come only from the reviewer; arbitrary extracted dates never become deadlines.
3. Strict validation: calendar dates, required keys, whitespace-only text, strict `confirm`.
4. Retry follows the AGENTS.md state machine (no action_failed -> approved).
5. Unexpected CRM responses become controlled `action_failed` errors.
"""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.schemas import ApprovedTaskData, KeyDate, suggest_due_date
from app.services.crm_client import CRMClient, CRMError
from app.services.extraction import parse_model_output
from app.services.workflow import TRANSITIONS
from tests.conftest import VALID_EXTRACTION, valid_json

RID = "REQ-1001"
AGENTS_MD = Path(__file__).resolve().parents[2] / "AGENTS.md"


def approve_body(**data_overrides: Any) -> dict[str, Any]:
    return {"data": {**VALID_EXTRACTION, "due_date": "2026-12-04", **data_overrides}, "confirm": True, "note": None}


def ready(make_client, **kw):
    client, llm = make_client([valid_json()], **kw)
    assert client.post(f"/api/requests/{RID}/extract").json()["status"] == "needs_review"
    return client, llm


def crm_tasks(client):
    return client.get("/mock-crm/api/v1/tasks").json()


def status_of(client, rid=RID):
    return client.get(f"/api/requests/{rid}").json()["status"]


# ---------- 1. human classification is authoritative ----------

def test_classification_comes_from_ai_until_a_human_approves(make_client):
    client, _ = ready(make_client)
    summary = next(r for r in client.get("/api/requests").json() if r["id"] == RID)
    assert (summary["urgency"], summary["request_type"], summary["classification_source"]) == (
        "critical", "support_issue", "ai")

    body = client.post(f"/api/requests/{RID}/approve", json=approve_body(urgency="high", request_type="billing")).json()
    assert (body["urgency"], body["request_type"], body["classification_source"]) == ("high", "billing", "human")
    summary = next(r for r in client.get("/api/requests").json() if r["id"] == RID)
    assert (summary["urgency"], summary["request_type"], summary["classification_source"]) == (
        "high", "billing", "human")
    task = crm_tasks(client)[0]
    assert (task["priority"], task["category"]) == ("high", "billing")
    # The AI's original suggestion is still preserved for the record.
    assert body["extraction"]["data"]["urgency"] == "critical"


def test_human_classification_also_shown_when_crm_action_failed(make_client):
    client, _ = ready(make_client)
    client.put("/mock-crm/api/v1/_simulate", json={"outage": True})
    body = client.post(f"/api/requests/{RID}/approve", json=approve_body(urgency="low")).json()
    assert body["status"] == "action_failed"
    assert (body["urgency"], body["classification_source"]) == ("low", "human")


def test_unextracted_request_has_no_classification(make_client):
    client, _ = make_client()
    summary = next(r for r in client.get("/api/requests").json() if r["id"] == RID)
    assert summary["urgency"] is None and summary["classification_source"] is None


# ---------- 2. due dates ----------

def test_suggested_due_date_uses_only_deadline_dates():
    dates = [
        KeyDate(label="Issue started", date="2026-11-01", kind="other", original_text="Nov 1"),
        KeyDate(label="Site visit", date="2026-11-10", kind="appointment", original_text="the 10th"),
        KeyDate(label="Needed by", date="2026-12-04", kind="deadline", original_text="Friday"),
        KeyDate(label="Hard stop", date="2026-12-20", kind="deadline", original_text="Dec 20"),
        KeyDate(label="Vague", date=None, kind="deadline", original_text="soon"),
    ]
    assert suggest_due_date(dates) == "2026-12-04"
    assert suggest_due_date([d for d in dates if d.kind != "deadline"]) is None


def test_extraction_exposes_deadline_suggestion_not_earliest_date(make_client):
    client, _ = ready(make_client)
    ext = client.get(f"/api/requests/{RID}").json()["extraction"]
    assert ext["suggested_due_date"] == "2026-12-04"  # not the earlier 'Issue started' date


def test_task_due_date_is_the_reviewers_choice(make_client):
    client, _ = ready(make_client)
    body = client.post(f"/api/requests/{RID}/approve", json=approve_body(due_date="2026-12-09")).json()
    assert crm_tasks(client)[0]["due_date"] == "2026-12-09"
    assert "due_date" in body["review"]["corrected_fields"]


def test_no_due_date_when_reviewer_leaves_it_empty_even_with_dated_entries(make_client):
    client, _ = ready(make_client)
    body = client.post(f"/api/requests/{RID}/approve", json=approve_body(due_date=None)).json()
    assert body["status"] == "completed"
    assert crm_tasks(client)[0]["due_date"] is None


def test_approval_requires_explicit_due_date_key(make_client):
    client, _ = ready(make_client)
    body = approve_body()
    del body["data"]["due_date"]
    assert client.post(f"/api/requests/{RID}/approve", json=body).status_code == 422
    assert crm_tasks(client) == []


# ---------- 3. validation ----------

@pytest.mark.parametrize("bad", ["2026-02-31", "2026-13-01", "2026-00-10", "2025-02-29"])
def test_impossible_calendar_dates_are_rejected_from_the_model(bad):
    kd = [{"label": "Delivery", "date": bad, "kind": "deadline", "original_text": "x"}]
    data, errors = parse_model_output(valid_json(key_dates=kd))
    assert data is None and any("key_dates.0.date" in e for e in errors)


def test_leap_day_is_accepted():
    kd = [{"label": "Delivery", "date": "2028-02-29", "kind": "deadline", "original_text": "x"}]
    data, errors = parse_model_output(valid_json(key_dates=kd))
    assert errors == [] and data is not None


@pytest.mark.parametrize(
    "missing", ["customer_name", "customer_company", "customer_email", "key_dates", "required_actions",
                "missing_details", "confidence", "summary"],
)
def test_model_output_missing_any_field_is_rejected(missing):
    obj = dict(VALID_EXTRACTION)
    del obj[missing]
    data, errors = parse_model_output(json.dumps(obj))
    assert data is None and any(missing in e for e in errors)


@pytest.mark.parametrize("missing", ["kind", "date", "original_text", "label"])
def test_key_date_missing_any_field_is_rejected(missing):
    kd = dict(VALID_EXTRACTION["key_dates"][0])
    del kd[missing]
    data, errors = parse_model_output(valid_json(key_dates=[kd]))
    assert data is None and errors


def test_whitespace_only_text_is_rejected():
    data, errors = parse_model_output(valid_json(summary="   "))
    assert data is None and any(e.startswith("summary") for e in errors)
    kd = [{"label": "  ", "date": None, "kind": "other", "original_text": ""}]
    data, errors = parse_model_output(valid_json(key_dates=kd))
    assert data is None and any("key_dates.0.label" in e for e in errors)


@pytest.mark.parametrize(
    "overrides",
    [{"summary": "   "}, {"summary": " a "}, {"customer_name": "   "}, {"customer_name": "unknown"},
     {"due_date": "2026-02-31"}, {"due_date": "next week"}, {"unexpected_field": "x"}],
)
def test_bad_approval_data_is_refused_without_side_effects(make_client, overrides):
    client, _ = ready(make_client)
    r = client.post(f"/api/requests/{RID}/approve", json=approve_body(**overrides))
    assert r.status_code == 422
    assert status_of(client) == "needs_review"
    assert crm_tasks(client) == []


def test_approved_strings_are_stripped():
    d = ApprovedTaskData.model_validate({**VALID_EXTRACTION, "due_date": " ", "summary": "  Fix printers  "})
    assert d.summary == "Fix printers" and d.due_date is None


@pytest.mark.parametrize("confirm", ["true", 1, "yes", "1", None])
def test_confirm_must_be_a_real_boolean_true(make_client, confirm):
    client, _ = ready(make_client)
    r = client.post(f"/api/requests/{RID}/approve", json={**approve_body(), "confirm": confirm})
    assert r.status_code == 422
    assert status_of(client) == "needs_review" and crm_tasks(client) == []


def test_missing_confirm_is_refused(make_client):
    client, _ = ready(make_client)
    body = approve_body()
    del body["confirm"]
    r = client.post(f"/api/requests/{RID}/approve", json=body)
    assert r.status_code == 400 and "confirm" in r.json()["detail"]
    assert crm_tasks(client) == []


def test_whitespace_only_rejection_reason_is_refused(make_client):
    client, _ = ready(make_client)
    assert client.post(f"/api/requests/{RID}/reject", json={"reason": "     "}).status_code == 422
    assert status_of(client) == "needs_review"


# ---------- 4. state machine ----------

def _agents_md_transitions() -> set[tuple[str, str]]:
    """Parse the status machine bullet in AGENTS.md section 4 into (from, to) pairs."""
    text = AGENTS_MD.read_text(encoding="utf-8")
    section = text.split("Request status machine", 1)[1].split("- Every state change", 1)[0]
    pairs: set[tuple[str, str]] = set()
    for chain in re.findall(r"`([^`]+)`", section):
        steps = [[s.strip() for s in step.split("|")] for step in chain.split("→")]
        for left, right in zip(steps, steps[1:]):
            pairs |= {(a, b) for a in left for b in right}
    return pairs


def test_code_state_machine_matches_agents_md():
    code = {(a, b) for a, targets in TRANSITIONS.items() for b in targets}
    assert code == _agents_md_transitions()
    assert ("action_failed", "approved") not in code


def test_illegal_transition_is_refused_by_the_engine(make_client):
    from app.services.workflow import _transition

    client, _ = make_client()
    with client.app.state.workflow.db.connect() as conn, pytest.raises(RuntimeError):
        _transition(conn, RID, ("action_failed",), "approved")


class RecordingCRM:
    """CRM double that records the request status visible while the CRM call is in flight."""

    mode = "mock-in-process"

    def __init__(self, workflow_getter, fail_times: int):
        self.get_wf = workflow_getter
        self.fail_times = fail_times
        self.seen_status: list[str] = []
        self.keys: list[str] = []

    async def create_task(self, payload, idempotency_key):  # noqa: ANN001
        self.seen_status.append(self.get_wf().get_request(RID).status)
        self.keys.append(idempotency_key)
        if self.fail_times > 0:
            self.fail_times -= 1
            raise CRMError("CRM returned HTTP 503 (error): down", 503)
        return {"id": "TCK-9001"}


def test_retry_goes_action_failed_to_completed_without_reentering_approved(make_client):
    holder: dict[str, Any] = {}
    crm = RecordingCRM(lambda: holder["wf"], fail_times=2)
    client, _ = make_client([valid_json()], crm_client=crm)  # type: ignore[arg-type]
    holder["wf"] = client.app.state.workflow
    client.post(f"/api/requests/{RID}/extract")

    assert client.post(f"/api/requests/{RID}/approve", json=approve_body()).json()["status"] == "action_failed"
    assert client.post(f"/api/requests/{RID}/retry-action").json()["status"] == "action_failed"
    body = client.post(f"/api/requests/{RID}/retry-action").json()
    assert body["status"] == "completed" and body["action"]["attempts"] == 3
    # First attempt runs while 'approved'; retries run while still 'action_failed'.
    assert crm.seen_status == ["approved", "action_failed", "action_failed"]
    assert len(set(crm.keys)) == 1


def test_concurrent_retry_is_refused(make_client):
    client, _ = ready(make_client)
    client.put("/mock-crm/api/v1/_simulate", json={"outage": True})
    client.post(f"/api/requests/{RID}/approve", json=approve_body())
    # Simulate a retry that has already claimed the action and is waiting on the CRM.
    with client.app.state.workflow.db.connect() as conn:
        conn.execute("UPDATE actions SET status = 'pending' WHERE request_id = ?", (RID,))
    r = client.post(f"/api/requests/{RID}/retry-action")
    assert r.status_code == 409 and "already in progress" in r.json()["detail"]


# ---------- 5. unexpected CRM responses ----------

def _crm(handler) -> CRMClient:
    return CRMClient("http://crm.test", transport=httpx.MockTransport(handler), timeout_seconds=2)


@pytest.mark.parametrize(
    ("status", "content", "expected"),
    [
        (500, b"[1, 2]", "HTTP 500"),
        (502, b"<html>Bad gateway</html>", "HTTP 502"),
        (503, b"", "HTTP 503"),
        (422, b'{"detail": [{"msg": "bad"}]}', "HTTP 422"),
        (202, b'{"id": "TCK-1"}', "HTTP 202 (unexpected status)"),
        (201, b"not json", "body is not JSON"),
        (201, b"[]", "not a JSON object"),
        (201, b"{}", "without a valid task id"),
        (201, b'{"id": 123}', "without a valid task id"),
        (201, b'{"id": ""}', "without a valid task id"),
        (201, b'{"id": "has space"}', "without a valid task id"),
        (200, b"null", "not a JSON object"),
    ],
)
def test_unexpected_crm_responses_raise_controlled_errors(status, content, expected):
    client = _crm(lambda req: httpx.Response(status, content=content))
    with pytest.raises(CRMError) as exc:
        asyncio.run(client.create_task({"title": "t"}, "key-12345678"))
    assert expected in str(exc.value)


@pytest.mark.parametrize(
    ("status", "content"), [(500, b"[1, 2]"), (201, b'{"id": 5}'), (201, b"[]"), (204, b"")]
)
def test_unexpected_crm_response_leaves_request_in_action_failed(make_client, status, content):
    crm = _crm(lambda req: httpx.Response(status, content=content))
    client, _ = ready(make_client, crm_client=crm)
    r = client.post(f"/api/requests/{RID}/approve", json=approve_body())
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "action_failed"
    assert body["action"]["status"] == "failed" and body["action"]["last_error"]


def test_unexpected_exception_in_crm_client_is_contained(make_client):
    class Exploding:
        mode = "http"

        async def create_task(self, payload, key):  # noqa: ANN001
            raise AttributeError("'list' object has no attribute 'get'")

    client, _ = ready(make_client, crm_client=Exploding())  # type: ignore[arg-type]
    body = client.post(f"/api/requests/{RID}/approve", json=approve_body()).json()
    assert body["status"] == "action_failed"
    assert body["action"]["last_error"] == "Unexpected error during CRM call (AttributeError)"


def test_timeout_after_remote_create_is_retried_without_duplicate(make_client, tmp_path):
    """The CRM creates the task but the response is lost; the retry must not create a second one."""

    class LoseFirstResponse(httpx.AsyncBaseTransport):
        def __init__(self) -> None:
            self.inner: httpx.AsyncBaseTransport | None = None
            self.calls = 0

        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            assert self.inner is not None
            self.calls += 1
            response = await self.inner.handle_async_request(request)
            if self.calls == 1:
                await response.aread()
                raise httpx.ReadTimeout("response lost", request=request)
            return response

    transport = LoseFirstResponse()
    crm = CRMClient("http://mock-crm.internal", transport=transport, timeout_seconds=2)
    client, _ = ready(make_client, crm_client=crm)
    transport.inner = httpx.ASGITransport(app=client.app.state.mock_crm)

    body = client.post(f"/api/requests/{RID}/approve", json=approve_body()).json()
    assert body["status"] == "action_failed" and "did not respond" in body["action"]["last_error"]
    assert len(crm_tasks(client)) == 1  # the CRM did create it

    body = client.post(f"/api/requests/{RID}/retry-action").json()
    assert body["status"] == "completed"
    tasks = crm_tasks(client)
    assert len(tasks) == 1 and body["action"]["external_id"] == tasks[0]["id"]
