"""Actual compiled nodes and edges, model methods and provider IO doubled only."""

import json
import uuid
import pytest
from langchain_core.messages import HumanMessage, AIMessage
from langchain_core.documents import Document
from orchestration.escalation_policy import evaluate_escalation


@pytest.fixture
def graph_models(monkeypatch):
    from db.session import init_db

    init_db()
    calls = []

    def invoke(self, prompt, *a, **kw):
        text = prompt.to_string() if hasattr(prompt, "to_string") else str(prompt)
        if "CLASSIFICATION RULES" in text:
            query = (
                text.split("CURRENT MESSAGE:")[1]
                .split("CLASSIFICATION RULES:")[0]
                .strip()
                .lower()
            )
            intent = (
                "refund"
                if ("please refund" in query or "i want a refund" in query)
                else "general"
                if "unclear" in query
                else "policy_query"
            )
            calls.append("supervisor")
            return AIMessage(
                content=json.dumps(
                    dict(
                        intent=intent,
                        intent_type="action"
                        if intent == "refund"
                        else "knowledge"
                        if intent == "policy_query"
                        else "conversational",
                        risk="low",
                        needs_escalation=False,
                        confidence=0.95,
                    )
                )
            )
        if "plan_id" in text:
            calls.append("planner")
            return AIMessage(
                content=json.dumps(
                    dict(
                        plan_id="synthetic_plan",
                        intent="refund",
                        workflow="refund",
                        slots={
                            "order_id": "12345",
                            "amount": 500,
                            "reason": "damaged",
                            "photos_received": True,
                        },
                        steps=[],
                        missing_inputs=[],
                        confidence=0.95,
                    )
                )
            )
        calls.append("qa")
        return AIMessage(
            content="Returns and refunds follow the uploaded thirty day policy."
        )

    monkeypatch.setattr("langchain_openai.ChatOpenAI.invoke", invoke)
    monkeypatch.setattr("langchain_ollama.ChatOllama.invoke", invoke)
    monkeypatch.setattr(
        "rag.managed.TenantRetriever.retrieve",
        lambda *a, **kw: [
            Document(
                page_content="Returns and refunds within thirty days.",
                metadata={"citation": "Synthetic policy section 1"},
            )
        ],
    )

    def forbidden(*a, **kw):
        raise AssertionError("External IO prohibited")

    monkeypatch.setattr("requests.sessions.Session.request", forbidden)
    monkeypatch.setattr("smtplib.SMTP", forbidden)
    return calls


def seed(text, **kw):
    return dict(
        messages=[HumanMessage(content=text)],
        tenant_id="p4b_graph_" + uuid.uuid4().hex,
        customer_id="synthetic",
        tenant_config={"approval": {"high_value_refund_limit": 0}},
        auth_level="anonymous",
        memory_context={},
        confidence=0.95,
        **kw,
    )


@pytest.mark.parametrize(
    "text",
    [
        "What is the return policy?",
        "What is the refund policy?",
        "What is the refund policy for INR 500 purchases?",
        "Explain returns.",
    ],
)
def test_actual_graph_informational_zero_limit(graph_models, text):
    from orchestration.graph import compiled_graph

    result = compiled_graph.invoke(seed(text))
    assert not result.get("needs_escalation"), result.get("escalation_reason")
    assert result["intent"] == "policy_query"
    assert result["citations"] == ["Synthetic policy section 1"]
    assert "qa" in graph_models
    assert not result.get("workflow_run_id") and not result.get("tool_results")


@pytest.mark.parametrize(
    "text,intent",
    [
        ("Please refund my money", "refund"),
        ("What is the refund policy and please refund my money", "policy_query"),
    ],
)
def test_actions_still_require_zero_limit_review(text, intent):
    state = seed(
        text, intent=intent, intent_type="action" if intent == "refund" else "knowledge"
    )
    assert "high_value_refund" in evaluate_escalation(state)[2]


def test_actual_graph_anonymous_financial_action(graph_models):
    from orchestration.graph import compiled_graph

    result = compiled_graph.invoke(seed("Please refund my money"))
    assert (
        result.get("identity_blocked")
        or result.get("needs_identity")
        or result.get("needs_escalation")
    )
    assert not result.get("workflow_run_id") and not result.get("tool_results")


def test_actual_graph_pending_approval(graph_models):
    from orchestration.graph import compiled_graph

    result = compiled_graph.invoke(
        seed(
            "What is the refund policy?",
            workflow_status="waiting_approval",
            workflow_run_id="synthetic_pending",
            policy_decision={"requires_approval": True},
        )
    )
    assert result["needs_escalation"]
    assert "pending refund approval" in result["escalation_reason"]
    assert "qa" not in graph_models


def test_actual_graph_unknown_and_policy_action_switch(graph_models):
    from orchestration.graph import compiled_graph

    unclear = compiled_graph.invoke(seed("An unclear support request"))
    assert not unclear.get("workflow_run_id") and not unclear.get("tool_results")
    policy = compiled_graph.invoke(seed("What is the refund policy?"))
    follow = seed("I want a refund", memory_retrieved=[])
    follow["memory_context"] = {"active_intent": policy["intent"]}
    action = compiled_graph.invoke(follow)
    assert action["intent"] == "refund"
    assert (
        action.get("needs_identity")
        or action.get("identity_blocked")
        or action.get("needs_escalation")
    )


