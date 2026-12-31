"""Answer layer: what the QA node tells the model, and what it adds to the reply.

A fake model records the prompt, so no API key and no network. These tests pin down the grounding
contract: policy text goes in, sources come out, silence means abstain. Known bugs are xfail(strict).
"""
import pytest
from langchain_core.messages import AIMessage, HumanMessage

import agents.qa as qa
from db.session import init_db

SHIPPING = {"page_content": "Shipping is Rs 30 for orders below Rs 499. Orders of Rs 499 and above ship free.",
            "metadata": {"citation": "boat-return-policy.pdf, Page 2, Clause 2", "source": "boat-return-policy.pdf"}}
DAMAGE = {"page_content": "Defective or damaged products must be reported within 24 hours of delivery.",
          "metadata": {"citation": "boat-return-policy.pdf, Page 1, Clause 1", "source": "boat-return-policy.pdf"}}


class FakeModel:
    def __init__(self):
        self.prompts = []

    def invoke(self, prompt):
        self.prompts.append(prompt)
        return AIMessage(content="Here is the answer.")


@pytest.fixture
def model(monkeypatch):
    init_db()
    fake = FakeModel()
    monkeypatch.setattr(qa, "get_qa_llm", lambda **kwargs: fake)
    return fake


def run(question, docs=(), intent="policy_query", **state):
    base = {"tenant_id": "t1", "request_id": "r1", "messages": [HumanMessage(content=question)],
            "current_plan": {"intent": intent},
            "prefetched_docs": list(docs),
            "prefetched_citations": [d["metadata"]["citation"] for d in docs]}
    base.update(state)
    return qa.qa_node(base)


def test_retrieved_policy_text_is_what_the_model_sees(model):
    run("How much is shipping on Rs 300?", [SHIPPING])
    assert len(model.prompts) == 1
    assert "Rs 30 for orders below Rs 499" in model.prompts[0]
    assert "How much is shipping on Rs 300?" in model.prompts[0]


def test_chat_reply_ends_with_the_cited_sources(model):
    result = run("How much is shipping?", [SHIPPING, DAMAGE])
    text = result["messages"][0].content
    assert "Sources:" in text
    assert "Page 2, Clause 2" in text and "Page 1, Clause 1" in text
    assert result["citations"] == ["boat-return-policy.pdf, Page 2, Clause 2", "boat-return-policy.pdf, Page 1, Clause 1"]


def test_voice_reply_does_not_read_sources_aloud(model):
    result = run("How much is shipping?", [SHIPPING], channel="voice")
    assert "Sources:" not in result["messages"][0].content


@pytest.mark.parametrize("intent", ["policy", "policy_query", "faq", "knowledge"])
def test_policy_question_with_no_evidence_abstains_without_calling_the_model(model, intent):
    result = run("Do you ship to Mars?", [], intent=intent)
    assert model.prompts == []
    assert result["abstained"] is True
    assert result["citations"] == []
    assert "does not specify" in result["messages"][0].content


def test_abstain_message_does_not_invent_a_policy(model):
    text = run("Can I return a goldfish?", [], intent="policy")["messages"][0].content.lower()
    assert not any(word in text for word in ("days", "hours", "refund", "free", "rs "))
    assert "support team" in text


def test_prompt_forbids_inventing_refund_ids_and_promises(model):
    run("hello", [SHIPPING])
    prompt = model.prompts[0]
    assert "Never invent a Stripe refund id" in prompt


def test_waiting_for_approval_tells_the_model_not_to_say_refund_is_done(model):
    run("Where is my refund?", [DAMAGE], workflow_status="waiting_approval")
    assert "do not say the refund is done" in model.prompts[0] or "human will review" in model.prompts[0]


def test_confidence_reflects_whether_evidence_exists(model):
    assert run("shipping?", [SHIPPING])["confidence"] > run("hello", [], intent="general")["confidence"]


# ---- known bugs seen in live testing ---------------------------------------------------

@pytest.mark.xfail(strict=True, reason="a stale missing-photos case state overrides the customer's actual question")
def test_stale_photo_request_does_not_override_a_shipping_question(model):
    run("How much is shipping on an order below Rs 499?", [SHIPPING],
        memory_context={"photos_requested": True, "photos_received": False,
                        "active_order_id": "12345", "case_status": "waiting_customer"})
    prompt = model.prompts[0]
    assert "upload clear photos" not in prompt
    assert "12345" not in prompt.split("RECENT CONVERSATION")[0].split("POLICY FACTS")[-1]


@pytest.mark.xfail(strict=True, reason="gibberish with a stale case still gets the photo instruction instead of a clarifying question")
def test_gibberish_gets_a_clarifying_question_not_a_stale_instruction(model):
    run("asdf???", [], intent="general",
        memory_context={"photos_requested": True, "photos_received": False, "active_order_id": "12345"})
    prompt = model.prompts[0]
    assert "upload clear photos" not in prompt


@pytest.mark.xfail(strict=True, reason="confidence is a constant (0.9 with any chunk), not a measure of support")
def test_confidence_is_not_a_constant(model):
    strong = run("shipping rs 30 below 499", [SHIPPING])["confidence"]
    weak = run("completely unrelated astronomy question", [SHIPPING])["confidence"]
    assert strong > weak


@pytest.mark.xfail(strict=True, reason="citations are attached whenever chunks were retrieved, even if the reply never used them")
def test_unused_chunks_are_not_cited(model):
    result = run("How much is shipping?", [SHIPPING, DAMAGE])
    assert "Page 1, Clause 1" not in result["messages"][0].content
