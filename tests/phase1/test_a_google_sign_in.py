"""A1/A2 with Google: "Continue with Google" through a Google Cloud OAuth client.

The backend owns the flow (OpenID Connect, authorization code + PKCE), so it works the same on
SQLite (local-dev) and Supabase (staging). Tests never call Google: they replace
``resolv.auth.google.exchange_code`` (code -> ID-token claims) and test
``resolv.auth.google.check_claims`` directly.
"""
from __future__ import annotations

import base64
import hashlib
import time
import uuid
from urllib.parse import parse_qs, urlsplit

import pytest

from resolv.config import SESSION_COOKIE

CLIENT_ID = "resolv-test.apps.googleusercontent.com"


@pytest.fixture
def google_env(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-only-google-secret")
    monkeypatch.setenv("PUBLIC_APP_URL", "http://testserver")


def _start(client, **params):
    response = client.get("/auth/google/start", params=params, follow_redirects=False)
    assert response.status_code in (302, 303), response.text
    return response, parse_qs(urlsplit(response.headers["location"]).query)


def _claims(email, **over):
    now = int(time.time())
    claims = {"iss": "https://accounts.google.com", "aud": CLIENT_ID, "sub": uuid.uuid4().hex,
              "email": email, "email_verified": True, "iat": now, "exp": now + 3600, "nonce": "n"}
    claims.update(over)
    return claims


def _finish(client, monkeypatch, claims, **start_params):
    _, query = _start(client, **start_params)
    claims = {**claims, "nonce": query["nonce"][0]} if claims.get("nonce") == "n" else claims
    seen = {}

    def fake_exchange(code, verifier, redirect_uri):
        seen.update(verifier=verifier, redirect_uri=redirect_uri)
        return claims

    monkeypatch.setattr("resolv.auth.google.exchange_code", fake_exchange)
    response = client.get("/auth/google/callback", params={"state": query["state"][0], "code": "test-code"},
                          follow_redirects=False)
    response.seen, response.query = seen, query
    return response


def test_without_google_configured_the_start_link_is_not_found(client, monkeypatch):
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
    assert client.get("/auth/google/start", follow_redirects=False).status_code == 404
    assert "Continue with Google" not in client.get("/login").text


def test_with_google_configured_the_log_in_page_offers_it(client, google_env):
    assert "Continue with Google" in client.get("/login").text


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


def test_the_pkce_verifier_sent_to_google_matches_the_challenge(client, google_env, monkeypatch):
    response = _finish(client, monkeypatch, _claims(f"p-{uuid.uuid4().hex[:8]}@gmail.test"))
    digest = hashlib.sha256(response.seen["verifier"].encode()).digest()
    assert base64.urlsafe_b64encode(digest).rstrip(b"=").decode() == response.query["code_challenge"][0]
    assert response.seen["redirect_uri"] == "http://testserver/auth/google/callback"


def test_a_callback_with_the_wrong_state_signs_nobody_in(client, google_env):
    _start(client)
    response = client.get("/auth/google/callback", params={"state": "x" * 43, "code": "c"}, follow_redirects=False)
    assert response.status_code == 400
    assert SESSION_COOKIE not in response.cookies


def test_a_state_works_only_once(client, google_env, monkeypatch):
    first = _finish(client, monkeypatch, _claims(f"o-{uuid.uuid4().hex[:8]}@gmail.test"))
    assert first.status_code == 303
    client.cookies.set("resolv_oauth", first.query["state"][0], path="/auth")
    replay = client.get("/auth/google/callback", params={"state": first.query["state"][0], "code": "c"},
                        follow_redirects=False)
    assert replay.status_code == 400


def test_the_first_google_sign_in_creates_a_brand_and_signs_in(client, google_env, monkeypatch):
    email = f"g-{uuid.uuid4().hex[:8]}@gmail.test"
    response = _finish(client, monkeypatch, _claims(email))
    assert response.status_code == 303 and response.headers["location"] == "/app/brand"
    assert response.cookies.get(SESSION_COOKIE)
    from db.models import OwnerAccountRow
    from db.session import SessionLocal

    with SessionLocal() as db:
        assert db.query(OwnerAccountRow).filter(OwnerAccountRow.email == email).count() == 1


def test_google_sign_in_with_an_existing_email_opens_the_same_brand(client, google_env, monkeypatch, owner):
    response = _finish(client, monkeypatch, _claims(owner["email"]), next="/app/knowledge")
    from resolv.auth.sessions import read

    assert response.headers["location"] == "/app/knowledge"
    assert read(response.cookies.get(SESSION_COOKIE)).tenant_id == owner["tenant_id"]


def test_an_unverified_google_email_is_refused(client, google_env, monkeypatch):
    response = _finish(client, monkeypatch, _claims(f"u-{uuid.uuid4().hex[:8]}@gmail.test", email_verified=False))
    assert response.status_code == 403
    assert SESSION_COOKIE not in response.cookies


@pytest.mark.parametrize("bad", [
    {"aud": "someone-else.apps.googleusercontent.com"},
    {"iss": "https://evil.example"},
    {"exp": int(time.time()) - 10},
    {"nonce": "a-different-nonce"},
    {"email_verified": False},
])
def test_check_claims_refuses_tokens_not_meant_for_resolv(bad):
    from resolv.auth.google import check_claims

    with pytest.raises(ValueError):
        check_claims(_claims("x@gmail.test", **bad), client_id=CLIENT_ID, nonce="n")


def test_check_claims_accepts_a_good_token():
    from resolv.auth.google import check_claims

    assert check_claims(_claims("x@gmail.test"), client_id=CLIENT_ID, nonce="n")["email"] == "x@gmail.test"
