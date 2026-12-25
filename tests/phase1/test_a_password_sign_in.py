"""A1, A2, A4, A5: sign up, log in, session expired, log out (email and password)."""
from __future__ import annotations

import uuid

import pytest

from resolv.config import SESSION_COOKIE


def _login(client, email, password, **extra):
    return client.post("/login", data={"email": email, "password": password, **extra}, follow_redirects=False)


def test_sign_up_lands_on_brand_details_with_a_session(client):
    created = client.post("/signup", data={"email": f"s-{uuid.uuid4().hex[:8]}@brand.test",
                                           "password": "correct-horse-battery", "brand": "New Co"},
                          follow_redirects=False)
    assert created.status_code == 303 and created.headers["location"] == "/app/brand"
    assert created.cookies.get(SESSION_COOKIE)


def test_sign_up_refuses_a_short_password_and_a_used_email(client, owner):
    short = client.post("/signup", json={"email": f"s-{uuid.uuid4().hex[:8]}@brand.test", "password": "short", "brand": "Phase One Co"})
    taken = client.post("/signup", json={"email": owner["email"], "password": "correct-horse-battery", "brand": "Phase One Co"})
    assert short.status_code == taken.status_code == 400
    assert SESSION_COOKIE not in short.cookies and SESSION_COOKIE not in taken.cookies


def test_wrong_password_and_unknown_email_get_the_same_answer(client, owner):
    wrong_password = client.post("/login", json={"email": owner["email"], "password": "not-it-at-all"})
    unknown_email = client.post("/login", json={"email": f"nobody-{uuid.uuid4().hex[:8]}@brand.test",
                                                "password": "not-it-at-all"})
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_the_session_cookie_is_http_only_and_same_site_lax(client):
    created = client.post("/signup", data={"email": f"c-{uuid.uuid4().hex[:8]}@brand.test",
                                           "password": "correct-horse-battery", "brand": "Phase One Co"}, follow_redirects=False)
    header = created.headers["set-cookie"].lower()
    assert f"{SESSION_COOKIE}=" in header and "httponly" in header and "samesite=lax" in header


def test_a_tampered_cookie_is_treated_as_logged_out(client, owner):
    client.cookies.set(SESSION_COOKIE, owner["cookie"][:-2] + "xx")
    page = client.get("/app/inbox", follow_redirects=False)
    assert page.status_code == 303 and page.headers["location"].startswith("/login")


@pytest.mark.parametrize("target", ["https://evil.example/app", "//evil.example", "/\\evil.example",
                                    "javascript:alert(1)", "http:/evil.example", "/elsewhere"])
def test_login_never_sends_the_owner_to_another_site(client, owner, target):
    response = _login(client, owner["email"], owner["password"], next=target)
    assert response.status_code == 303
    assert response.headers["location"] == "/app"


def test_the_sixth_attempt_after_five_failures_is_locked_even_with_the_right_password(client, owner):
    for _ in range(5):
        assert _login(client, owner["email"], "wrong-password-x").status_code == 401
    assert _login(client, owner["email"], owner["password"]).status_code == 429


def test_a_locked_unknown_email_looks_the_same_as_a_locked_real_one(client, owner):
    ghost = f"ghost-{uuid.uuid4().hex[:8]}@brand.test"
    for email in (owner["email"], ghost):
        for _ in range(5):
            _login(client, email, "wrong-password-x")
    real = client.post("/login", json={"email": owner["email"], "password": "wrong-password-x"})
    fake = client.post("/login", json={"email": ghost, "password": "wrong-password-x"})
    assert real.status_code == fake.status_code == 429
    assert real.json() == fake.json()


def test_locking_one_account_does_not_lock_another(client, owner):
    for _ in range(5):
        _login(client, owner["email"], "wrong-password-x")
    other = f"other-{uuid.uuid4().hex[:8]}@brand.test"
    assert client.post("/signup", data={"email": other, "password": "correct-horse-battery", "brand": "Phase One Co"},
                       follow_redirects=False).status_code == 303
    client.cookies.clear()
    assert _login(client, owner["email"], owner["password"]).status_code == 429
    assert _login(client, other, "correct-horse-battery").status_code == 303


def test_a_good_log_in_clears_earlier_failures(client, owner):
    for _ in range(4):
        _login(client, owner["email"], "wrong-password-x")
    assert _login(client, owner["email"], owner["password"]).status_code == 303
    for _ in range(4):
        _login(client, owner["email"], "wrong-password-x")
    assert _login(client, owner["email"], owner["password"]).status_code == 303


def test_log_out_ends_the_session_on_the_server(signed_in, owner):
    assert signed_in.get("/app/inbox", follow_redirects=False).status_code == 200
    signed_in.post("/logout", follow_redirects=False)
    signed_in.cookies.set(SESSION_COOKIE, owner["cookie"])  # a copy of the old cookie kept somewhere
    again = signed_in.get("/app/inbox", follow_redirects=False)
    assert again.status_code == 303 and again.headers["location"].startswith("/login")


def test_an_expired_session_goes_to_log_in_and_remembers_the_page(signed_in, monkeypatch):
    monkeypatch.setattr("resolv.auth.sessions.TTL_SECONDS", -1)
    page = signed_in.get("/app/knowledge", follow_redirects=False)
    assert page.status_code == 303
    assert page.headers["location"] == "/login?next=%2Fapp%2Fknowledge"


def test_an_expired_session_on_a_json_call_gets_401(signed_in, monkeypatch):
    monkeypatch.setattr("resolv.auth.sessions.TTL_SECONDS", -1)
    assert signed_in.post("/app/brand", json={"name": "x"}).status_code == 401


def test_after_log_in_the_owner_lands_on_the_page_they_asked_for(client, owner):
    response = _login(client, owner["email"], owner["password"], next="/app/knowledge")
    assert response.status_code == 303
    assert response.headers["location"] == "/app/knowledge"


def test_json_log_in_tells_the_web_app_where_to_go(client, owner):
    response = client.post("/login", json={"email": owner["email"], "password": owner["password"],
                                           "next": "/app/knowledge"})
    assert response.status_code == 200
    assert response.json()["next"] == "/app/knowledge"


def test_a_signed_in_owner_opening_log_in_is_not_bounced_into_the_app(signed_in, owner):
    """A redirect here would trap the browser's Back button in the console."""
    for path, console in (("/login", "/app"), ("/login?next=/app/knowledge", "/app/knowledge"),
                          ("/login?next=https://evil.example", "/app")):
        page = signed_in.get(path, follow_redirects=False)
        assert page.status_code == 200 and owner["email"] in page.text, path
        assert f'href="{console}">Open console</a>' in page.text and 'href="/"' in page.text, path


def test_attempts_older_than_a_day_are_cleared(client, owner):
    from datetime import datetime, timedelta

    from db.session import SessionLocal
    from resolv.models import AttemptRow

    with SessionLocal() as db:
        db.add(AttemptRow(key="login-fail:stale@brand.test", at=datetime.utcnow() - timedelta(days=2)))
        db.commit()
    _login(client, owner["email"], "wrong-password-x")
    with SessionLocal() as db:
        assert db.query(AttemptRow).filter(AttemptRow.key == "login-fail:stale@brand.test").count() == 0
