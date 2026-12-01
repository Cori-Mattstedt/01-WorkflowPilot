"""Prompting, parsing and validation of LLM extraction output.

Flow: build prompt → call model → parse JSON → validate with `ExtractionResult`.
If parsing/validation fails, retry ONCE, feeding the errors back to the model.
If it still fails (or the model is unreachable) return an invalid outcome — never a guess.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Mapping

from pydantic import ValidationError

from ..schemas import ExtractionResult
from .llm import LLMClient, LLMError, Message

MAX_ATTEMPTS = 2

SYSTEM_PROMPT = """You are the intake assistant for 19-AI-89, a managed IT and office-equipment \
services company. Extract structured data from ONE incoming customer message.

Rules:
- Use only information stated in the message or its metadata. Never invent names, companies, \
emails, order numbers or dates.
- customer_name: the person who wrote the message — take it from the signature or the sender \
name in the metadata. null only if no person's name appears anywhere.
- customer_company: the customer's organisation (signature, sender name, or email domain wording). \
null if not stated.
- customer_email: the sender email address from the metadata unless the message gives a different \
contact address.
- request_type: one of support_issue, sales_inquiry, order_change, billing, scheduling, \
complaint, general_question, other.
- urgency: critical = operations stopped or risk of damage/data loss right now; high = significant \
business impact or a deadline within 3 days; medium = normal request with a deadline or follow-up \
needed; low = informational, no deadline.
- summary: one or two sentences describing what the customer needs.
- key_dates: deadlines, requested dates and event dates written in the message BODY (not the \
received timestamp). label = a short description of what that specific date is for. Resolve \
"date" to YYYY-MM-DD using the received date as the reference; if no specific day is given \
(e.g. "last week", "soon", "in January"), set "date" to null. Keep the wording in "original_text". \
label: a few words based on THIS message saying what that specific date is for; never just a \
field name such as "deadline", "appointment" or "original_text". \
kind: "deadline" only when the customer needs 19-AI-89 to deliver, fix, quote or answer something BY \
that date; "appointment" for a visit, call or install slot with 19-AI-89; "other" for everything \
else, including the customer's own internal meetings, when a problem started, invoice or order dates \
and past events. Empty list if none.
- required_actions: up to 5 concrete next steps for 19-AI-89 staff, written as short imperatives.
- missing_details: information staff would need to complete the request that is NOT in the message \
(e.g. order number, which device, contact phone, names). Empty list if nothing is missing.
- confidence: 0 to 1. Use below 0.6 when the message is vague, forwarded, or missing key facts; \
reserve above 0.9 for clear, complete messages.

Respond with a single JSON object only, containing every field."""


@dataclass
class ExtractionOutcome:
    engine: str
    valid: bool
    data: ExtractionResult | None
    raw_output: str | None
    errors: list[str] = field(default_factory=list)
    attempts: int = 0
    duration_ms: int = 0
    llm_unavailable: bool = False


def build_user_prompt(request: Mapping[str, Any]) -> str:
    return (
        "Message metadata:\n"
        f"- Received at: {request['received_at']}\n"
        f"- Channel: {request['channel']}\n"
        f"- Sender name: {request['sender_name'] or '(not provided)'}\n"
        f"- Sender email: {request['sender_email'] or '(not provided)'}\n"
        f"- Subject: {request['subject']}\n\n"
        "Message body:\n<<<\n"
        f"{request['body']}\n"
        ">>>"
    )


_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def parse_model_output(raw: str) -> tuple[ExtractionResult | None, list[str]]:
    """Parse raw model text into a validated ExtractionResult, or return readable errors."""
    text = (raw or "").strip()
    if not text:
        return None, ["Model returned an empty response"]
    text = _FENCE_RE.sub("", text).strip()
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        # Tolerate prose around a JSON object, but only if the object itself parses.
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            return None, ["Response is not valid JSON"]
        try:
            obj = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            return None, [f"Response is not valid JSON: {exc.msg} at position {exc.pos}"]
    if not isinstance(obj, dict):
        return None, ["Response JSON must be an object"]
    try:
        return ExtractionResult.model_validate(obj), []
    except ValidationError as exc:
        return None, [
            f"{'.'.join(str(p) for p in err['loc']) or '(root)'}: {err['msg']}" for err in exc.errors()
        ]


def model_output_schema() -> dict[str, Any]:
    """JSON schema sent to the model: every property required, so nothing is silently omitted.

    Our own validation (ExtractionResult) stays the source of truth.
    """
    schema = ExtractionResult.model_json_schema()

    def require_all(obj: dict[str, Any]) -> None:
        if "properties" in obj:
            obj["required"] = list(obj["properties"].keys())
        for sub in obj.get("$defs", {}).values():
            require_all(sub)

    require_all(schema)
    return schema


async def run_extraction(llm: LLMClient, request: Mapping[str, Any]) -> ExtractionOutcome:
    schema = model_output_schema()
    messages: list[Message] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(request)},
    ]
    outcome = ExtractionOutcome(engine=llm.engine_name, valid=False, data=None, raw_output=None)
    started = time.perf_counter()
    try:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            outcome.attempts = attempt
            try:
                raw = await llm.complete_json(messages, schema)
            except LLMError as exc:
                outcome.errors = [str(exc)]
                outcome.llm_unavailable = True
                return outcome
            outcome.raw_output = raw
            data, errors = parse_model_output(raw)
            if data is not None:
                outcome.valid, outcome.data, outcome.errors = True, data, []
                return outcome
            outcome.errors = errors
            # Repair turn: show the model its own output and what was wrong with it.
            messages = messages + [
                {"role": "assistant", "content": raw},
                {
                    "role": "user",
                    "content": "Your previous reply failed validation:\n- "
                    + "\n- ".join(errors[:10])
                    + "\nReturn the corrected JSON object only.",
                },
            ]
        return outcome
    finally:
        outcome.duration_ms = int((time.perf_counter() - started) * 1000)
