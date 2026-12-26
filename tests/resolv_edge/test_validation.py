import json

import pytest

from resolv_edge.contracts import SupervisorPrediction, SupervisorRequest
from resolv_edge.validation import validate_prediction_context


def prediction(relation):
    return SupervisorPrediction.model_validate_json(json.dumps({
        "primary_intent": "refund",
        "secondary_intents": [],
        "dialogue_act": "request",
        "context_relation": relation,
        "request_shape": "single",
        "disposition": "proceed",
        "risk_flags": [],
        "reason_code": "clear_request",
    }))


def request(context):
    return SupervisorRequest.model_validate_json(json.dumps({
        "message": "I want a refund.",
        "context": context,
    }))


def test_new_request_without_history_is_valid():
    validate_prediction_context(request({}), prediction("new"))


@pytest.mark.parametrize("relation", ["continue", "switch"])
@pytest.mark.parametrize("context", [{}, {"auth_level": "verified"}])
def test_context_claim_requires_more_than_authentication(relation, context):
    with pytest.raises(ValueError, match="requires active context"):
        validate_prediction_context(request(context), prediction(relation))


@pytest.mark.parametrize("relation", ["continue", "switch"])
@pytest.mark.parametrize("context", [
    {"active_intent": "return"},
])
def test_context_claim_with_active_intent_is_valid(relation, context):
    validate_prediction_context(request(context), prediction(relation))


@pytest.mark.parametrize("relation", ["continue", "switch"])
@pytest.mark.parametrize("context", [
    {"active_intent": "unknown"},
    {"pending_action": "confirm_return"},
    {"active_case_type": "damaged_product"},
    {"recent_history": [{"role": "assistant", "content": "Return it?"}]},
])
def test_context_claim_without_known_active_intent_is_rejected(relation, context):
    with pytest.raises(ValueError, match="requires active context"):
        validate_prediction_context(request(context), prediction(relation))


def test_switch_must_change_the_active_intent():
    with pytest.raises(ValueError, match="must change the active intent"):
        validate_prediction_context(request({"active_intent": "refund"}), prediction("switch"))
