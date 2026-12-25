"""G2 error pages in the v3 style: 404 and 500, inside the console when logged in."""
from fastapi.testclient import TestClient

from resolv.app import app
from resolv.config import SESSION_COOKIE

BROWSER = {"accept": "text/html"}


def test_a_missing_page_logged_out(client):
    reply = client.get("/no-such-page", headers=BROWSER)
    assert reply.status_code == 404 and "We couldn't find that page." in reply.text.replace("&#39;", "'")
    assert 'href="/"' in reply.text and 'class="side"' not in reply.text


def test_a_missing_page_logged_in_keeps_the_console(signed_in):
    for path in ("/app/no-such-page", "/no-such-page"):
        reply = signed_in.get(path, headers=BROWSER)
        assert reply.status_code == 404 and 'class="side"' in reply.text and 'href="/app"' in reply.text


def test_api_callers_still_get_json(client):
    for headers in ({}, {"accept": "application/json"}):
        reply = client.get("/no-such-page", headers=headers)
        assert reply.status_code == 404 and reply.headers["content-type"].startswith("application/json")


def test_the_dev_error_route_shows_the_500_page(owner, monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    client = TestClient(app, raise_server_exceptions=False)
    out = client.get("/_resolv/dev/error", headers=BROWSER)
    assert out.status_code == 500 and "Something went wrong on our side." in out.text and 'class="side"' not in out.text
    client.cookies.set(SESSION_COOKIE, owner["cookie"])
    inside = client.get("/app/_dev/error", headers=BROWSER)
    assert inside.status_code == 500 and 'class="side"' in inside.text and "Try again" in inside.text


def test_the_500_page_only_claims_we_were_notified_when_we_were(monkeypatch):
    client = TestClient(app, raise_server_exceptions=False)
    monkeypatch.setenv("SENTRY_DSN", "")
    assert "notified" not in client.get("/_resolv/dev/error", headers=BROWSER).text


def test_the_dev_error_route_does_not_exist_in_production(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    client = TestClient(app, raise_server_exceptions=False)
    assert client.get("/_resolv/dev/error").status_code == 404
