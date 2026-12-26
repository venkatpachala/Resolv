"""A4 session expired: the "logged out for security" screen, and the draft that survives it."""
from pathlib import Path

from resolv.config import SESSION_COOKIE

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = "/_resolv/static/js/draft.js"
TITLE = "You&#39;ve been logged out for security."


def _browser_drops_the_cookie(client, response):
    """The reply must delete the session cookie; a cookie the test set by hand has to be dropped by hand."""
    assert any(h.startswith(f"{SESSION_COOKIE}=") and "Max-Age=0" in h for h in response.headers.get_list("set-cookie"))
    client.cookies.clear()


def test_a_dead_session_shows_the_security_screen_then_the_form(client, owner):
    client.cookies.set(SESSION_COOKIE, owner["cookie"][:-2] + "xx")
    page = client.get("/login?next=%2Fapp%2Fbrand")
    assert page.status_code == 200 and "You've been logged out for security." in page.text
    assert 'href="/login?next=%2Fapp%2Fbrand"' in page.text and "Your draft is kept." in page.text
    assert "data-restore-drafts" in page.text and SCRIPT in page.text
    _browser_drops_the_cookie(client, page)
    again = client.get("/login?next=%2Fapp%2Fbrand")
    assert "<h1>Welcome back</h1>" in again.text


def test_someone_who_never_logged_in_just_sees_the_form(client):
    assert "logged out for security" not in client.get("/login?next=%2Fapp").text


def test_logging_out_yourself_is_not_a_security_logout(signed_in):
    _browser_drops_the_cookie(signed_in, signed_in.post("/logout", follow_redirects=False))
    assert "logged out for security" not in signed_in.get("/login").text


def test_saving_a_form_after_expiry_leads_to_log_in_not_raw_json(signed_in, monkeypatch):
    monkeypatch.setattr("resolv.auth.sessions.TTL_SECONDS", -1)
    reply = signed_in.post("/app/brand", data={"name": "x"}, follow_redirects=False,
                           headers={"accept": "text/html", "referer": "http://testserver/app/brand"})
    assert reply.status_code == 303 and reply.headers["location"] == "/login?next=%2Fapp%2Fbrand"


def test_a_foreign_referer_is_not_followed(signed_in, monkeypatch):
    monkeypatch.setattr("resolv.auth.sessions.TTL_SECONDS", -1)
    reply = signed_in.post("/app/brand", data={"name": "x"}, follow_redirects=False,
                           headers={"accept": "text/html", "referer": "https://evil.example/elsewhere"})
    assert reply.headers["location"] == "/login?next=%2Fapp"


def test_both_consoles_keep_drafts(signed_in):
    assert SCRIPT in signed_in.get("/app/brand").text
    assert SCRIPT in (ROOT / "gateway/templates/app_base.html").read_text(encoding="utf-8")
    assert signed_in.get(SCRIPT).status_code == 200
