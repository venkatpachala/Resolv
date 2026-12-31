"""Cloudflare in front of the app: the real client IP, and a Turnstile bot check.

Behind Cloudflare the real address is CF-Connecting-IP, and it may be believed only when the
request comes from a proxy listed in TRUSTED_PROXY_IPS; X-Forwarded-For is never believed.
Turnstile is checked through ``resolv.auth.edge.verify(token, ip) -> bool``; tests never call
Cloudflare.
"""
from __future__ import annotations

import uuid

from resolv.auth.limits import SIGNUP_LIMIT
from resolv.config import SESSION_COOKIE


def _signup(client, headers=None, **extra):
    return client.post("/signup", data={"email": f"cf-{uuid.uuid4().hex[:10]}@brand.test",
                                        "password": "correct-horse-battery", "brand": "Phase One Co", **extra},
                       headers=headers or {}, follow_redirects=False)


def test_a_forged_x_forwarded_for_cannot_dodge_the_sign_up_limit(client, monkeypatch):
    monkeypatch.delenv("TRUSTED_PROXY_IPS", raising=False)
    codes = [_signup(client, {"x-forwarded-for": f"198.51.100.{i}"}).status_code for i in range(SIGNUP_LIMIT + 1)]
    assert codes[:-1] == [303] * SIGNUP_LIMIT and codes[-1] == 429


def test_cf_connecting_ip_is_believed_only_from_a_trusted_proxy(client, monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "testclient")  # the TestClient's peer address
    headers = lambda i: {"cf-connecting-ip": "203.0.113.7", "x-forwarded-for": f"198.51.100.{i}"}
    codes = [_signup(client, headers(i)).status_code for i in range(SIGNUP_LIMIT + 1)]
    assert codes[-1] == 429  # one real address, however the forwarded header is rotated
    assert _signup(client, {"cf-connecting-ip": "203.0.113.8"}).status_code == 303  # a different shopper network


def test_cf_connecting_ip_from_an_untrusted_peer_is_ignored(client, monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "10.0.0.0/8")
    codes = [_signup(client, {"cf-connecting-ip": f"203.0.113.{i}"}).status_code for i in range(SIGNUP_LIMIT + 1)]
    assert codes[-1] == 429


def test_sign_up_needs_a_turnstile_token_when_turnstile_is_on(client, monkeypatch):
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "test-only-turnstile-secret")
    response = _signup(client)
    assert response.status_code == 400
    assert SESSION_COOKIE not in response.cookies


def test_a_turnstile_token_cloudflare_rejects_creates_no_account(client, monkeypatch):
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "test-only-turnstile-secret")
    monkeypatch.setattr("resolv.auth.edge.verify", lambda token, ip: False)
    assert _signup(client, **{"cf-turnstile-response": "bad"}).status_code == 400
    monkeypatch.setattr("resolv.auth.edge.verify", lambda token, ip: True)
    assert _signup(client, **{"cf-turnstile-response": "good"}).status_code == 303


def test_log_in_also_needs_turnstile_when_it_is_on(client, owner, monkeypatch):
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "test-only-turnstile-secret")
    monkeypatch.setattr("resolv.auth.edge.verify", lambda token, ip: token == "good")
    assert client.post("/login", json={"email": owner["email"], "password": owner["password"], "brand": "Phase One Co"}).status_code == 400
    assert client.post("/login", json={"email": owner["email"], "password": owner["password"],
                                       "cf-turnstile-response": "good"}).status_code == 200


def test_without_turnstile_configured_sign_up_still_works_locally(client, monkeypatch):
    monkeypatch.delenv("TURNSTILE_SECRET_KEY", raising=False)
    assert _signup(client).status_code == 303