def test_actual_graph_test_provenance(graph_models):
    from orchestration.graph import compiled_graph
    from controlplane.provenance import provenance_scope, current

    with provenance_scope("TEST"):
        result = compiled_graph.invoke(seed("What is the return policy?"))
        assert current() == "TEST"
    assert not result.get("needs_escalation") and not result.get("workflow_run_id")


def test_actual_graph_mixed_action_requires_identity(graph_models):
    from orchestration.graph import compiled_graph

    result = compiled_graph.invoke(
        seed("What is the policy and please refund my money")
    )
    assert result.get("needs_identity") or result.get("needs_escalation")
    assert not result.get("workflow_run_id") and not result.get("tool_results")


def test_human_owned_http_does_not_enter_compiled_graph(graph_models):
    from fastapi.testclient import TestClient
    from gateway.main import app
    from controlplane.keys import ensure_tenant
    from controlplane.tenant_context import use_tenant
    from identity.session import create_customer_session
    from memory.service import MemoryService
    from db.session import SessionLocal
    from db.models import OperatorCaseRow

    tenant = "p4b_human_" + uuid.uuid4().hex[:10]
    with use_tenant(tenant):
        ensure_tenant(tenant)
        auth = create_customer_session(tenant, "synthetic_human")
        mem = MemoryService()
        session = mem.create_session(auth.customer_ref, tenant)
        case = mem.create_case(session.session_id, auth.customer_ref, tenant)
        with SessionLocal() as db:
            db.add(OperatorCaseRow(id=case.case_id, tenant_id=tenant, human_owned=True))
            db.commit()
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat",
            headers={"Authorization": "Session " + auth.id},
            json={"message": "What is the refund policy?"},
        )
    assert response.status_code == 200, response.text
    assert response.json()["disposition"] == "human_owned"
    assert not graph_models


def test_actual_graph_verified_refund_with_zero_allowance_is_held(graph_models):
    from orchestration.graph import compiled_graph
    from controlplane.keys import ensure_tenant
    from controlplane.tenant_context import use_tenant
    from controlplane.provenance import provenance_scope
    from identity.session import create_customer_session
    from memory.service import MemoryService
    from db.session import SessionLocal
    from db.models import PlatformTenantRow, HumanTaskRow, OutboxRow
    from sqlalchemy import select

    tenant = "p4b_fin_" + uuid.uuid4().hex[:10]
    calls = []

    class Tools:
        def get(self, name):
            def tool(params):
                calls.append(name)
                assert name != "stripe_refund", (
                    "Zero allowance must not execute a refund"
                )
                return {
                    "status": "success",
                    "data": {
                        "order_id": "12345",
                        "status": "delivered",
                        "financial_status": "paid",
                        "currency": "INR",
                    },
                }

            return tool

    with provenance_scope("TEST"), use_tenant(tenant):
        ensure_tenant(tenant)
        auth = create_customer_session(tenant, "synthetic_financial")
        mem = MemoryService()
        session = mem.create_session(auth.customer_ref, tenant)
        case = mem.create_case(
            session.session_id,
            auth.customer_ref,
            tenant,
            order_id="12345",
            issue_type="refund",
        )
        with SessionLocal() as db:
            db.add(
                PlatformTenantRow(
                    tenant_id=tenant, config_json={"automations": {"refund": True}}
                )
            )
            db.commit()
        state = seed(
            "Please refund INR 500 for order #12345, photos uploaded.",
            case_id=case.case_id,
            session_id=session.session_id,
            tool_registry=Tools(),
        )
        state.update(
            tenant_id=tenant,
            customer_id=auth.customer_ref,
            auth_level="verified",
            verified=True,
            memory_context={"active_order_id": "12345", "photos_received": True},
        )
        result = compiled_graph.invoke(state)
        assert result.get("workflow_status") == "waiting_approval", result
        assert result["policy_decision"]["requires_approval"] is True
        assert result["policy_decision"]["allowed"] is False
        assert result["needs_escalation"]
        assert "stripe_refund" not in calls
        with SessionLocal() as db:
            tasks = db.scalars(
                select(HumanTaskRow).where(HumanTaskRow.case_id == case.case_id)
            ).all()
            assert len(tasks) == 1 and tasks[0].status == "pending"
            assert not db.scalars(
                select(OutboxRow).where(OutboxRow.tenant_id == tenant)
            ).all()


@pytest.mark.parametrize(
    "text,intent",
    [
        ("Track my order", "track"),
        ("I want to replace my item", "replacement"),
        ("Hello", "general"),
    ],
)
def test_nonfinancial_actions_do_not_acquire_refund_review_rules(text, intent):
    assert "high_value_refund" not in evaluate_escalation(seed(text, intent=intent))[2]


@pytest.mark.parametrize("text", ["Talk to a person", "Can I speak to a human?"])
def test_asking_for_a_person_escalates(text):
    assert "human_requested" in evaluate_escalation({"messages": [text]})[2]
