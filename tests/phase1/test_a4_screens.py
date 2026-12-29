"""A4 session expired: the "logged out for security" screen, and the draft that survives it."""
from tests.phase1.conftest import log_out

EXPIRED = "logged out for security"


def test_a_dead_session_shows_the_security_screen_then_the_form(client):
    client.cookies.set("d2c_owner", "broken")
    sent = client.get("/app/brand", follow_redirects=False)
    assert sent.status_code == 303 and sent.headers["location"] == "/login?next=%2Fapp%2Fbrand&expired=1"
    page = client.get(sent.headers["location"]).text
    assert EXPIRED in page and "Your draft is kept." in page
    assert "data-restore-drafts" in page and "/_resolv/static/js/draft.js" in page
    assert 'href="/login?next=%2Fapp%2Fbrand"' in page
    assert "<h1>Welcome back</h1>" in client.get("/login?next=%2Fapp%2Fbrand").text


def test_someone_who_never_logged_in_just_sees_the_form(client):
    assert EXPIRED not in client.get("/app/brand").text


def test_logging_out_yourself_is_not_a_security_logout(signed_in):
    log_out(signed_in)
    assert EXPIRED not in signed_in.get("/login").text


def test_a_post_from_another_site_is_refused(client):
    reply = client.post("/login", data={"email": "a@brand.test", "password": "x"}, headers={"Origin": "https://evil.example"})
    assert reply.status_code == 403
