"""The shopper widget's journey and failure states, through real routes and the compiled graph."""
import uuid
from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from evaluation.shopper_fixture import ANSWER, POLICY, deterministic_models

WIDGET = {"X-Resolv-Widget": "1"}


def live_brand(client, name="Widget Journey Brand"):
    """A merchant taken live through the same API the Go live screen uses."""
    from controlplane.keys import ensure_tenant, issue_key
    from controlplane.tenant_context import use_tenant
    from db.session import init_db

    init_db()
    tenant = "journey_" + uuid.uuid4().hex[:10]
    with use_tenant(tenant):
        ensure_tenant(tenant, name)
        _, key = issue_key(tenant, role="supervisor", mode="test")
    merchant = {"Authorization": "Bearer " + key}
    assert client.put("/v1/desk/settings", headers=merchant, json={
        "brand_name": name, "website_url": "shop.example", "support_email": "help@shop.example"}).status_code == 200
    assert client.post("/v1/knowledge/text", headers=merchant, json={
        "title": "Return and refund policy", "category": "returns", "text": POLICY}).status_code == 200
    session = client.post("/v1/desk/test/sessions", headers=merchant).json()["session_id"]
    assert client.post(f"/v1/desk/test/sessions/{session}/messages", headers=merchant,
                       json={"message": "What is the return policy?"}).status_code == 200
    assert client.put("/v1/desk/setup", headers=merchant,
                      json={"accept_test": True, "skip_installation": True}).json()["completed"]
    assert client.post("/v1/desk/activation", headers=merchant, json={"enabled": True}).status_code == 200
    return tenant, merchant


def shopper(client, tenant):
    opened = client.post(f"/w/{tenant}/session", json={"customer_ref": "widget"}, headers=WIDGET)
    assert opened.status_code == 200, opened.text
    return opened.json()["session_id"]


def say(client, text, key=None):
    return client.post("/v1/chat", json={"message": text},
                       headers={**WIDGET, "Idempotency-Key": key or uuid.uuid4().hex})


def test_a_signed_in_merchant_is_still_a_shopper_in_the_widget():
    from controlplane.keys import tenant_record
    from db.models import CaseRow, OwnerAccountRow
    from db.session import SessionLocal
    from gateway.main import app
    from identity.owner_session import COOKIE_NAME, issue_owner_token

    with deterministic_models(), TestClient(app) as client:
        tenant, _ = live_brand(client)
        assert tenant_record(tenant)
        with SessionLocal() as db:
            db.add(OwnerAccountRow(id=uuid.uuid4().hex, tenant_id=tenant,
                                   email=f"{tenant}@example.test", password_hash="unused"))
            db.commit()
        client.cookies.set(COOKIE_NAME, issue_owner_token(tenant))
        shopper(client, tenant)
        reply = say(client, "What is the return policy?")
        assert reply.status_code == 200, reply.text
        case_id = reply.json()["case_id"]
        with SessionLocal() as db:
            case = db.get(CaseRow, case_id)
            assert case.provenance == "LIVE" and case.customer_id.startswith("visitor_")
        handoff = client.post(f"/v1/customer/cases/{case_id}/handoff",
                              json={"email": "shopper@example.test"}, headers=WIDGET)
        assert handoff.status_code == 200, handoff.text


def test_talk_to_a_person_reaches_the_team_and_their_reply_reaches_the_shopper():
    from db.models import CaseRow
    from db.session import SessionLocal
    from gateway.main import app

    with deterministic_models() as calls, TestClient(app) as client:
        tenant, merchant = live_brand(client)
        shopper(client, tenant)
        asked = say(client, "Talk to a person").json()
        assert asked["disposition"] == "handoff", asked
        case_id = asked["case_id"]
        with SessionLocal() as db:
            assert db.get(CaseRow, case_id).status == "escalated"
        inbox = client.get("/v1/desk/cases", headers=merchant).json()["items"]
        assert case_id in [item["id"] for item in inbox]

        # Waiting for the team: a fixed notice, never a model answer.
        before = len(calls)
        waiting = say(client, "What is the return policy?").json()
        assert waiting["disposition"] == "handoff" and waiting["response"] != ANSWER
        assert len(calls) == before

        action = client.post(f"/v1/desk/cases/{case_id}/action", headers=merchant, json={"action": "claim"})
        assert action.status_code == 200, action.text
        owned = say(client, "Are you there?").json()
        assert owned["disposition"] == "human_owned" and len(calls) == before
        sent = client.post(f"/v1/desk/cases/{case_id}/reply",
                           headers={**merchant, "Idempotency-Key": uuid.uuid4().hex},
                           json={"body": "A person here. How can I help?"})
        assert sent.status_code == 200, sent.text
        items = client.get(f"/v1/customer/cases/{case_id}/messages").json()["items"]
        assert [m["role"] for m in items].count("operator") == 1


