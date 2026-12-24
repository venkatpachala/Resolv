"""A1/A2 with Google: "Continue with Google" through a Google Cloud OAuth client.

The backend owns the flow (OpenID Connect, authorization code + PKCE), so it works the same on
SQLite (local-dev) and Supabase (staging). Tests never call Google: they replace
``identity.google.exchange_code`` (code -> verified ID-token claims) and test
``identity.google.check_claims`` directly.
"""
from __future__ import annotations

import time
import uuid
from urllib.parse import parse_qs, urlsplit

import pytest

not_built = pytest.mark.xfail(strict=True, reason="Phase 1: not built yet. When this passes, delete the marker.")

CLIENT_ID = "resolv-test.apps.googleusercontent.com"


@pytest.fixture
def google_env(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-only-google-secret")
    monkeypatch.setenv("PUBLIC_APP_URL", "http://testserver")


def _start(client):
    response = client.get("/auth/google/start", follow_redirects=False)
    assert response.status_code in (302, 303), response.text
    return response, parse_qs(urlsplit(response.headers["location"]).query)


def _claims(email, **over):
    now = int(time.time())
    claims = {"iss": "https://accounts.google.com", "aud": CLIENT_ID, "sub": uuid.uuid4().hex,
              "email": email, "email_verified": True, "iat": now, "exp": now + 3600, "nonce": "n"}
    claims.update(over)
    return claims


def _finish(client, monkeypatch, claims):
    _, query = _start(client)
    claims = {**claims, "nonce": query["nonce"][0]} if claims.get("nonce") == "n" else claims
    monkeypatch.setattr("identity.google.exchange_code", lambda code, verifier, redirect_uri: claims)
    return client.get("/auth/google/callback", params={"state": query["state"][0], "code": "test-code"},
                      follow_redirects=False)


@not_built
def test_start_sends_the_owner_to_google_with_state_nonce_and_pkce(client, google_env):
    response, query = _start(client)
    assert response.headers["location"].startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert query["client_id"] == [CLIENT_ID]
    assert query["redirect_uri"] == ["http://testserver/auth/google/callback"]
    assert query["response_type"] == ["code"]
    assert {"openid", "email"} <= set(query["scope"][0].split())
    assert len(query["state"][0]) >= 32 and len(query["nonce"][0]) >= 16
    assert query["code_challenge_method"] == ["S256"] and query["code_challenge"][0]
    assert "httponly" in response.headers["set-cookie"].lower()


@not_built
def test_a_callback_with_the_wrong_state_signs_nobody_in(client, google_env):
    _start(client)
    response = client.get("/auth/google/callback", params={"state": "x" * 43, "code": "c"}, follow_redirects=False)
    assert response.status_code == 400
    assert "d2c_owner" not in response.cookies


@not_built
def test_the_first_google_sign_in_creates_a_brand_and_signs_in(client, google_env, monkeypatch):
    email = f"g-{uuid.uuid4().hex[:8]}@gmail.test"
    response = _finish(client, monkeypatch, _claims(email))
    assert response.status_code == 303 and response.headers["location"].startswith("/app/")
    assert response.cookies.get("d2c_owner")
    from db.models import OwnerAccountRow
    from db.session import SessionLocal

    with SessionLocal() as db:
        assert db.query(OwnerAccountRow).filter(OwnerAccountRow.email == email).count() == 1


@not_built
def test_google_sign_in_with_an_existing_email_opens_the_same_brand(client, google_env, monkeypatch, owner):
    response = _finish(client, monkeypatch, _claims(owner["email"]))
    from identity.owner_session import read_owner

    assert read_owner(response.cookies.get("d2c_owner")) == owner["tenant_id"]


@not_built
def test_an_unverified_google_email_is_refused(client, google_env, monkeypatch):
    response = _finish(client, monkeypatch, _claims(f"u-{uuid.uuid4().hex[:8]}@gmail.test", email_verified=False))
    assert response.status_code in (400, 403)
    assert "d2c_owner" not in response.cookies


@not_built
@pytest.mark.parametrize("bad", [
    {"aud": "someone-else.apps.googleusercontent.com"},
    {"iss": "https://evil.example"},
    {"exp": int(time.time()) - 10},
    {"nonce": "a-different-nonce"},
])
def test_check_claims_refuses_tokens_not_meant_for_resolv(bad):
    from identity.google import check_claims

    with pytest.raises(ValueError):
        check_claims(_claims("x@gmail.test", **bad), client_id=CLIENT_ID, nonce="n")


@not_built
def test_check_claims_accepts_a_good_token():
    from identity.google import check_claims

    assert check_claims(_claims("x@gmail.test"), client_id=CLIENT_ID, nonce="n")["email"] == "x@gmail.test"
