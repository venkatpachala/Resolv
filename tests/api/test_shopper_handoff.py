"""Shopper handoff qualification through actual HTTP routes and compiled graph."""
import uuid
from datetime import datetime, timedelta
from time import time
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from evaluation.shopper_fixture import deterministic_models, POLICY, ANSWER


@pytest.fixture
def shopper_brand():
    from db.session import init_db
    from controlplane.keys import ensure_tenant, issue_key
    from controlplane.tenant_context import use_tenant
    init_db()
    tenant = "shopper_" + uuid.uuid4().hex[:12]
    with use_tenant(tenant):
        ensure_tenant(tenant, "Synthetic Shopper Brand")
        _, key = issue_key(tenant, role="supervisor", mode="test")
    return tenant, {"Authorization": "Bearer " + key}


def test_complete_shopper_journey(shopper_brand):
    from gateway.main import app
    from db.session import SessionLocal
    from db.models import CaseRow, InteractionRow
    from sqlalchemy import select
    tenant, merchant = shopper_brand
    with deterministic_models() as calls, TestClient(app) as c:
        assert c.put("/v1/desk/settings", headers=merchant, json={"brand_name": "Synthetic Shopper Brand", "website_url": "shop.example", "support_email": "help@shop.example"}).status_code == 200
        assert c.post("/v1/knowledge/text", headers=merchant, json={"title": "Return and refund policy", "category": "returns", "text": POLICY}).status_code == 200
        test = c.post("/v1/desk/test/sessions", headers=merchant)
        assert test.status_code == 200
        sid = test.json()["session_id"]
        result = c.post(f"/v1/desk/test/sessions/{sid}/messages", headers=merchant, json={"message": "What is the return policy?"})
        assert result.status_code == 200, result.text
        assert result.json()["citations"]
        assert c.put("/v1/desk/setup", headers=merchant, json={"accept_test": True, "skip_installation": True}).json()["completed"]
        activation = c.post("/v1/desk/activation", headers=merchant, json={"enabled": True})
        assert activation.status_code == 200 and not activation.json()["financial_actions_enabled"]
        config = c.get(f"/w/{tenant}/config").json()
        assert config["state"] == "active" and config["answer_delivery"] == "buffered"
        opened = c.post(f"/w/{tenant}/session", json={"customer_ref": "ignored-anonymous-label"})
        assert opened.status_code == 200
        cookie = opened.headers["set-cookie"].lower()
        assert "httponly" in cookie and "samesite=lax" in cookie and "max-age=43200" in cookie
        capability = opened.json()["session_id"]
        assert c.get("/v1/customer/session").json()["session_id"] == capability
        first = c.post("/v1/chat", json={"message": "What is the return policy?"})
        assert first.status_code == 200, first.text
        payload = first.json()
        assert payload["response"] == ANSWER and payload["citations"]
        assert payload["disposition"] == "answered" and payload["answer_delivery"] == "buffered"
        cid = payload["case_id"]
        follow = c.post("/v1/chat", json={"message": "Does the return policy require original packaging?"})
        assert follow.status_code == 200 and follow.json()["case_id"] == cid
        assert follow.json()["citations"]
        history = c.get(f"/v1/customer/cases/{cid}/messages").json()["items"]
        assert len(history) == 4 and [m["role"] for m in history] == ["user", "assistant", "user", "assistant"]
        # A new HTTP client resumes the exact capability and stored conversation.
        with TestClient(app) as resumed:
            session_headers = {"Authorization": "Session " + capability}
            assert resumed.get(f"/v1/customer/cases/{cid}/messages", headers=session_headers).json()["items"] == history
        handoff = c.post(f"/v1/customer/cases/{cid}/handoff", json={"email": "shopper@example.invalid", "order_number": "SYNTHETIC-1"})
        assert handoff.status_code == 200 and handoff.json()["status"] == "human_owned"
        assert handoff.json()["notification_status"] == "queued"
        before = len(calls)
        assert c.post("/v1/chat", json={"message": "A person please"}).json()["disposition"] == "human_owned"
        assert len(calls) == before
        reply = c.post(f"/v1/desk/cases/{cid}/reply", headers={**merchant, "Idempotency-Key": "synthetic-shopper-reply"}, json={"body": "A synthetic merchant reply."})
        assert reply.status_code == 200, reply.text
        messages = c.get(f"/v1/customer/cases/{cid}/messages").json()["items"]
        assert sum(m["text"] == "A synthetic merchant reply." for m in messages) == 1
        with SessionLocal() as db:
            assert db.get(CaseRow, cid).provenance == "LIVE"
            assert db.scalars(select(InteractionRow).where(InteractionRow.case_id == cid)).all()
        assert {"supervisor", "qa"} <= set(calls)


