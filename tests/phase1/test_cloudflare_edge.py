"""Cloudflare in front of the app: the real client IP, and a Turnstile bot check on sign-up.

Today the API trusts any X-Forwarded-For header, so a script can rotate that header and dodge
the per-network sign-up limit. Behind Cloudflare the real address is CF-Connecting-IP, and it
may be believed only when the request comes from a proxy listed in TRUSTED_PROXY_IPS.
Turnstile is checked through ``identity.turnstile.verify(token, ip) -> bool``; tests never
call Cloudflare.
"""
from __future__ import annotations

import uuid

import pytest

not_built = pytest.mark.xfail(strict=True, reason="Phase 1: not built yet. When this passes, delete the marker.")

LIMIT = 30  # sign-ups per network per hour (controlplane/ratelimit.py)


def _signup(client, headers=None, **extra):
    return client.post("/signup", data={"email": f"cf-{uuid.uuid4().hex[:10]}@brand.test",
                                        "password": "correct-horse-battery", **extra},
                       headers=headers or {}, follow_redirects=False)


@not_built
def test_a_forged_x_forwarded_for_cannot_dodge_the_sign_up_limit(client, monkeypatch):
    monkeypatch.delenv("TRUSTED_PROXY_IPS", raising=False)
    codes = [_signup(client, {"x-forwarded-for": f"198.51.100.{i}"}).status_code for i in range(LIMIT + 1)]
    assert codes[-1] == 429


@not_built
def test_cf_connecting_ip_is_believed_only_from_a_trusted_proxy(client, monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "testclient")  # the TestClient's peer address
    headers = lambda i: {"cf-connecting-ip": "203.0.113.7", "x-forwarded-for": f"198.51.100.{i}"}
    codes = [_signup(client, headers(i)).status_code for i in range(LIMIT + 1)]
    assert codes[-1] == 429  # one real address, however the forwarded header is rotated


@not_built
def test_sign_up_needs_a_turnstile_token_when_turnstile_is_on(client, monkeypatch):
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "test-only-turnstile-secret")
    response = _signup(client)
    assert response.status_code == 400
    assert "d2c_owner" not in response.cookies


@not_built
def test_a_turnstile_token_cloudflare_rejects_creates_no_account(client, monkeypatch):
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "test-only-turnstile-secret")
    monkeypatch.setattr("identity.turnstile.verify", lambda token, ip: False)
    assert _signup(client, **{"cf-turnstile-response": "bad"}).status_code == 400
    monkeypatch.setattr("identity.turnstile.verify", lambda token, ip: True)
    assert _signup(client, **{"cf-turnstile-response": "good"}).status_code == 303


def test_without_turnstile_configured_sign_up_still_works_locally(client, monkeypatch):
    monkeypatch.delenv("TURNSTILE_SECRET_KEY", raising=False)
    assert _signup(client).status_code == 303
