"""A1, A2, A4, A5: sign up, log in, session expired, log out (email and password)."""
from __future__ import annotations

import time
import uuid

import pytest

not_built = pytest.mark.xfail(strict=True, reason="Phase 1: not built yet. When this passes, delete the marker.")


def _login(client, email, password, **extra):
    return client.post("/login", data={"email": email, "password": password, **extra}, follow_redirects=False)


# ---- guards: right today, must stay right -------------------------------------------------

def test_wrong_password_and_unknown_email_get_the_same_answer(client, owner):
    wrong_password = client.post("/login", json={"email": owner["email"], "password": "not-it-at-all"})
    unknown_email = client.post("/login", json={"email": f"nobody-{uuid.uuid4().hex[:8]}@brand.test",
                                                "password": "not-it-at-all"})
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_owner_cookie_is_http_only_and_same_site_lax(client):
    created = client.post("/signup", data={"email": f"c-{uuid.uuid4().hex[:8]}@brand.test",
                                           "password": "correct-horse-battery"}, follow_redirects=False)
    header = created.headers["set-cookie"].lower()
    assert "d2c_owner=" in header and "httponly" in header and "samesite=lax" in header


def test_a_tampered_cookie_is_treated_as_logged_out(client, owner):
    forged = owner["cookie"].replace(owner["tenant_id"], "someoneelse", 1)
    page = client.get("/app/inbox", cookies={"d2c_owner": forged}, follow_redirects=False)
    assert page.status_code == 303 and page.headers["location"].startswith("/login")


@pytest.mark.parametrize("target", ["https://evil.example/app", "//evil.example", "/\\evil.example",
                                    "javascript:alert(1)", "http:/evil.example"])
def test_login_never_sends_the_owner_to_another_site(client, owner, target):
    response = _login(client, owner["email"], owner["password"], next=target)
    assert response.status_code == 303
    assert response.headers["location"] == "/app/inbox"


# ---- specs: Phase 1 delivers these ---------------------------------------------------------

@not_built
def test_the_sixth_attempt_after_five_failures_is_locked_even_with_the_right_password(client, owner):
    for _ in range(5):
        assert _login(client, owner["email"], "wrong-password-x").status_code == 401
    assert _login(client, owner["email"], owner["password"]).status_code == 429


@not_built
def test_a_locked_unknown_email_looks_the_same_as_a_locked_real_one(client, owner):
    ghost = f"ghost-{uuid.uuid4().hex[:8]}@brand.test"
    for email in (owner["email"], ghost):
        for _ in range(5):
            _login(client, email, "wrong-password-x")
    real = client.post("/login", json={"email": owner["email"], "password": "wrong-password-x"})
    fake = client.post("/login", json={"email": ghost, "password": "wrong-password-x"})
    assert real.status_code == fake.status_code == 429
    assert real.json() == fake.json()


@not_built
def test_locking_one_account_does_not_lock_another(client, owner):
    for _ in range(5):
        _login(client, owner["email"], "wrong-password-x")
    other = f"other-{uuid.uuid4().hex[:8]}@brand.test"
    assert client.post("/signup", data={"email": other, "password": "correct-horse-battery"},
                       follow_redirects=False).status_code == 303
    client.cookies.clear()
    assert _login(client, owner["email"], owner["password"]).status_code == 429
    assert _login(client, other, "correct-horse-battery").status_code == 303


@not_built
def test_log_out_ends_the_session_on_the_server(client, owner):
    old = owner["cookie"]
    assert client.get("/app/inbox", cookies={"d2c_owner": old}, follow_redirects=False).status_code == 200
    client.post("/logout", cookies={"d2c_owner": old}, follow_redirects=False)
    client.cookies.clear()
    again = client.get("/app/inbox", cookies={"d2c_owner": old}, follow_redirects=False)
    assert again.status_code == 303 and again.headers["location"].startswith("/login")


@not_built
def test_an_expired_session_goes_to_log_in_and_remembers_the_page(client, owner):
    from identity.owner_session import TTL_SECONDS, issue_owner_token

    stale = issue_owner_token(owner["tenant_id"], now=int(time.time()) - TTL_SECONDS - 60)
    page = client.get("/app/knowledge", cookies={"d2c_owner": stale}, follow_redirects=False)
    assert page.status_code == 303
    assert page.headers["location"] == "/login?next=%2Fapp%2Fknowledge"


@not_built
def test_after_log_in_the_owner_lands_on_the_page_they_asked_for(client, owner):
    response = _login(client, owner["email"], owner["password"], next="/app/knowledge")
    assert response.status_code == 303
    assert response.headers["location"] == "/app/knowledge"


@not_built
def test_json_log_in_tells_the_web_app_where_to_go(client, owner):
    response = client.post("/login", json={"email": owner["email"], "password": owner["password"],
                                           "next": "/app/knowledge"})
    assert response.status_code == 200
    assert response.json()["next"] == "/app/knowledge"