def test_shopper_boundaries(shopper_brand, monkeypatch):
    from gateway.main import app
    from controlplane.keys import set_killed
    from db.session import SessionLocal
    from db.models import CustomerSessionRow
    tenant, merchant = shopper_brand
    with deterministic_models(), TestClient(app) as c:
        assert c.get("/v1/customer/session").status_code == 401

        assert c.post(f"/w/{tenant}/session", json={}).status_code == 422
        assert c.post(f"/w/{tenant}/session", json={"customer_ref": "x", "tenant_id": "foreign"}).status_code == 400
        assert c.post("/w/missing_synthetic/session", json={"customer_ref": "x"}).status_code == 404
        # Merchant API credentials must never be needed by the shopper.
        token = c.post(f"/w/{tenant}/session", json={"customer_ref": "x"}).json()["session_id"]
        for message in ["", "   ", "x" * 1001]:
            bad = c.post("/v1/chat", json={"message": message})
            assert bad.status_code == 422 and bad.json()["error"]["code"] == "INVALID_REQUEST"
        assert c.get("/v1/customer/cases/foreign/messages").status_code == 404
        assert c.post("/v1/customer/cases/foreign/handoff", json={"email": "invalid"}).status_code == 422
        set_killed(tenant, True)
        assert c.get(f"/w/{tenant}/config").json()["state"] == "paused"
        assert c.post(f"/w/{tenant}/session", json={"customer_ref": "x"}).status_code == 404
        assert c.post("/v1/chat", json={"message": "What is the return policy?"}).status_code == 403
        set_killed(tenant, False)
        with SessionLocal() as db:
            db.get(CustomerSessionRow, token).expires_at = datetime.utcnow() - timedelta(seconds=1)
            db.commit()
        assert c.get("/v1/customer/session").status_code == 401


def test_widget_session_creation_limit(shopper_brand, monkeypatch):
    from controlplane import shared_limits
    from gateway.main import app
    tenant, _ = shopper_brand
    # Hold the limiter in one window regardless of how slowly the requests run.
    next_window = (int(time()) // 60 + 1) * 60
    bucket_time = next_window - 1
    monkeypatch.setattr(shared_limits, "time", SimpleNamespace(time=lambda: bucket_time))
    peer = ("198.18.231.119", 49152)
    with TestClient(app, client=peer) as c:
        for _ in range(30):
            c.cookies.clear()
            assert c.post(f"/w/{tenant}/session", json={"customer_ref": "ignored"}).status_code == 200
        c.cookies.clear()
        denied = c.post(f"/w/{tenant}/session", json={"customer_ref": "ignored"})
        assert denied.status_code == 429 and denied.json()["error"]["code"] == "RATE_LIMITED"
        bucket_time = next_window
        assert c.post(f"/w/{tenant}/session", json={"customer_ref": "ignored"}).status_code == 200


def test_production_shopper_origin_and_cookie_rules(shopper_brand, monkeypatch):
    from gateway.main import app
    tenant, _ = shopper_brand
    with TestClient(app, base_url="https://api.example.invalid") as c:
        # Startup uses the isolated test database. Only exercise production HTTP
        # cookie/origin policy here; this is not production storage qualification.
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("TRUSTED_WIDGET_ORIGINS", "https://shop.example.invalid")
        monkeypatch.setenv("PUBLIC_APP_URL", "https://api.example.invalid")
        monkeypatch.setenv("WIDGET_CROSS_SITE_COOKIE", "1")
        origin = {"Origin": "https://shop.example.invalid"}
        preflight = c.options("/v1/chat", headers={**origin, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type,x-resolv-widget"})
        assert preflight.status_code == 200 and preflight.headers["access-control-allow-credentials"] == "true"
        opened = c.post(f"/w/{tenant}/session", headers=origin, json={"customer_ref": "x"})
        assert opened.status_code == 200
        assert "SameSite=none" in opened.headers["set-cookie"] and "Secure" in opened.headers["set-cookie"]
        assert c.post("/v1/chat", headers=origin, json={"message": "hello"}).status_code == 403
        assert c.post("/v1/chat", headers={"Origin": "https://foreign.example.invalid", "X-Resolv-Widget": "1"}, json={"message": "hello"}).status_code == 403
        # A valid proof passes the browser guard and reaches input validation.
        assert c.post("/v1/chat", headers={**origin, "X-Resolv-Widget": "1"}, json={"message": " "}).status_code == 422
        denied = c.options("/v1/desk/settings", headers={**origin, "Access-Control-Request-Method": "PUT"})
        assert denied.status_code == 400 and "access-control-allow-origin" not in denied.headers


def test_shopper_chat_limit_prevents_extra_message(shopper_brand):
    from gateway.main import app
    from identity.session import create_customer_session
    from memory.service import MemoryService
    from controlplane.tenant_context import use_tenant
    from db.session import SessionLocal
    from db.models import OperatorCaseRow
    tenant, _ = shopper_brand
    with use_tenant(tenant):
        auth = create_customer_session(tenant, "synthetic_rate_limit")
        memory = MemoryService()
        session = memory.create_session(auth.customer_ref, tenant)
        case = memory.create_case(session.session_id, auth.customer_ref, tenant)
        with SessionLocal() as db:
            db.add(OperatorCaseRow(id=case.case_id, tenant_id=tenant, human_owned=True))
            db.commit()
    with deterministic_models() as calls, TestClient(app, client=("198.18.231.120", 49152)) as c:
        headers = {"Authorization": "Session " + auth.id}
        for _ in range(20):
            assert c.post("/v1/chat", headers=headers, json={"message": "Synthetic follow-up"}).status_code == 200
        path = f"/v1/customer/cases/{case.case_id}/messages"
        before = c.get(path, headers=headers).json()
        denied = c.post("/v1/chat", headers=headers, json={"message": "Must not persist"})
        assert denied.status_code == 429 and denied.json()["error"]["code"] == "RATE_LIMITED"
        assert c.get(path, headers=headers).json() == before
        assert not calls
