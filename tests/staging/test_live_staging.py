"""Live checks against the running staging app on real test accounts. Skipped unless STAGING=1.

    uv run python scripts/staging.py serve        (and your cloudflared tunnel)
    $env:STAGING=1; uv run pytest tests/staging -v

They talk to PUBLIC_APP_URL over https, the way an owner's browser does. The sign-up journey
creates one throwaway account (staging-check-...@example.com) in the staging database.
"""
import importlib.util
import os
import re
import sys
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

if os.environ.get("STAGING") != "1":
    pytest.skip("live staging checks run only with STAGING=1", allow_module_level=True)

import httpx

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("staging", ROOT / "scripts" / "staging.py")
staging = importlib.util.module_from_spec(_spec)
sys.modules["staging"] = staging
_spec.loader.exec_module(staging)

ENV = staging.staging_env()
BASE = ENV.get("PUBLIC_APP_URL", "").rstrip("/")
TURNSTILE_TEST_SECRET = "1x0000000000000000000000000000000AA"  # Cloudflare's always-passes test secret
DUMMY_TOKEN = "XXXX.DUMMY.TOKEN.XXXX"


@pytest.fixture
def web():
    if not BASE.startswith("https://"):
        pytest.fail("PUBLIC_APP_URL must be the https tunnel address in .env.staging")
    with httpx.Client(base_url=BASE, follow_redirects=False, timeout=20.0) as client:
        yield client


def _metric(web, event, outcome) -> float:
    text = web.get("/metrics", headers={"Authorization": "Bearer " + ENV["METRICS_TOKEN"]}).text
    found = re.search(r'auth_events_total\{event="%s",outcome="%s"\} ([0-9.e+]+)' % (event, outcome), text)
    return float(found.group(1)) if found else 0.0


def test_app_is_up_on_the_public_address(web):
    reply = web.get("/health")
    assert reply.status_code == 200, reply.text


def test_console_needs_a_session(web):
    reply = web.get("/app/brand")
    assert reply.status_code == 303 and reply.headers["location"].startswith("/login?next=")
    assert web.get("/app/brand", headers={"accept": "application/json"}).status_code == 401


def test_login_page_shows_the_configured_sign_in_options(web):
    page = web.get("/login").text
    if ENV.get("TURNSTILE_SITE_KEY"):
        assert "challenges.cloudflare.com/turnstile" in page and ENV["TURNSTILE_SITE_KEY"] in page
    if ENV.get("GOOGLE_CLIENT_ID"):
        assert "/auth/google/start" in page


def test_metrics_need_the_token(web):
    assert web.get("/metrics").status_code == 401
    reply = web.get("/metrics", headers={"Authorization": "Bearer " + ENV["METRICS_TOKEN"]})
    assert reply.status_code == 200 and "auth_events" in reply.text


def test_a_post_from_another_site_is_refused(web):
    reply = web.post("/login", data={"email": "a@example.com", "password": "x"},
                     headers={"origin": "https://evil.example"})
    assert reply.status_code == 403


def test_turnstile_is_enforced_when_configured(web):
    if not ENV.get("TURNSTILE_SECRET_KEY"):
        pytest.skip("Turnstile not set up")
    before = _metric(web, "bot_check", "refused")
    reply = web.post("/login", data={"email": "nobody@example.com", "password": "wrong-password"})
    assert reply.status_code == 400
    assert _metric(web, "bot_check", "refused") == before + 1


def test_google_sign_in_starts_with_pkce_and_our_redirect(web):
    if not ENV.get("GOOGLE_CLIENT_ID"):
        pytest.skip("Google sign-in not set up")
    reply = web.get("/auth/google/start")
    assert reply.status_code in (302, 303, 307)
    target = urlsplit(reply.headers["location"])
    query = parse_qs(target.query)
    assert target.netloc == "accounts.google.com"
    assert query["client_id"] == [ENV["GOOGLE_CLIENT_ID"]]
    assert query["redirect_uri"] == [BASE + staging.GOOGLE_CALLBACK]
    assert query["code_challenge_method"] == ["S256"] and query["state"]


def test_sign_up_fill_brand_and_log_out(web):
    secret = ENV.get("TURNSTILE_SECRET_KEY", "")
    if secret and secret != TURNSTILE_TEST_SECRET:
        pytest.skip("real Turnstile keys block scripted sign-up; sign up by hand in the browser instead")
    email = f"staging-check-{uuid.uuid4().hex[:10]}@example.com"
    before = _metric(web, "signup", "ok")
    created = web.post("/signup", data={"email": email, "password": "staging-check-pass-1",
                                        "brand": "Staging Check Co", "cf-turnstile-response": DUMMY_TOKEN})
    assert created.status_code == 303 and created.headers["location"] == "/app/brand", created.text
    assert _metric(web, "signup", "ok") == before + 1
    saved = web.post("/app/brand", data={"name": "Staging Check Co", "website": "staging-check.example.com",
                                         "support_email": "help@staging-check.example.com", "colour": "#3F4D0F"},
                     headers={"origin": BASE})
    assert saved.status_code in (200, 303), saved.text
    home = web.get("/app")
    assert home.status_code == 200 and "Staging Check Co" in home.text
    assert web.post("/logout", headers={"origin": BASE}).status_code == 303
    assert web.get("/app").status_code == 303
