"""Phase 1 (brand owner gets in) acceptance tests.

Two kinds of test live here:
- guards: behaviour that is right today and must stay right while Phase 1 changes auth;
- specs, marked ``not_built``: what Phase 1 must deliver. They are strict xfails, so they
  fail quietly now and turn the suite red the moment the feature works, which is the
  signal to delete the marker. The routes and seams they use are the Phase 1 contract in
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
from gateway.main import app

init_db()

PASSWORD = "correct-horse-battery"


@pytest.fixture(autouse=True)
def _fresh_auth_limits():
    from controlplane.ratelimit import reset_auth_limits

    reset_auth_limits()
    yield
    reset_auth_limits()


@pytest.fixture
def client():
    """A fresh cookie jar for every test."""
    return TestClient(app)


@pytest.fixture
def owner(client):
    """A brand owner who signed up with email and password."""
    email = f"p1-{uuid.uuid4().hex[:10]}@brand.test"
    created = client.post("/signup", data={"email": email, "password": PASSWORD}, follow_redirects=False)
    assert created.status_code == 303, created.text
    cookie = created.cookies.get("d2c_owner")
    assert cookie
    from identity.owner_session import read_owner

    client.cookies.clear()
    return {"email": email, "password": PASSWORD, "cookie": cookie, "tenant_id": read_owner(cookie)}
