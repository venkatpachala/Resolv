"""Sandbox chat panel: a typed message box beside the preset buttons."""
from __future__ import annotations

import os
import uuid

os.environ.setdefault("OPS_PASSWORD", "test-ops-password")
os.environ.setdefault("OPS_SESSION_SECRET", "test-ops-secret")

from fastapi.testclient import TestClient

from db.session import init_db
from gateway.main import app

client = TestClient(app)
init_db()


def _owner_cookie() -> str:
    email = f"sb-{uuid.uuid4().hex[:8]}@brand.test"
    created = client.post("/signup", data={"email": email, "password": "correct-horse"}, follow_redirects=False)
    assert created.status_code == 303
    return created.cookies.get("d2c_owner")


def test_sandbox_has_a_labelled_typed_message_form():
    page = client.get("/app/sandbox", cookies={"d2c_owner": _owner_cookie()})
    assert page.status_code == 200
    html = page.text
    assert 'for="sandbox-message"' in html and "Your message" in html
    assert '<textarea id="sandbox-message" name="message"' in html
    assert 'action="/app/sandbox/send" class="compose"' in html


def test_sandbox_keeps_presets_and_pilot_script_as_small_buttons():
    html = client.get("/app/sandbox", cookies={"d2c_owner": _owner_cookie()}).text
    for label in ("1. Damaged policy", "2. Damaged order", "3. Hold", "Run pilot script"):
        assert label in html
    assert html.count('class="small') >= 5  # Send + three presets + Run pilot script


def test_sandbox_needs_a_signed_in_owner():
    page = TestClient(app).get("/app/sandbox", follow_redirects=False)
    assert page.status_code == 303
    assert page.headers["location"] == "/login"
