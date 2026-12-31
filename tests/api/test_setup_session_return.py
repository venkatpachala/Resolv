"""A session that expires on the setup brand step returns to the wizard, not brand settings."""
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest

from db.models import OwnerAccountRow, SecuritySessionRow
from db.session import SessionLocal
from gateway.owner_ui import safe_return
from identity.security_sessions import digest, revoke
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

def _sign_in(client, tenant, next_path):
    with SessionLocal() as db:
        email = db.query(OwnerAccountRow).filter_by(tenant_id=tenant).one().email
    return client.post("/login", data={"email": email, "password": "synthetic-password", "next": next_path})


def _next(response):
    assert response.status_code == 303 and response.headers["location"].startswith("/login?")
    return parse_qs(urlsplit(response.headers["location"]).query)["next"][0]


def test_signing_in_again_returns_to_the_wizard_with_saved_settings_intact():
    client, tenant = owner()
    assert client.put("/v1/desk/settings", json={"website_url": "shop.example.test"}).status_code == 200
    saved = client.get("/v1/desk/settings").json()
    revoke(client.cookies["d2c_owner"], "owner")
    target = _next(client.post("/app/brand?setup=1"))
    assert target == "/app/brand?setup=1"
    assert _sign_in(client, tenant, target).headers["location"] == target
    assert 'action="/app/brand?setup=1"' in client.get(target).text
    assert client.get("/v1/desk/settings").json() == saved


@pytest.mark.parametrize("path", ["/app/brand", "/app/account", "/app/knowledge"])
def test_other_console_pages_keep_their_own_return_path(path):
    client, tenant = owner()
    revoke(client.cookies["d2c_owner"], "owner")
    assert _next(client.get(path)) == path
    assert _sign_in(client, tenant, path).headers["location"] == path


@pytest.mark.parametrize("target", [
    "https://evil.example", "//evil.example", "/\\evil.example", "/app/../login",
    "/app/brand%3Fsetup%3D1", "%2F%2Fevil.example", "/app/brand?setup=2", "/app/brand?setup=1#x",
    "/app/brand?setup=1\r\nSet-Cookie: x=1", "/app/brand?saved=1&setup=1", "/elsewhere", "",
])
def test_unsafe_or_malformed_targets_fall_back_to_the_console(target):
    assert safe_return(target) == "/app"


def test_login_does_not_follow_an_outside_return_target():
    client, tenant = owner()
    assert _sign_in(client, tenant, "https://evil.example/app/brand?setup=1").headers["location"] == "/app"
