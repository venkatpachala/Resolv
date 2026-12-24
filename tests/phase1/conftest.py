"""Phase 1 (brand owner gets in) acceptance tests, run against the new app in ``resolv/``.

Two kinds of test live here:
- guards: behaviour that must stay right while Phase 1 grows;
- specs, marked ``not_built``: what is still to come. They are strict xfails, so they fail
  quietly and turn the suite red the moment the feature works, which is the signal to delete
  the marker. The routes and seams they use are the Phase 1 contract in
  docs/plans/phase-1-tracker.md; change both together.
"""
from __future__ import annotations

import os
import uuid

os.environ.setdefault("OPS_PASSWORD", "test-ops-password")
os.environ.setdefault("OPS_SESSION_SECRET", "test-ops-secret")

import pytest
from fastapi.testclient import TestClient

from db.session import init_db
from resolv.app import app
from resolv.config import SESSION_COOKIE

init_db()

PASSWORD = "correct-horse-battery"


@pytest.fixture(autouse=True)
def _fresh_auth_limits():
    from resolv.auth.limits import reset_all

    reset_all()
    yield
    reset_all()


@pytest.fixture
def client():
    """A fresh cookie jar for every test."""
    return TestClient(app)


@pytest.fixture
def owner(client):
    """A brand owner who signed up with email and password. ``cookie`` is their Resolv session."""
    email = f"p1-{uuid.uuid4().hex[:10]}@brand.test"
    created = client.post("/signup", data={"email": email, "password": PASSWORD, "brand": "Phase One Co"},
                          follow_redirects=False)
    assert created.status_code == 303, created.text
    cookie = created.cookies.get(SESSION_COOKIE)
    assert cookie
    from resolv.auth.sessions import read

    client.cookies.clear()
    return {"email": email, "password": PASSWORD, "cookie": cookie, "tenant_id": read(cookie).tenant_id}


@pytest.fixture
def signed_in(client, owner):
    """The same client, now carrying the owner's session cookie."""
    client.cookies.set(SESSION_COOKIE, owner["cookie"])
    return client
