"""Profile contracts, tenant boundaries and setup eligibility in the gateway."""

from datetime import datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from controlplane.keys import ensure_tenant, issue_key
from controlplane.tenant_context import use_tenant
from db.models import PlatformTenantRow, SecuritySessionRow
from db.session import SessionLocal, init_db
from gateway.main import app
from identity.security_sessions import digest
from identity.session import create_customer_session
from tests.registration_helpers import complete_registration


SETTINGS = "/v1/desk/settings"
PROFILE = {
    "brand_name": "Juniper Market", "website_url": "https://juniper.example",
    "support_email": "care@juniper.example",
}


def _key(tenant, role="supervisor"):
    _, key = issue_key(tenant, role=role, mode="test")
    return {"Authorization": "Bearer " + key}


@pytest.fixture
def tenant():
    init_db()
    name = "batch2_" + uuid4().hex[:12]
    ensure_tenant(name, "Fixture Brand")
    return name, _key(name)


def test_settings_owner_supervisor_and_shopper_authentication(monkeypatch, tenant):
    monkeypatch.setenv("PUBLIC_APP_URL", "https://example.test")
    tenant_id, supervisor = tenant
    no_session = TestClient(app, base_url="https://example.test", follow_redirects=False)
    missing = no_session.get(SETTINGS)
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "SESSION_REQUIRED"
    assert missing.json()["detail"] == "Owner session or supervisor API key required"
    assert no_session.get(SETTINGS, headers=supervisor).status_code == 200
    assert no_session.get(SETTINGS, headers=_key(tenant_id, "widget")).status_code == 403
    shopper = create_customer_session(tenant_id, "batch2-synthetic-shopper")
    no_session.cookies.set("d2c_session", shopper.id)
    assert no_session.get(SETTINGS).status_code == 401

    owner = TestClient(app, base_url="https://example.test", follow_redirects=False)
    address = uuid4().hex + "@example.test"
    password = uuid4().hex
    signup = complete_registration(owner, address, password)
    own_tenant = signup.json()["tenant_id"]
    session = owner.get("/v1/auth/session")
    assert session.status_code == 200 and session.json()["tenant_id"] == own_tenant
    assert owner.put(SETTINGS, json=PROFILE).status_code == 200
    assert owner.get(SETTINGS + "?tenant_id=" + tenant_id).json()["brand_name"] == PROFILE["brand_name"]
    assert owner.put(SETTINGS, json={"tenant_id": tenant_id, "brand_name": "Other"}).status_code == 422
    assert no_session.get(SETTINGS, headers=supervisor).json()["brand_name"] == "Fixture Brand"
    assert owner.get(SETTINGS, headers={"Authorization": "Session " + shopper.id}).status_code == 401

    # Both status and envelope remain stable after legitimate session invalidation.
    with SessionLocal() as db:
        session_row = db.get(SecuritySessionRow, digest(owner.cookies["d2c_owner"]))
        session_row.expires_at = datetime.utcnow() - timedelta(seconds=1)
        db.commit()
    assert owner.get("/v1/auth/session").status_code == owner.get(SETTINGS).status_code == 401
    assert owner.post("/login", json={"email": address, "password": password}).status_code == 200
    assert owner.get(SETTINGS).status_code == 200
    old = owner.cookies["d2c_owner"]
    assert owner.post("/logout").status_code == 303
    owner.cookies.set("d2c_owner", old)
    assert owner.get("/v1/auth/session").status_code == owner.get(SETTINGS).status_code == 401


