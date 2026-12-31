"""A live merchant whose policy changed is told to test again and can still turn the chat off."""
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from controlplane.keys import set_killed
from db.models import KnowledgeDocumentRow, OwnerAccountRow
from db.session import SessionLocal
from evaluation.shopper_fixture import deterministic_models
from gateway.main import app
from identity.owner_session import COOKIE_NAME, issue_owner_token
from tests.api.test_shopper_widget_journey import live_brand


def test_setup_pages_after_a_live_policy_change():
    with deterministic_models(), TestClient(app) as client:
        tenant, merchant = live_brand(client)
        with SessionLocal() as db:
            db.add(OwnerAccountRow(id=uuid.uuid4().hex, tenant_id=tenant,
                                   email=f"{tenant}@example.test", password_hash="unused"))
            db.commit()
        client.cookies.set(COOKIE_NAME, issue_owner_token(tenant))

        def setup():
            return client.get("/v1/desk/setup", headers=merchant).json()

        def activate(enabled):
            return client.post("/v1/desk/activation", headers=merchant, json={"enabled": enabled}).status_code

        def install():
            return client.get("/app/setup/install", follow_redirects=False)

        assert "Your policies changed" not in client.get("/app/setup/test").text
        assert setup()["test_accepted"] and setup()["policy_active"]

        # Edit the published policy itself, not only add another one.
        with SessionLocal() as db:
            document_id = db.scalar(select(KnowledgeDocumentRow.id).where(KnowledgeDocumentRow.tenant_id == tenant))
        revision = client.get(f"/v1/knowledge/{document_id}/versions", headers=merchant).json()["revision"]
        assert client.put(f"/v1/knowledge/{document_id}/text", headers=merchant, json={
            "title": "Return and refund policy", "category": "returns", "expected_revision": revision,
            "text": "Returns are accepted within three days of delivery."}).status_code == 200

        state = setup()
        assert not state["test_accepted"] and "TEST_ACCEPTANCE_REQUIRED" in state["blockers"]
        assert state["policy_active"]  # Whether a live widget should suspend itself is a backend decision.
        page = install()
        assert page.status_code == 200
        assert "Turn chat off" in page.text and "Your policies changed" in page.text
        assert "Your policies changed" in client.get("/app/setup/test").text

        set_killed(tenant, True)
        paused = install()
        assert paused.status_code == 200 and "Your chat is paused" in paused.text
        assert "data-live" not in paused.text
        set_killed(tenant, False)

        # Turning it off is read back from the canonical state, and it cannot come back untested.
        assert activate(False) == 200
        assert not setup()["policy_active"]
        assert activate(True) == 409
        assert not setup()["policy_active"]
        assert install().headers["location"] == "/app/setup/test"

        session = client.post("/v1/desk/test/sessions", headers=merchant).json()["session_id"]
        assert client.post(f"/v1/desk/test/sessions/{session}/messages", headers=merchant,
                           json={"message": "What is the return policy?"}).status_code == 200
        assert client.put("/v1/desk/setup", headers=merchant, json={"accept_test": True}).status_code == 200
        assert activate(True) == 200 and setup()["policy_active"]
