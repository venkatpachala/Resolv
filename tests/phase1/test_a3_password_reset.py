"""A3 reset password and F4 change password. The reset email goes through
controlplane.mail.send_email, which the tests capture; nothing is sent."""
from __future__ import annotations

import re
import uuid

import pytest

not_built = pytest.mark.xfail(strict=True, reason="Phase 1: not built yet. When this passes, delete the marker.")


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setenv("SMTP_HOST", "smtp.test")
    monkeypatch.setattr("controlplane.mail.send_email",
                        lambda to, subject, text="", sealed_text="": sent.append({"to": to, "text": text}))
    return sent


def _token(mail):
    match = re.search(r"/reset-password\?token=([A-Za-z0-9_\-]{32,})", mail["text"])
    assert match, "the email must contain a /reset-password?token=... link"
    return match.group(1)


@not_built
def test_forgot_password_gives_the_same_answer_for_any_email(client, owner, outbox):
    known = client.post("/forgot-password", json={"email": owner["email"]})
    unknown = client.post("/forgot-password", json={"email": f"no-{uuid.uuid4().hex[:8]}@brand.test"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()
    assert [mail["to"] for mail in outbox] == [owner["email"]]


@not_built
def test_a_reset_link_sets_a_new_password_and_works_only_once(client, owner, outbox):
    client.post("/forgot-password", json={"email": owner["email"]})
    token = _token(outbox[-1])
    assert client.post("/reset-password", json={"token": token, "password": "brand-new-pass-1"}).status_code == 200
    assert client.post("/login", json={"email": owner["email"], "password": "brand-new-pass-1"}).status_code == 200
    assert client.post("/login", json={"email": owner["email"], "password": owner["password"]}).status_code == 401
    again = client.post("/reset-password", json={"token": token, "password": "another-pass-22"})
    assert again.status_code == 400


@not_built
def test_a_reset_link_older_than_an_hour_is_refused(client, owner, outbox, monkeypatch):
    client.post("/forgot-password", json={"email": owner["email"]})
    token = _token(outbox[-1])
    monkeypatch.setattr("identity.password_reset.TOKEN_TTL_SECONDS", -1)
    assert client.post("/reset-password", json={"token": token, "password": "brand-new-pass-1"}).status_code == 400


@not_built
def test_resetting_the_password_ends_every_other_session(client, owner, outbox):
    client.post("/forgot-password", json={"email": owner["email"]})
    client.post("/reset-password", json={"token": _token(outbox[-1]), "password": "brand-new-pass-1"})
    client.cookies.clear()
    page = client.get("/app/inbox", cookies={"d2c_owner": owner["cookie"]}, follow_redirects=False)
    assert page.status_code == 303 and page.headers["location"].startswith("/login")


@not_built
def test_a_new_password_must_have_at_least_eight_characters(client, owner, outbox):
    client.post("/forgot-password", json={"email": owner["email"]})
    response = client.post("/reset-password", json={"token": _token(outbox[-1]), "password": "short"})
    assert response.status_code == 400


@not_built
def test_change_password_needs_the_current_one(client, owner):
    response = client.post("/app/account/password", cookies={"d2c_owner": owner["cookie"]},
                           json={"current": "not-the-current", "new": "brand-new-pass-1"})
    assert response.status_code == 400
    ok = client.post("/app/account/password", cookies={"d2c_owner": owner["cookie"]},
                     json={"current": owner["password"], "new": "brand-new-pass-1"})
    assert ok.status_code == 200