@pytest.mark.parametrize(
    "invalid",
    [
        {"brand_name": "   "},
        {"website_url": "http://brand.example"},
        {"website_url": "https://user@brand.example"},
        {"website_url": "https://brand.example:0"},
        {"website_url": "https://brand name.example"},
        {"support_email": "care@invalid"},
        {"timezone": "Example/Unknown"},
        {"widget_accent_colour": "#12G456"},
        {"widget_position": "left"},
        {"widget_greeting": "a" * 141},
        {"support_hours": "a" * 257},
        {"tone": "a" * 257},
    ],
)
def test_invalid_profile_leaves_committed_values_untouched(tenant, invalid):
    _, staff = tenant
    client = TestClient(app)
    assert client.put(SETTINGS, headers=staff, json=PROFILE).status_code == 200
    saved = client.get(SETTINGS, headers=staff).json()
    assert client.put(SETTINGS, headers=staff, json=invalid).status_code == 422
    assert client.get(SETTINGS, headers=staff).json() == saved


def test_partial_update_preserves_private_contract_and_historical_eligibility(tenant):
    tenant_id, staff = tenant
    legacy = {
        "brand_settings": {"brand_name": "Fixture Brand", "support_email": "help@brand.example"},
        "tenant_contract": {
            "brand": "Fixture Brand", "tone": "Concise",
            "limits": {"auto_refund_max": 2.5, "manager_refund_max": 9, "live_refund_cap_inr": 11},
            "versions": {"agent": "baseline", "policy_pack": "kept", "knowledge_snapshot": "kept"},
            "auth": {"intents": {"refund": "verified"}}, "custom_extension": {"version": 1},
        },
        "setup_progress": {"installation_skipped": True},
        "policy_assistant_active": False,
        "automations": {"refund": False},
    }
    with use_tenant(tenant_id), SessionLocal() as db:
        db.add(PlatformTenantRow(tenant_id=tenant_id, config_json=legacy))
        db.commit()
    client = TestClient(app)
    assert client.get("/v1/desk/setup", headers=staff).json()["profile_saved"]
    accepted = client.put(SETTINGS, headers=staff, json={"widget_accent_colour": "#abcdef", "expected_revision": 0})
    assert accepted.json() == {"ok": True, "revision": 1}
    with use_tenant(tenant_id), SessionLocal() as db:
        state = db.get(PlatformTenantRow, tenant_id).config_json
        assert state.pop("profile_revision") == 1
        assert state["brand_settings"].pop("widget_accent_colour") == "#ABCDEF"
        assert state == legacy
    assert client.get("/v1/desk/setup", headers=staff).json()["profile_saved"]
    denied = client.put(SETTINGS, headers=staff, json={"widget_position": "bottom_left", "expected_revision": 0})
    assert denied.status_code == 409
    assert client.get(SETTINGS, headers=staff).json()["widget_position"] == "bottom_right"
    assert client.put(SETTINGS, headers=staff, json={"manager_refund_max": "2.49"}).status_code == 400


def test_new_profile_requirements_and_committed_widget_projection(tenant):
    tenant_id, staff = tenant
    client = TestClient(app)
    assert client.put(SETTINGS, headers=staff, json={"brand_name": " Partial "}).status_code == 200
    state = client.get("/v1/desk/setup", headers=staff).json()
    assert state["current_step"] == "brand" and not state["profile_saved"] and not state["completed"]
    denied = client.put("/v1/desk/setup", headers=staff, json={"skip_installation": True})
    assert denied.status_code == 409
    assert client.post("/v1/desk/activation", headers=staff, json={"enabled": True}).status_code == 409
    changes = {
        **PROFILE,
        "website_url": "JUNIPER.example:443/about",
        "widget_greeting": "<b>Our daily offers</b>",
        "widget_accent_colour": "#86ABc1",
        "widget_position": "bottom_left",
        "support_hours": "Weekdays, 9:00–17:00",
        "timezone": "Asia/Kolkata",
        "tone": "Warm and concise",
        "expected_revision": 1,
    }
    assert client.put(SETTINGS, headers=staff, json=changes).json()["revision"] == 2
    state = client.get("/v1/desk/setup", headers=staff).json()
    assert state["current_step"] == "policies" and state["profile_saved"]
    assert state["installation_state"] == "not_checked" and not state["completed"]
    saved = client.get(SETTINGS, headers=staff)
    assert saved.headers["cache-control"] == "no-store"
    assert saved.json()["website_url"] == "https://juniper.example/about"
    public = client.get(f"/w/{tenant_id}/config").json()
    assert public == {
        "tenant_id": tenant_id, "display_name": PROFILE["brand_name"], "support_email": PROFILE["support_email"],
        "support_hours": changes["support_hours"], "timezone": changes["timezone"], "greeting": changes["widget_greeting"],
        "accent_colour": "#86ABC1", "position": "bottom_left", "state": "not_active",
        "answer_delivery": "buffered", "max_message_characters": 1000,
    }


