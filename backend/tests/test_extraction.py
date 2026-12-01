"""Unit tests: parsing and schema validation of raw model output."""

from __future__ import annotations

import json

import pytest

from app.schemas import ApprovedTaskData
from app.services.extraction import build_user_prompt, model_output_schema, parse_model_output
from tests.conftest import VALID_EXTRACTION, valid_json


def test_valid_json_is_accepted():
    data, errors = parse_model_output(valid_json())
    assert errors == []
    assert data is not None and data.customer_name == "Dana Whitfield"
    assert data.key_dates[0].date == "2026-11-30"


def test_markdown_code_fence_is_tolerated():
    data, errors = parse_model_output("```json\n" + valid_json() + "\n```")
    assert errors == [] and data is not None


def test_prose_around_json_is_tolerated():
    data, errors = parse_model_output("Here is the result:\n" + valid_json() + "\nHope this helps!")
    assert errors == [] and data is not None


@pytest.mark.parametrize("raw", ["", "   ", "I cannot help with that.", "{not json", "[1, 2, 3]"])
def test_non_json_or_non_object_is_rejected(raw):
    data, errors = parse_model_output(raw)
    assert data is None
    assert errors


def test_invalid_enum_is_rejected_with_field_name():
    data, errors = parse_model_output(valid_json(urgency="super-urgent"))
    assert data is None
    assert any(e.startswith("urgency") for e in errors)


def test_missing_required_field_is_rejected():
    obj = dict(VALID_EXTRACTION)
    del obj["request_type"]
    data, errors = parse_model_output(json.dumps(obj))
    assert data is None and any("request_type" in e for e in errors)


def test_bad_date_format_is_rejected():
    data, errors = parse_model_output(
        valid_json(key_dates=[{"label": "Delivery", "date": "next Tuesday", "original_text": "next Tuesday"}])
    )
    assert data is None and any("key_dates.0.date" in e for e in errors)


def test_invalid_email_is_rejected():
    data, errors = parse_model_output(valid_json(customer_email="not-an-email"))
    assert data is None and any("customer_email" in e for e in errors)


def test_confidence_out_of_range_is_rejected():
    data, errors = parse_model_output(valid_json(confidence=1.7))
    assert data is None and any("confidence" in e for e in errors)


def test_blank_and_placeholder_strings_become_null():
    data, _ = parse_model_output(valid_json(customer_name="  ", customer_company="N/A", customer_email="null"))
    assert data is not None
    assert (data.customer_name, data.customer_company, data.customer_email) == (None, None, None)


def test_empty_list_items_are_dropped():
    data, _ = parse_model_output(valid_json(required_actions=["Call back", "  ", ""]))
    assert data is not None and data.required_actions == ["Call back"]


def test_model_schema_requires_every_field():
    schema = model_output_schema()
    assert set(schema["required"]) == set(schema["properties"])
    key_date = schema["$defs"]["KeyDate"]
    assert set(key_date["required"]) == set(key_date["properties"])


def test_approval_schema_requires_customer_name():
    with pytest.raises(ValueError):
        ApprovedTaskData.model_validate({**VALID_EXTRACTION, "customer_name": None})


def test_prompt_contains_metadata_and_body():
    prompt = build_user_prompt(
        {"received_at": "2026-11-30T08:00:00", "channel": "email", "sender_name": None,
         "sender_email": "x@y.example", "subject": "Hi", "body": "Printer broken"}
    )
    assert "(not provided)" in prompt and "x@y.example" in prompt and "Printer broken" in prompt
