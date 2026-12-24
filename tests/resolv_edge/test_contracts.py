
import json

import pytest
from pydantic import ValidationError

from resolv_edge.contracts import SupervisorPrediction


def valid_prediction():
    return {
        "primary_intent": "refund",
        "secondary_intents": [],
        "dialogue_act": "request",
        "context_relation": "new",
        "request_shape": "single",
        "disposition": "proceed",
        "risk_flags": [],
        "reason_code": "clear_request",
    }


def parse(data):
    return SupervisorPrediction.model_validate_json(
        json.dumps(data)
    )


def test_valid_prediction():
    prediction = parse(valid_prediction())
    assert prediction.primary_intent.value == "refund"


def test_unknown_intent_rejected():
    data = valid_prediction()
    data["primary_intent"] = "delete_customer"

    with pytest.raises(ValidationError):
        parse(data)


def test_unknown_cannot_proceed():
    data = valid_prediction()
    data["primary_intent"] = "unknown"

    with pytest.raises(ValidationError):
        parse(data)


def test_multiple_requests_cannot_proceed():
    data = valid_prediction()
    data["request_shape"] = "multiple"
    data["secondary_intents"] = ["cancel"]

    with pytest.raises(ValidationError):
        parse(data)


def test_extra_field_rejected():
    data = valid_prediction()
    data["is_authorized"] = True

    with pytest.raises(ValidationError):
        parse(data)


def test_missing_field_rejected():
    data = valid_prediction()
    del data["reason_code"]

    with pytest.raises(ValidationError):
        parse(data)


def test_withdrawal_cannot_proceed():
    data = valid_prediction()
    data["reason_code"] = "request_withdrawal"

    with pytest.raises(ValidationError):
        parse(data)


def test_ambiguous_context_cannot_proceed():
    data = valid_prediction()
    data["context_relation"] = "ambiguous"

    with pytest.raises(ValidationError):
        parse(data)
