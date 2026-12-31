"""A session that expires on the setup brand step returns to the wizard, not brand settings."""
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlsplit

from db.models import SecuritySessionRow
from db.session import SessionLocal
from gateway.owner_ui import safe_return
from identity.security_sessions import digest
from tests.api.test_batch2_onboarding import owner


def test_expired_brand_step_returns_to_the_wizard():
    client, _ = owner()
    token = client.cookies["d2c_owner"]
    assert 'action="/app/brand?setup=1"' in client.get("/app/brand?setup=1").text
    with SessionLocal() as db:
        db.get(SecuritySessionRow, digest(token)).expires_at = datetime.utcnow() - timedelta(seconds=1)
        db.commit()
    for response in (client.get("/app/brand?setup=1"), client.post("/app/brand?setup=1")):
        assert response.status_code == 303
        assert parse_qs(urlsplit(response.headers["location"]).query)["next"] == ["/app/brand?setup=1"]
    back = client.get(response.headers["location"])
    assert "next=%2Fapp%2Fbrand%3Fsetup%3D1" in back.text


def test_only_the_wizard_query_is_a_return_target():
    assert safe_return("/app/brand?setup=1") == "/app/brand?setup=1"
    assert safe_return("/app/brand?setup=1&next=//evil.example") == "/app"
    assert safe_return("/app/account?setup=1") == "/app"
