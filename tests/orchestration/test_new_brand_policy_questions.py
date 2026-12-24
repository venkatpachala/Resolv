"""A new brand has a refund limit of 0 (config/tenant_contract.py), and a policy question names no amount.

orchestration/escalation_policy.py compares `amount >= limit`, so 0 >= 0 sends every
message that says "return" or "refund" to a human. Found by running the seeded pilot brand
through /v1/chat on 2026-12-24. These tests pin the behaviour we want; the strict xfail
flips to a normal pass (and fails until the marker is removed) once it is fixed.
"""
import pytest
from langchain_core.messages import HumanMessage

from orchestration.escalation_policy import evaluate_escalation

NEW_BRAND = {"approval": {"high_value_refund_limit": 0}}


def _state(text: str, intent: str = "policy_question") -> dict:
    return {"messages": [HumanMessage(content=text)], "tenant_config": NEW_BRAND,
            "intent": intent, "confidence": 0.9}


@pytest.mark.xfail(strict=True, reason="0 >= 0 treats a new brand's policy question as a high-value refund")
@pytest.mark.parametrize("text", [
    "What is your return policy?",
    "Can I return shoes I have already worn?",
    "How long does a refund take to reach my bank account?",
])
def test_policy_questions_from_a_new_brand_are_not_escalated(text):
    needs, reason, matched = evaluate_escalation(_state(text))
    assert "high_value_refund" not in matched, reason


def test_a_real_refund_amount_above_the_limit_still_escalates():
    needs, _, matched = evaluate_escalation(_state("I want a refund of 2500 rupees", intent="refund"))
    assert needs and "high_value_refund" in matched
