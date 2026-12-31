"""The home page shows the dashboard counts and the daily message allowance (M15)."""
from __future__ import annotations

import os
import uuid

os.environ.setdefault("OPS_PASSWORD", "test-ops-password")
os.environ.setdefault("OPS_SESSION_SECRET", "test-ops-secret")

import pytest
from fastapi.testclient import TestClient
from tests.registration_helpers import complete_registration

from controlplane.quota import _day
from db.models import DailyUsageRow, OwnerAccountRow
from db.session import SessionLocal, init_db
from gateway.main import app


@pytest.fixture
def owner():
    init_db()
    client = TestClient(app, follow_redirects=False)
    email = f"dash-{uuid.uuid4().hex[:8]}@example.test"
    assert complete_registration(client, email, "correct-horse", form=True).status_code == 303
    with SessionLocal() as db:
        tenant = db.query(OwnerAccountRow).filter(OwnerAccountRow.email == email).one().tenant_id
    return client, tenant


def _home(owner, used, monkeypatch):
    client, tenant = owner
    monkeypatch.setenv("DAILY_REQUEST_CAP", "10")
    if used:
        with SessionLocal() as db:
            db.add(DailyUsageRow(tenant_id=tenant, day=_day(), requests=used))
            db.commit()
    response = client.get("/app/home")
    assert response.status_code == 200
    return response.text


def test_home_shows_counts_and_allowance(owner, monkeypatch):
    page = _home(owner, 3, monkeypatch)
    for text in ("Live conversations", "Resolved", "Handed to your team", "All time",
                 "3 of 10", "7 left today", "00:00 UTC", "Test messages don't count"):
        assert text in page
    assert "data-quota-warning" not in page
    assert "older conversation" not in page


@pytest.mark.parametrize("used,expected", [
    (8, "80% of today's shopper messages are used"),
    (10, "Today's shopper messages are used up"),
])
def test_home_warns_near_and_at_the_limit(owner, monkeypatch, used, expected):
    page = _home(owner, used, monkeypatch)
    assert "data-quota-warning" in page and expected in page
