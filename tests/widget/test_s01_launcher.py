"""S01: the widget a shop adds with one script tag, and the public settings it shows.

Route and data behaviour. Open, close, phone size and keyboard are checked in a real browser.
"""
from __future__ import annotations

import os
import uuid

os.environ.setdefault("OPS_PASSWORD", "test-ops-password")
os.environ.setdefault("OPS_SESSION_SECRET", "test-ops-secret")

import pytest
from fastapi.testclient import TestClient

from controlplane.keys import set_killed
from db.models import PlatformTenantRow
from db.session import SessionLocal, init_db
from resolv.app import app
from resolv.auth import accounts
from resolv.brand import profile
from resolv.knowledge import store

init_db()

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
PUBLIC_FIELDS = {"tenant_id", "display_name", "support_email", "support_hours", "timezone", "greeting",
                 "accent_colour", "position", "state", "answer_delivery", "max_message_characters", "logo_url"}


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def brand():
    email = f"s01-{uuid.uuid4().hex[:10]}@brand.test"
    tenant = accounts.create(email, "correct-horse-battery", "Fern Goods").tenant_id
    profile.save(tenant, "Fern Goods", "ferngoods.example", support_email="help@ferngoods.example",
                 support_hours="Mon-Fri, 9am-6pm", colour="#3F4D0F", logo=("logo.png", PNG))
    return tenant


def publish(tenant):
    store.add_note(tenant, "returns", "How long do I have to return something?", "Returns are accepted for 30 days.")


def set_config(tenant, **values):
    with SessionLocal() as db:
        row = db.get(PlatformTenantRow, tenant) or PlatformTenantRow(tenant_id=tenant, config_json={})
        row.config_json = {**(row.config_json or {}), **values}
        db.merge(row)
        db.commit()


def config(client, tenant):
    response = client.get(f"/w/{tenant}/config")
    assert response.status_code == 200, response.text
    return response.json()


def test_config_shows_the_brand_settings_the_owner_saved(client, brand):
    publish(brand)
    data = config(client, brand)
    assert data["display_name"] == "Fern Goods"
    assert data["accent_colour"] == "#3F4D0F"
    assert data["support_email"] == "help@ferngoods.example"
    assert data["support_hours"] == "Mon-Fri, 9am-6pm"
    assert data["logo_url"].startswith(f"/brand/{brand}/logo")
    assert client.get(data["logo_url"]).content == PNG
    assert data["state"] == "active"


def test_config_sends_only_public_fields_and_is_not_cached(client, brand):
    response = client.get(f"/w/{brand}/config")
    assert set(response.json()) == PUBLIC_FIELDS
    assert response.headers["cache-control"] == "no-store"


def test_greeting_position_and_timezone_come_from_the_brand_settings(client, brand):
    set_config(brand, brand_settings={"widget_greeting": "Hello there", "widget_position": "bottom_left",
                                      "timezone": "Asia/Kolkata"})
    data = config(client, brand)
    assert (data["greeting"], data["position"], data["timezone"]) == ("Hello there", "bottom_left", "Asia/Kolkata")


def test_a_brand_with_no_logo_has_an_empty_logo_address(client, brand):
    profile.save(brand, "Fern Goods", "ferngoods.example", support_email="help@ferngoods.example", remove_logo=True)
    assert config(client, brand)["logo_url"] == ""


def test_a_brand_with_nothing_published_is_not_active(client, brand):
    assert config(client, brand)["state"] == "not_active"


def test_switching_the_assistant_off_wins_over_published_policies(client, brand):
    publish(brand)
    set_config(brand, policy_assistant_active=False)
    assert config(client, brand)["state"] == "not_active"


def test_a_paused_brand_says_so(client, brand):
    publish(brand)
    set_killed(brand, True)
    assert config(client, brand)["state"] == "paused"


@pytest.mark.parametrize("tenant", ["no-such-brand", "a" * 200, "x%22%3Balert(1)", "..%2F.."])
def test_unknown_or_hostile_brand_ids_are_not_found(client, tenant):
    assert client.get(f"/w/{tenant}/config").status_code == 404
    assert client.get(f"/w/{tenant}").status_code == 404


def test_the_script_a_shop_adds_opens_a_frame_for_its_own_brand(client):
    response = client.get("/widget.js?tenant=acme-store")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/javascript")
    assert 'searchParams.get("tenant")' in response.text
    assert "encodeURIComponent(tenant)" in response.text
    assert "data-resolv-widget" in response.text
    assert "zepto" not in response.text  # no stand-in brand when the tag names none


def test_the_widget_page_never_asks_who_the_shopper_is(client, brand):
    page = client.get(f"/w/{brand}")
    assert page.status_code == 200
    assert "/_resolv/static/js/widget.js" in page.text
    assert "customer_ref" not in page.text
    for secret in ("OPS_SESSION_SECRET", "OPENAI_API_KEY", "sk-", "help@ferngoods.example"):
        assert secret not in page.text


def test_the_sample_store_page_exists_only_outside_production(client, brand, monkeypatch):
    page = client.get(f"/_resolv/dev/store?tenant={brand}")
    assert page.status_code == 200 and f"/widget.js?tenant={brand}" in page.text
    monkeypatch.setenv("APP_ENV", "production")
    assert client.get(f"/_resolv/dev/store?tenant={brand}").status_code == 404


def test_the_landing_page_shows_the_widget_only_when_a_brand_is_set_for_it(client, brand, monkeypatch):
    monkeypatch.delenv("LANDING_WIDGET_TENANT", raising=False)
    assert "/widget.js" not in client.get("/").text
    monkeypatch.setenv("LANDING_WIDGET_TENANT", brand)
    assert f'<script src="/widget.js?tenant={brand}" async></script>' in client.get("/").text
    monkeypatch.setenv("LANDING_WIDGET_TENANT", '"><script>alert(1)</script>')
    page = client.get("/").text
    assert "/widget.js" not in page and "alert(1)" not in page


def test_the_window_opens_and_closes_with_the_genie_effect(client, brand):
    page = client.get(f"/w/{brand}").text
    assert page.index("js/widget-genie.js") < page.index("js/widget.js?")
    assert client.get("/_resolv/static/js/widget-genie.js").status_code == 200
