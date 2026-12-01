"""Pydantic models.

`ExtractionResult` is THE schema the LLM output must satisfy. Anything that fails validation is
rejected (and retried once) — it is never acted upon. Every field must be present (nullable
fields may be null, lists may be empty); strings are whitespace-stripped before length checks.

`ApprovedTaskData` is the stricter schema a human-approved record must satisfy before the
backend is allowed to call the CRM. It also carries the task `due_date`, which only a human
sets: the backend never infers a deadline from arbitrary extracted dates.
"""

from __future__ import annotations

import re
from datetime import date as _date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

RequestType = Literal[
    "support_issue",
    "sales_inquiry",
    "order_change",
    "billing",
    "scheduling",
    "complaint",
    "general_question",
    "other",
]
Urgency = Literal["low", "medium", "high", "critical"]
DateKind = Literal["deadline", "appointment", "other"]
RequestStatus = Literal[
    "new",
    "extracting",
    "needs_review",
    "extraction_failed",
    "approved",
    "completed",
    "action_failed",
    "rejected",
]

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _blank_to_none(value: Any) -> Any:
    if isinstance(value, str):
        value = value.strip()
        if value == "" or value.lower() in {"null", "none", "n/a", "unknown"}:
            return None
    return value


def check_calendar_date(v: str | None) -> str | None:
    """Accept only real calendar dates in YYYY-MM-DD form (rejects e.g. 2026-02-31)."""
    if v is None:
        return None
    if not _ISO_DATE_RE.match(v):
        raise ValueError("date must be YYYY-MM-DD or null")
    try:
        _date.fromisoformat(v)
    except ValueError:
        raise ValueError(f"{v} is not a real calendar date") from None
    return v


class KeyDate(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    label: str = Field(min_length=1, max_length=120, description="What the date refers to")
    date: str | None = Field(description="ISO date YYYY-MM-DD if it can be resolved, else null")
    kind: DateKind = Field(
        description="deadline = customer needs something done/delivered/answered by this date; "
        "appointment = a scheduled visit, meeting or event; other = reference dates such as when "
        "an issue started, an invoice date or a past event"
    )
    original_text: str = Field(max_length=200, description="The date as written in the message")

    _norm = field_validator("date", mode="before")(_blank_to_none)

    @field_validator("date")
    @classmethod
    def _iso(cls, v: str | None) -> str | None:
        return check_calendar_date(v)


class ExtractionResult(BaseModel):
    """Structured information extracted from one incoming business request.

    Extra keys are ignored (dropped, never stored or acted on); every declared key is required.
    """

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    customer_name: str | None = Field(max_length=120)
    customer_company: str | None = Field(max_length=160)
    customer_email: str | None = Field(max_length=200)
    request_type: RequestType
    urgency: Urgency
    summary: str = Field(min_length=1, max_length=500)
    key_dates: list[KeyDate] = Field(max_length=10)
    required_actions: list[str] = Field(max_length=10)
    missing_details: list[str] = Field(max_length=10)
    confidence: float = Field(ge=0.0, le=1.0)

    _norm = field_validator("customer_name", "customer_company", "customer_email", mode="before")(
        _blank_to_none
    )

    @field_validator("customer_email")
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        if v is not None and not _EMAIL_RE.match(v):
            raise ValueError("customer_email is not a valid email address")
        return v

    @field_validator("required_actions", "missing_details")
    @classmethod
    def _clean_list(cls, v: list[str]) -> list[str]:
        cleaned = [s.strip() for s in v if isinstance(s, str) and s.strip()]
        for s in cleaned:
            if len(s) > 300:
                raise ValueError("list items must be at most 300 characters")
        return cleaned


class ApprovedTaskData(ExtractionResult):
    """Human-approved data. Stricter: fields needed to open a CRM task are mandatory, and
    unknown keys are refused rather than ignored."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    customer_name: str = Field(min_length=1, max_length=120)  # type: ignore[assignment]
    summary: str = Field(min_length=3, max_length=500)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    due_date: str | None = Field(
        description="Task due date chosen by the reviewer (YYYY-MM-DD) or null for no due date"
    )

    _due_norm = field_validator("due_date", mode="before")(_blank_to_none)

    @field_validator("due_date")
    @classmethod
    def _due_iso(cls, v: str | None) -> str | None:
        return check_calendar_date(v)


def suggest_due_date(key_dates: list[KeyDate]) -> str | None:
    """Earliest resolved date the AI classified as a *deadline*; never other kinds of dates.

    Only a suggestion for the review form — the reviewer decides the actual due date.
    """
    deadlines = sorted(k.date for k in key_dates if k.kind == "deadline" and k.date)
    return deadlines[0] if deadlines else None


# ---------- API I/O models ----------


class RequestSummary(BaseModel):
    id: str
    source: str
    channel: str
    sender_name: str | None
    sender_email: str | None
    subject: str
    received_at: str
    status: RequestStatus
    # Classification: the human-approved values once a review is approved, else the latest
    # valid AI extraction, else null. `classification_source` says which.
    urgency: Urgency | None = None
    request_type: RequestType | None = None
    classification_source: Literal["human", "ai"] | None = None


class ExtractionOut(BaseModel):
    id: int
    engine: str
    valid: bool
    data: ExtractionResult | None
    suggested_due_date: str | None = None
    raw_output: str | None
    errors: list[str]
    attempts: int
    duration_ms: int
    created_at: str


class ReviewOut(BaseModel):
    id: int
    decision: Literal["approved", "rejected"]
    final_data: dict[str, Any] | None
    corrected_fields: list[str]
    note: str | None
    created_at: str


class ActionOut(BaseModel):
    id: int
    action_type: str
    idempotency_key: str
    payload: dict[str, Any]
    status: Literal["pending", "succeeded", "failed"]
    attempts: int
    external_id: str | None
    last_error: str | None
    updated_at: str


class RequestDetail(RequestSummary):
    body: str
    extraction: ExtractionOut | None
    review: ReviewOut | None
    action: ActionOut | None


class AuditEventOut(BaseModel):
    id: int
    request_id: str | None
    event_type: str
    actor: str
    summary: str
    details: dict[str, Any]
    created_at: str


class ApproveBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data: ApprovedTaskData
    # StrictBool: only a JSON `true` counts as approval ("true", 1, "yes" are refused with 422).
    confirm: StrictBool = Field(default=False, description="Must be true: explicit human approval of the CRM action")
    note: str | None = Field(default=None, max_length=1000)

    _note = field_validator("note", mode="before")(_blank_to_none)


class PreviewBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data: ApprovedTaskData


class TaskPreviewOut(BaseModel):
    payload: dict[str, Any]
    corrected_fields: list[str]
    crm_mode: str


class RejectBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    reason: str = Field(min_length=3, max_length=1000)
