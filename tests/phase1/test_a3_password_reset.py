"""A3 reset password and F4 change password. The reset email goes through resolv.mail.send,
which the tests capture; nothing is sent."""
from __future__ import annotations

import re
import uuid

import pytest

from resolv.config import SESSION_COOKIE


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr("resolv.mail.send", lambda to, subject, text: sent.append({"to": to, "text": text}))
    return sent


def _token(mail):
    match = re.search(r"/reset-password\?token=([A-Za-z0-9_\-]{32,})", mail["text"])
    assert match, "the email must contain a /reset-password?token=... link"
    return match.group(1)


def test_forgot_password_gives_the_same_answer_for_any_email(client, owner, outbox):
    known = client.post("/forgot-password", json={"email": owner["email"]})
    unknown = client.post("/forgot-password", json={"email": f"no-{uuid.uuid4().hex[:8]}@brand.test"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()
    assert [mail["to"] for mail in outbox] == [owner["email"]]


def test_a_reset_link_sets_a_new_password_and_works_only_once(client, owner, outbox):
    client.post("/forgot-password", json={"email": owner["email"]})
    token = _token(outbox[-1])
    assert client.post("/reset-password", json={"token": token, "password": "brand-new-pass-1"}).status_code == 200
    client.cookies.clear()
    assert client.post("/login", json={"email": owner["email"], "password": "brand-new-pass-1"}).status_code == 200
    assert client.post("/login", json={"email": owner["email"], "password": owner["password"]}).status_code == 401
    again = client.post("/reset-password", json={"token": token, "password": "another-pass-22"})
    assert again.status_code == 400


def test_the_reset_page_says_when_a_link_is_dead(client):
    page = client.get("/reset-password", params={"token": "not-a-real-token"})
    assert page.status_code == 400 and "Send a new link" in page.text


def test_a_reset_link_older_than_an_hour_is_refused(client, owner, outbox, monkeypatch):
    client.post("/forgot-password", json={"email": owner["email"]})
    token = _token(outbox[-1])
    monkeypatch.setattr("resolv.auth.reset.TOKEN_TTL_SECONDS", -1)
    assert client.post("/reset-password", json={"token": token, "password": "brand-new-pass-1"}).status_code == 400


def test_resetting_the_password_ends_every_other_session(client, owner, outbox):
    client.post("/forgot-password", json={"email": owner["email"]})
    client.post("/reset-password", json={"token": _token(outbox[-1]), "password": "brand-new-pass-1"})
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE, owner["cookie"])
    page = client.get("/app/inbox", follow_redirects=False)
    assert page.status_code == 303 and page.headers["location"].startswith("/login")


def test_a_new_password_must_have_at_least_eight_characters(client, owner, outbox):
    client.post("/forgot-password", json={"email": owner["email"]})
    response = client.post("/reset-password", json={"token": _token(outbox[-1]), "password": "short"})
    assert response.status_code == 400


def test_without_smtp_the_reset_email_is_logged_locally(client, owner, monkeypatch, caplog):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    import logging

    with caplog.at_level(logging.INFO):
        assert client.post("/forgot-password", json={"email": owner["email"]}).status_code == 200
    assert "/reset-password?token=" in caplog.text


def test_change_password_needs_the_current_one(signed_in, owner):
    wrong = signed_in.post("/app/account/password", json={"current": "not-the-current", "new": "brand-new-pass-1"})
    assert wrong.status_code == 400
    ok = signed_in.post("/app/account/password", json={"current": owner["password"], "new": "brand-new-pass-1"})
    assert ok.status_code == 200


def test_changing_the_password_keeps_this_session_and_ends_the_others(client, owner):
    other = client.post("/login", json={"email": owner["email"], "password": owner["password"]})
    other_cookie = other.cookies.get(SESSION_COOKIE)
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE, owner["cookie"])
    assert client.post("/app/account/password",
                       json={"current": owner["password"], "new": "brand-new-pass-1"}).status_code == 200
    assert client.get("/app", follow_redirects=False).status_code == 200
    client.cookies.set(SESSION_COOKIE, other_cookie)
    assert client.get("/app", follow_redirects=False).status_code == 303


def test_in_production_without_smtp_the_link_never_reaches_the_log(client, owner, monkeypatch, caplog):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.setenv("APP_ENV", "production")
    import logging

    from resolv import mail

    with caplog.at_level(logging.INFO):
        mail.send(owner["email"], "Reset your Resolv password", "link: /reset-password?token=secret-token-value")
    assert "secret-token-value" not in caplog.text and "SMTP_HOST" in caplog.text
