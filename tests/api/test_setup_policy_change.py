"""A live merchant whose policy changed is told to test again and can still turn the chat off."""
import uuid

from fastapi.testclient import TestClient

from db.models import OwnerAccountRow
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
        assert "Your policies changed" not in client.get("/app/setup/test").text

        assert client.post("/v1/knowledge/text", headers=merchant, json={
            "title": "Shipping", "category": "shipping", "text": "Orders ship within two business days."}).status_code == 200

        install = client.get("/app/setup/install", follow_redirects=False)
        assert install.status_code == 200
        assert "Turn chat off" in install.text and "Your policies changed" in install.text
        assert "Your policies changed" in client.get("/app/setup/test").text