def test_invalid_persisted_new_profile_does_not_complete_setup(tenant):
    tenant_id, staff = tenant
    client = TestClient(app)
    assert client.put(SETTINGS, headers=staff, json=PROFILE).status_code == 200
    with use_tenant(tenant_id), SessionLocal() as db:
        row = db.get(PlatformTenantRow, tenant_id)
        state = dict(row.config_json)
        state["brand_settings"] = {**state["brand_settings"], "website_url": "https://user@shop.example"}
        row.config_json = state
        db.commit()
    state = client.get("/v1/desk/setup", headers=staff).json()
    assert state["current_step"] == "brand" and not state["profile_saved"]
    assert "PROFILE_REQUIRED" in state["blockers"]


def test_dashboard_observed_cases_and_utc_quota(tenant, monkeypatch):
    from controlplane.provenance import provenance_scope
    from controlplane.quota import _day
    from db.models import CaseRow, DailyUsageRow, InteractionRow, SessionRow

    tenant_id, staff = tenant
    client = TestClient(app)
    monkeypatch.setenv("DAILY_REQUEST_CAP", "10")
    path = "/v1/desk/dashboard"
    keys = ("total_live_conversations", "resolved_conversations", "human_handoff_conversations",
            "bot_handled_conversations", "needs_you", "legacy_conversations_excluded", "test_interactions")
    def counts():
        response = client.get(path, headers=staff)
        assert response.status_code == 200
        data = response.json()
        return tuple(data[key] for key in keys)
    assert counts() == (0, 0, 0, 0, 0, 0, 0)
    other_id = "other_" + uuid4().hex[:12]
    ensure_tenant(other_id, "Other fixture")
    case_ids = []
    for owner, provenance, escalated in (
        (tenant_id, "LIVE", False), (tenant_id, "LIVE", True), (tenant_id, "LIVE", False),
        (tenant_id, "TEST", False), (tenant_id, "LEGACY", True), (other_id, "LIVE", True),
    ):
        with provenance_scope(provenance), use_tenant(owner), SessionLocal() as db:
            session_id, case_id = uuid4().hex, uuid4().hex
            db.add(SessionRow(session_id=session_id, tenant_id=owner, customer_id="shopper", provenance=provenance))
            db.flush()
            db.add(CaseRow(case_id=case_id, session_id=session_id, tenant_id=owner, customer_id="shopper",
                           escalated=escalated, provenance=provenance))
            db.flush()
            if provenance == "TEST":
                db.add(InteractionRow(interaction_id=uuid4().hex, conversation_id=session_id, case_id=case_id,
                                      tenant_id=owner, customer_id="shopper", provenance="TEST"))
            db.commit()
            case_ids.append(case_id)
    assert counts() == (3, 0, 1, 2, 1, 1, 1)
    assert client.post(f"/v1/desk/cases/{case_ids[2]}/reply", headers=staff, json={"body": "Synthetic reply"}).status_code == 200
    assert counts() == (3, 0, 2, 1, 2, 1, 1)
    assert client.post(f"/v1/desk/cases/{case_ids[1]}/action", headers=staff, json={"action": "resolve"}).status_code == 200
    assert counts() == (3, 1, 2, 1, 1, 1, 1)
    assert client.post(f"/v1/desk/cases/{case_ids[2]}/action", headers=staff, json={"action": "release"}).status_code == 200
    assert counts() == (3, 1, 1, 2, 0, 1, 1)

    for usage, warning in ((0, "normal"), (7, "normal"), (8, "warning"), (9, "warning"),
                           (10, "limit_reached"), (12, "limit_reached")):
        with use_tenant(tenant_id), SessionLocal() as db:
            row = db.scalar(select(DailyUsageRow).where(DailyUsageRow.tenant_id == tenant_id, DailyUsageRow.day == _day()))
            if row is None:
                row = DailyUsageRow(tenant_id=tenant_id, day=_day())
                db.add(row)
            row.requests = usage
            db.commit()
        result = client.get(path, headers=staff).json()
        assert result["daily_usage"] == usage and result["daily_limit"] == 10
        assert result["remaining"] == max(0, 10 - usage)
        assert result["percentage_consumed"] == usage * 10 and result["warning_state"] == warning
        assert result["historical_usage_provenance"] == "unverified"
        assert result["usage_basis"] == "existing_daily_request_counter"
        assert result["policy_coverage"] == {"status": "not_evaluated"}


