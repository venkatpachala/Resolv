"""Gateway ownership and cookie contracts with an offline Google identity double."""
from urllib.parse import parse_qs, urlsplit
import secrets
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select

from db.models import FederatedIdentityRow, OwnerAccountRow, PasswordResetRow
from db.session import SessionLocal, init_db
from gateway.main import app
from gateway.routers import google as google_routes
from identity.accounts import signup
from identity.google_auth import GoogleIdentity
from identity.security_sessions import digest, lookup

ORIGIN = "https://auth.example.test"


@pytest.fixture
def client(monkeypatch):
    init_db()
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("PUBLIC_APP_URL", ORIGIN)
    monkeypatch.setenv("RESOLV_GOOGLE_OAUTH_ENABLED", "1")
    monkeypatch.setenv("RESOLV_GOOGLE_CLIENT_ID", "local-fixture.apps.googleusercontent.com")
    monkeypatch.setenv("RESOLV_GOOGLE_CLIENT_SECRET", "synthetic-client-secret")
    peer = uuid.uuid4().int
    with TestClient(app, base_url=ORIGIN, client=(f"198.19.{(peer >> 8) % 256}.{peer % 256}", 49152)) as browser:
        yield browser


def start(client, next_path="/app/account"):
    result = client.get("/v1/auth/google/start", params={"next": next_path}, follow_redirects=False)
    assert result.status_code == 303
    assert result.headers["location"].startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert result.headers["cache-control"] == "no-store"
    assert result.headers["referrer-policy"] == "no-referrer"
    flow_cookie = result.headers["set-cookie"].lower()
    assert flow_cookie.startswith("__host-d2c_google_flow=")
    assert "httponly" in flow_cookie and "secure" in flow_cookie and "samesite=lax" in flow_cookie
    assert "path=/" in flow_cookie and "domain=" not in flow_cookie
    assert "synthetic-client-secret" not in result.headers["location"]
    return parse_qs(urlsplit(result.headers["location"]).query)["state"][0]


def finish(client, state, **params):
    return client.get("/v1/auth/google/callback", params={"state": state, **params}, follow_redirects=False)


def test_google_provisioning_and_returning_use_canonical_owner_session(client, monkeypatch):
    email = uuid.uuid4().hex + "@gmail.com"
    other_email = uuid.uuid4().hex + "@example.test"
    subject = uuid.uuid4().hex
    google_profiles = iter([GoogleIdentity(subject, email, True), GoogleIdentity(subject, other_email, False)])

    def signed_identity_double(config, code, attempt):
        assert code == "synthetic-code" and config.origin == ORIGIN
        assert attempt.return_to == "/app/account"
        return next(google_profiles)

    monkeypatch.setattr(google_routes, "exchange", signed_identity_double)
    state = start(client)
    assert client.get("/v1/auth/session").status_code == 401
    first = finish(client, state, code="synthetic-code")
    assert first.status_code == 303 and first.headers["location"] == "/app/install"
    assert first.headers["cache-control"] == "no-store"
    assert first.headers["referrer-policy"] == "no-referrer"
    assert client.get("/v1/ops/session").status_code == 401
    session = client.get("/v1/auth/session").json()
    assert session["role"] == "owner"
    original_cookie = client.cookies["d2c_owner"]
    with SessionLocal() as db:
        owner = db.scalar(select(OwnerAccountRow).where(OwnerAccountRow.email == email))
        owner_id, tenant_id = owner.id, owner.tenant_id
        assert owner.email_verified_at and owner.password_hash.startswith("oidc-only$")
        assert db.get(FederatedIdentityRow, digest("google:" + subject)).owner_id == owner_id
    assert session["tenant_id"] == tenant_id
    assert finish(client, state, code="synthetic-code").headers["location"] == "/login?google=unavailable"
    logged_out = client.post("/logout", follow_redirects=False)
    assert logged_out.status_code == 303
    assert lookup(original_cookie, "owner", fresh=True) is None
    assert client.get("/v1/auth/session").status_code == 401

    returning = finish(client, start(client), code="synthetic-code")
    assert returning.headers["location"] == "/app/account"
    assert client.cookies["d2c_owner"] != original_cookie
    assert client.get("/v1/auth/session").json()["tenant_id"] == tenant_id
    assert client.post("/v1/auth/forgot-password", json={"email": email}).status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(OwnerAccountRow.id).where(OwnerAccountRow.email == other_email)) is None
        assert db.scalar(select(func.count()).select_from(PasswordResetRow).where(PasswordResetRow.account_id == owner_id)) == 0


def test_google_email_match_does_not_link_existing_password_account(client, monkeypatch):
    email = uuid.uuid4().hex + "@gmail.com"
    existing = signup(email, "synthetic-password")
    subject = uuid.uuid4().hex
    monkeypatch.setattr(google_routes, "exchange", lambda *args: GoogleIdentity(subject, email, True))
    result = finish(client, start(client), code="synthetic-code")
    assert result.headers["location"] == "/login?google=unavailable"
    assert client.get("/v1/auth/session").status_code == 401
    with SessionLocal() as db:
        assert db.get(FederatedIdentityRow, digest("google:" + subject)) is None
        owner = db.scalar(select(OwnerAccountRow).where(OwnerAccountRow.email == email))
        assert owner.tenant_id == existing["tenant_id"] and owner.email_verified_at is None


def test_callback_rejects_wrong_browser_unissued_state_and_replay(client, monkeypatch):
    calls = []

    def signed_identity_double(config, code, attempt):
        calls.append(attempt.return_to)
        return GoogleIdentity(uuid.uuid4().hex, uuid.uuid4().hex + "@gmail.com", True)

    monkeypatch.setattr(google_routes, "exchange", signed_identity_double)
    state = start(client, "https://untrusted.example.test/")
    with TestClient(app, base_url=ORIGIN) as other_browser:
        result = finish(other_browser, state, code="synthetic-code")
        assert result.headers["location"] == "/login?google=unavailable"
        assert other_browser.get("/v1/auth/session").status_code == 401
    assert finish(client, secrets.token_urlsafe(32), code="synthetic-code").headers["location"] == "/login?google=unavailable"
    assert calls == []
    assert finish(client, state, code="synthetic-code").headers["location"] == "/app/install"
    assert calls == ["/app/inbox"]
    assert finish(client, state, code="synthetic-code").headers["location"] == "/login?google=unavailable"
    assert calls == ["/app/inbox"]


def test_google_denial_and_disabled_configuration_do_not_issue_session(client, monkeypatch):
    def unexpected_exchange(*args):
        raise AssertionError("An OAuth denial must not lead to a token exchange")

    monkeypatch.setattr(google_routes, "exchange", unexpected_exchange)
    state = start(client)
    denial = finish(client, state, error="access_denied", error_description="synthetic-provider-response")
    assert denial.headers["location"] == "/login?google=unavailable"
    assert "synthetic-provider-response" not in denial.text
    assert client.get("/v1/auth/session").status_code == 401
    assert finish(client, state, code="synthetic-code").headers["location"] == "/login?google=unavailable"
    cross_site = client.get("/v1/auth/google/start", headers={"Sec-Fetch-Site": "cross-site"}, follow_redirects=False)
    assert cross_site.status_code == 403
    monkeypatch.setenv("RESOLV_GOOGLE_OAUTH_ENABLED", "0")
    assert client.get("/v1/auth/google/start", follow_redirects=False).status_code == 503
    assert client.get("/login").status_code == 200
