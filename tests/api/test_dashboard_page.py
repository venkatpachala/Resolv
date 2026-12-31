"""The home page shows the dashboard counts and the daily message allowance (M15)."""
from __future__ import annotations

import os
import uuid

os.environ.setdefault("OPS_PASSWORD", "test-ops-password")
os.environ.setdefault("OPS_SESSION_SECRET", "test-ops-secret")

import pytest
from fastapi.testclient import TestClient
from tests.registration_helpers import complete_registration

from controlplane.provenance import provenance_scope
from controlplane.quota import _day
from controlplane.tenant_context import use_tenant
from db.models import CaseRow, DailyUsageRow, OwnerAccountRow, SessionRow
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
    for text in ("Live conversations", "Resolved", "All time", "Escalated or with your team", "Current",
                 "3 of 10", "7 left today", "00:00 UTC", "isn't verified to count only shoppers"):
        assert text in page
    assert "Handed to your team" not in page and "Test messages don't count" not in page
    assert "data-quota-warning" not in page
    assert "older conversation" not in page


@pytest.mark.parametrize("used,expected", [
    (8, "80% of today's allowance has been used"),
    (9, "90% of today's allowance has been used"),
    (10, "Today's allowance is used up"),
    (12, "Today's allowance is used up"),
])
def test_home_warns_near_and_at_the_limit(owner, monkeypatch, used, expected):
    page = _home(owner, used, monkeypatch)
    assert "data-quota-warning" in page and expected in page


def _stat(page, label):
    return int(page.split(f"<span>{label}</span>", 1)[1].split('class="value">', 1)[1].split("<", 1)[0])


def _case(tenant, provenance="LIVE", escalated=False, status="open"):
    with provenance_scope(provenance), use_tenant(tenant), SessionLocal() as db:
        session_id = uuid.uuid4().hex
        db.add(SessionRow(session_id=session_id, tenant_id=tenant, customer_id="shopper", provenance=provenance))
        db.flush()
        db.add(CaseRow(case_id=uuid.uuid4().hex, session_id=session_id, tenant_id=tenant, customer_id="shopper",
                       escalated=escalated, status=status, provenance=provenance))
        db.commit()


def test_home_counts_live_cases_and_notes_those_of_unknown_origin(owner, monkeypatch):
    tenant = owner[1]
    _case(tenant)
    _case(tenant, escalated=True)
    _case(tenant, escalated=True, status="resolved")
    _case(tenant, "TEST", escalated=True, status="resolved")
    _case(tenant, "LEGACY", escalated=True)
    page = _home(owner, 0, monkeypatch)
    assert _stat(page, "Live conversations") == 3
    assert _stat(page, "Resolved") == 1
    assert _stat(page, "Escalated or with your team") == 2
    assert "1 older conversation of unknown origin is not counted." in page