def test_public_widget_projection_pause_and_validation(tenant):
    from gateway.contracts import TestMessage

    tenant_id, staff = tenant
    visitor = TestClient(app)
    config = f"/w/{tenant_id}/config"
    for unsupported in ("/w/no-such-brand/config", "/w/%3Cinvalid%3E/config"):
        assert visitor.get(unsupported).status_code == 404
    assert visitor.get(config).json()["state"] == "not_active"
    assert visitor.put(SETTINGS, headers=staff, json={
        **PROFILE, "brand_name": "  Marché <Market>  ", "widget_greeting": "<script>example</script>",
    }).status_code == 200
    public = visitor.get(config).json()
    assert public["display_name"] == "Marché <Market>"
    assert public["greeting"] == "<script>example</script>"
    assert public["support_email"] == PROFILE["support_email"]
    assert public["answer_delivery"] == "buffered"
    assert public["max_message_characters"] == TestMessage.model_json_schema()["properties"]["message"]["maxLength"]
    assert set(public) == {"tenant_id", "display_name", "support_email", "support_hours", "timezone",
                           "greeting", "accent_colour", "position", "state", "answer_delivery", "max_message_characters"}
    assert visitor.post("/v1/desk/pause", headers=staff, json={"paused": True, "reason": "merchant_request"}).status_code == 200
    assert visitor.get(config).json()["state"] == "paused"
    assert visitor.post("/v1/desk/pause", headers=staff, json={"paused": False, "reason": "merchant_request"}).status_code == 200
    assert visitor.get(config).json()["state"] == "not_active"

    before = visitor.get(SETTINGS, headers=staff).json()
    for bad in ({"brand_name": "x" * 129}, {"widget_greeting": " "}, {"unknown": True}, []):
        assert visitor.put(SETTINGS, headers=staff, json=bad).status_code == 422
    assert visitor.put(SETTINGS, headers={**staff, "Content-Type": "application/json"}, content="{").status_code == 422
    assert visitor.get(SETTINGS, headers=staff).json() == before


def test_sqlite_revision_and_disjoint_updates_across_clients(tenant):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    _, staff = tenant
    main = TestClient(app)
    assert main.put(SETTINGS, headers=staff, json=PROFILE).status_code == 200

    def race(patches):
        ready = Barrier(2)
        def update(patch):
            with TestClient(app) as client:
                ready.wait(timeout=10)
                return client.put(SETTINGS, headers=staff, json=patch).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(update, patches))

    before = main.get(SETTINGS, headers=staff).json()
    duplicate = {"expected_revision": before["revision"], "widget_greeting": "One revision"}
    assert sorted(race([duplicate, duplicate])) == [200, 409]
    assert race([{"support_hours": "Weekdays"}, {"widget_accent_colour": "#ABC123"}]) == [200, 200]
    final = main.get(SETTINGS, headers=staff).json()
    assert final["revision"] == before["revision"] + 3
    assert (final["widget_greeting"], final["support_hours"], final["widget_accent_colour"]) == (
        "One revision", "Weekdays", "#ABC123",
    )
