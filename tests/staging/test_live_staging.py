"""Live checks against the running staging app on real test accounts. Skipped unless STAGING=1.

    uv run python scripts/staging.py serve        (and worker, and your cloudflared tunnel)
    $env:STAGING=1; uv run pytest tests/staging -v

They talk to PUBLIC_APP_URL over https, the way an owner's browser does. The sign-up check leaves
one unverified sign-up (staging-check-...@example.test), and no account, in the staging database.
"""
import importlib.util
import os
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


@pytest.fixture
def web():
    if not BASE.startswith("https://"):
        pytest.fail("PUBLIC_APP_URL must be the https tunnel address in .env.staging")
    with httpx.Client(base_url=BASE, follow_redirects=False, timeout=20.0) as client:
        yield client


def test_app_is_up_on_the_public_address(web):
    reply = web.get("/health")
    assert reply.status_code == 200, reply.text


def test_console_needs_a_session(web):
    reply = web.get("/app/brand")
    assert reply.status_code == 303 and reply.headers["location"].startswith("/login?next=")


def test_login_page_shows_the_configured_sign_in_options(web):
    page = web.get("/login").text
    if ENV.get("RESOLV_GOOGLE_CLIENT_ID"):
        assert "/v1/auth/google/start" in page


def test_metrics_need_the_token(web):
    assert web.get("/metrics").status_code == 401
    reply = web.get("/metrics", headers={"Authorization": "Bearer " + ENV["METRICS_TOKEN"]})
    assert reply.status_code == 200


def test_a_post_from_another_site_is_refused(web):
    reply = web.post("/login", data={"email": "a@example.com", "password": "x"},
                     headers={"origin": "https://evil.example"})
    assert reply.status_code == 403


def test_google_sign_in_starts_with_pkce_and_our_redirect(web):
    if not ENV.get("RESOLV_GOOGLE_CLIENT_ID"):
        pytest.skip("Google sign-in not set up")
    reply = web.get("/v1/auth/google/start")
    assert reply.status_code in (302, 303, 307)
    target = urlsplit(reply.headers["location"])
    query = parse_qs(target.query)
    assert target.netloc == "accounts.google.com"
    assert query["client_id"] == [ENV["RESOLV_GOOGLE_CLIENT_ID"]]
    assert query["redirect_uri"] == [BASE + staging.GOOGLE_CALLBACK]
    assert query["code_challenge_method"] == ["S256"] and query["state"]


def test_sign_up_asks_for_the_emailed_code(web):
    # example.test never receives mail, so this stops at the code: finish a real sign-up by hand.
    email = f"staging-check-{uuid.uuid4().hex[:10]}@example.test"
    created = web.post("/signup", data={"email": email, "password": "staging-check-pass-1", "brand": "Staging Check Co"},
                       headers={"origin": BASE})
    assert created.status_code == 303 and created.headers["location"].startswith("/verify-email"), created.text
    assert web.get("/app").status_code == 303