def test_one_shopper_and_one_merchant_cannot_reach_another():
    from gateway.main import app

    with deterministic_models(), TestClient(app) as client:
        first, _ = live_brand(client, "First Brand")
        _, other_merchant = live_brand(client, "Second Brand")
        shopper(client, first)
        case_id = say(client, "What is the return policy?").json()["case_id"]
        assert client.get(f"/v1/desk/cases/{case_id}", headers=other_merchant).status_code == 404
        with TestClient(app) as stranger:
            shopper(stranger, first)
            assert stranger.get(f"/v1/customer/cases/{case_id}/messages").status_code == 404
            assert stranger.post(f"/v1/customer/cases/{case_id}/handoff",
                                 json={"email": "x@example.test"}, headers=WIDGET).status_code == 404


def test_replaying_a_message_answers_once():
    from gateway.main import app

    with deterministic_models() as calls, TestClient(app) as client:
        tenant, _ = live_brand(client)
        shopper(client, tenant)
        key = uuid.uuid4().hex
        first = say(client, "What is the return policy?", key).json()
        count = len(calls)
        again = say(client, "What is the return policy?", key).json()
        assert again["response"] == first["response"] and len(calls) == count
        assert len(client.get(f"/v1/customer/cases/{first['case_id']}/messages").json()["items"]) == 2


def test_inactive_paused_expired_and_unknown_are_refused():
    from db.models import CustomerSessionRow, TenantAccountRow
    from db.session import SessionLocal
    from gateway.main import app

    with deterministic_models(), TestClient(app) as client:
        tenant, merchant = live_brand(client)
        assert client.get("/w/no-such-brand").status_code == 404
        assert client.get("/w/no-such-brand/config").status_code == 404
        assert client.post("/w/no-such-brand/session", json={"customer_ref": "widget"}).status_code == 404

        token = shopper(client, tenant)
        assert client.post("/v1/desk/activation", headers=merchant, json={"enabled": False}).status_code == 200
        assert client.get(f"/w/{tenant}/config").json()["state"] == "not_active"
        assert say(client, "Hello").status_code == 403
        assert client.post("/v1/desk/activation", headers=merchant, json={"enabled": True}).status_code == 200

        with SessionLocal() as db:
            db.get(CustomerSessionRow, token).expires_at = datetime.utcnow() - timedelta(minutes=1)
            db.commit()
        assert say(client, "Hello").status_code == 401
        assert client.get("/v1/customer/session").status_code == 401

        with SessionLocal() as db:
            db.get(TenantAccountRow, tenant).killed_at = datetime.utcnow()
            db.commit()
        assert client.get(f"/w/{tenant}/config").json()["state"] == "paused"
        assert client.post(f"/w/{tenant}/session", json={"customer_ref": "widget"}).status_code == 404


def test_shoppers_see_only_public_brand_settings():
    from gateway.main import app

    with deterministic_models(), TestClient(app) as client:
        tenant, merchant = live_brand(client)
        config = client.get(f"/w/{tenant}/config").json()
        assert set(config) <= {"tenant_id", "display_name", "support_email", "support_hours", "timezone",
                               "greeting", "accent_colour", "position", "state", "answer_delivery", "logo_url",
                               "max_message_characters"}
        page = client.get(f"/w/{tenant}").text
        assert merchant["Authorization"].split()[1] not in page
        for private in ("password", "api_key", "csrf", "d2c_owner"):
            assert private not in page.lower()
