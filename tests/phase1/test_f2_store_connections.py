"""F2 Shopify and the new Stripe card: the owner connects their own store and payment account.

Shopify: OAuth through a Resolv app made in the Shopify Dev Dashboard (SHOPIFY_API_KEY /
SHOPIFY_API_SECRET). The owner types the store address (F2.02), approves on Shopify, and the
callback is checked (HMAC, state, same brand, same shop) before the code is swapped for a token
through ``resolv.connections.shopify.exchange_code(shop, code) -> str``; tests never call Shopify.
Stripe: a key is saved only after ``resolv.connections.stripe.verify_key(key)`` says it works;
while the brand is in test mode a live key is refused.
"""
from __future__ import annotations

import hashlib
import hmac
import uuid
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest

from resolv.config import SESSION_COOKIE

SECRET = "test-only-shopify-secret"
SHOP = "demo-brand.myshopify.com"


@pytest.fixture
def shopify_env(monkeypatch):
    monkeypatch.setenv("SHOPIFY_API_KEY", "test-shopify-client-id")
    monkeypatch.setenv("SHOPIFY_API_SECRET", SECRET)
    monkeypatch.setenv("PUBLIC_APP_URL", "http://testserver")


def _signed(params):
    message = urlencode(sorted(params.items()))
    return {**params, "hmac": hmac.new(SECRET.encode(), message.encode(), hashlib.sha256).hexdigest()}


def _start(client, shop=SHOP):
    return client.get("/app/connections/shopify/start", params={"shop": shop}, follow_redirects=False)


def _state(client):
    return parse_qs(urlsplit(_start(client).headers["location"]).query)["state"][0]


def _callback(client, params):
    return client.get("/app/connections/shopify/callback", params=params, follow_redirects=False)


def _probe(tenant_id, provider):
    from controlplane.connections import probe_connection
    from controlplane.tenant_context import use_tenant

    with use_tenant(tenant_id):
        return probe_connection(tenant_id, provider)


# ---- guards ------------------------------------------------------------------------------

def test_a_saved_store_token_is_sealed_and_never_shown(signed_in, owner):
    from controlplane.connections import list_cards, save_connection
    from controlplane.tenant_context import use_tenant
    from db.models import ConnectionRow
    from db.session import SessionLocal

    token = "shpat_" + uuid.uuid4().hex
    with use_tenant(owner["tenant_id"]):
        save_connection(owner["tenant_id"], "shopify", shop_domain=SHOP, token=token)
        with SessionLocal() as db:
            row = db.query(ConnectionRow).filter(ConnectionRow.tenant_id == owner["tenant_id"],
                                                 ConnectionRow.provider == "shopify").one()
            assert token not in (row.secret_value or "")
        assert token not in str(list_cards(owner["tenant_id"], sandbox_passed=False))
    page = signed_in.get("/app/connections")
    assert page.status_code == 200 and token not in page.text and SHOP in page.text


@pytest.mark.parametrize("shop", ["demo.com", "evil.example/.myshopify.com", "https://x.myshopify.com.evil"])
def test_only_a_real_myshopify_address_can_be_saved(owner, shop):
    from controlplane.connections import save_connection

    with pytest.raises(ValueError):
        save_connection(owner["tenant_id"], "shopify", shop_domain=shop, token="shpat_x")


def test_without_a_shopify_app_configured_connect_says_so(signed_in, monkeypatch):
    monkeypatch.delenv("SHOPIFY_API_KEY", raising=False)
    monkeypatch.delenv("SHOPIFY_API_SECRET", raising=False)
    assert _start(signed_in).status_code == 503
    assert "Not set up on this server" in signed_in.get("/app/connections").text


# ---- Shopify OAuth -------------------------------------------------------------------------

def test_connect_sends_the_owner_to_their_store_to_approve_resolv(signed_in, shopify_env):
    response = _start(signed_in)
    assert response.status_code in (302, 303)
    location = urlsplit(response.headers["location"])
    assert (location.scheme, location.netloc, location.path) == ("https", SHOP, "/admin/oauth/authorize")
    query = parse_qs(location.query)
    assert query["client_id"] == ["test-shopify-client-id"]
    assert query["redirect_uri"] == ["http://testserver/app/connections/shopify/callback"]
    assert "read_orders" in query["scope"][0].split(",") and len(query["state"][0]) >= 32


def test_connect_refuses_an_address_that_is_not_a_shopify_store(signed_in, shopify_env):
    assert _start(signed_in, shop="evil.example").status_code == 400


def test_a_callback_with_a_bad_signature_saves_nothing(signed_in, owner, shopify_env):
    params = _signed({"shop": SHOP, "code": "c", "state": _state(signed_in), "timestamp": "1"})
    params["hmac"] = "0" * 64
    assert _callback(signed_in, params).status_code == 400
    assert _probe(owner["tenant_id"], "shopify")["ok"] is False


def test_a_good_callback_stores_the_token_sealed(signed_in, owner, shopify_env, monkeypatch):
    state = _state(signed_in)
    monkeypatch.setattr("resolv.connections.shopify.exchange_code", lambda shop, code: "shpat_from_oauth_0001")
    response = _callback(signed_in, _signed({"shop": SHOP, "code": "c", "state": state, "timestamp": "1"}))
    assert response.status_code == 303 and response.headers["location"] == "/app/connections?connected=shopify"
    assert _probe(owner["tenant_id"], "shopify")["ok"] is True


def test_a_callback_with_an_unknown_state_is_refused(signed_in, shopify_env):
    params = _signed({"shop": SHOP, "code": "c", "state": "s" * 43, "timestamp": "1"})
    assert _callback(signed_in, params).status_code == 400


def test_a_callback_for_a_different_shop_than_was_started_is_refused(signed_in, shopify_env, monkeypatch):
    state = _state(signed_in)
    monkeypatch.setattr("resolv.connections.shopify.exchange_code", lambda shop, code: "shpat_x_0001")
    params = _signed({"shop": "other-brand.myshopify.com", "code": "c", "state": state, "timestamp": "1"})
    assert _callback(signed_in, params).status_code == 400


def test_another_brands_state_cannot_connect_a_store_to_this_brand(client, owner, shopify_env, monkeypatch):
    client.cookies.set(SESSION_COOKIE, owner["cookie"])
    state = _state(client)  # started by this owner
    other = client.post("/signup", json={"email": f"o-{uuid.uuid4().hex[:8]}@brand.test",
                                         "password": "correct-horse-battery", "brand": "Phase One Co"})
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE, other.cookies.get(SESSION_COOKIE))
    monkeypatch.setattr("resolv.connections.shopify.exchange_code", lambda shop, code: "shpat_x_0001")
    params = _signed({"shop": SHOP, "code": "c", "state": state, "timestamp": "1"})
    assert _callback(client, params).status_code == 400


def test_disconnect_removes_the_store(signed_in, owner, shopify_env, monkeypatch):
    state = _state(signed_in)
    monkeypatch.setattr("resolv.connections.shopify.exchange_code", lambda shop, code: "shpat_from_oauth_0002")
    _callback(signed_in, _signed({"shop": SHOP, "code": "c", "state": state, "timestamp": "1"}))
    assert signed_in.post("/app/connections/shopify/disconnect", json={}).status_code == 200
    assert _probe(owner["tenant_id"], "shopify")["ok"] is False


# ---- Stripe -------------------------------------------------------------------------------

def test_a_live_stripe_key_is_refused_while_the_brand_is_in_test_mode(owner, monkeypatch):
    from resolv.connections import stripe

    monkeypatch.setattr("resolv.connections.stripe.verify_key", lambda key: pytest.fail("must not call Stripe"))
    with pytest.raises(ValueError, match="test mode"):
        stripe.save_key(owner["tenant_id"], "sk_live_" + "x" * 24)


def test_a_stripe_key_that_stripe_rejects_is_not_saved(owner, monkeypatch):
    from resolv.connections import stripe

    monkeypatch.setattr("resolv.connections.stripe.verify_key", lambda key: {"ok": False, "livemode": None})
    with pytest.raises(ValueError):
        stripe.save_key(owner["tenant_id"], "sk_test_" + "x" * 24)
    assert _probe(owner["tenant_id"], "stripe")["ok"] is False


def test_a_test_key_whose_account_reports_live_mode_is_refused(owner, monkeypatch):
    from resolv.connections import stripe

    monkeypatch.setattr("resolv.connections.stripe.verify_key", lambda key: {"ok": True, "livemode": True})
    with pytest.raises(ValueError, match="test mode"):
        stripe.save_key(owner["tenant_id"], "sk_test_" + "x" * 24)


def test_a_good_test_key_is_saved_from_the_page_and_shows_only_its_last_four(signed_in, owner, monkeypatch):
    monkeypatch.setattr("resolv.connections.stripe.verify_key", lambda key: {"ok": True, "livemode": False})
    key = "sk_test_" + uuid.uuid4().hex + "9z8y"
    assert signed_in.post("/app/connections/stripe", json={"key": key}).status_code == 200
    page = signed_in.get("/app/connections").text
    assert key not in page and "9z8y" in page


def test_a_bad_key_from_the_page_gets_a_plain_message(signed_in):
    response = signed_in.post("/app/connections/stripe", json={"key": "pk_test_publishable"})
    assert response.status_code == 400 and "Stripe" in response.json()["detail"]


# ---- Test connection ----------------------------------------------------------------------

def _connect_shopify(client, monkeypatch, token="shpat_from_oauth_0003"):
    state = _state(client)
    monkeypatch.setattr("resolv.connections.shopify.exchange_code", lambda shop, code: token)
    _callback(client, _signed({"shop": SHOP, "code": "c", "state": state, "timestamp": "1"}))


def test_in_mock_mode_test_connection_never_calls_shopify(signed_in, shopify_env, monkeypatch):
    monkeypatch.setenv("TOOLS_MODE", "mock")
    _connect_shopify(signed_in, monkeypatch)
    monkeypatch.setattr("resolv.connections.shopify.check", lambda shop, token: pytest.fail("called Shopify"))
    assert signed_in.post("/app/connections/shopify/test", json={}).json()["ok"] is True


def test_in_live_mode_test_connection_asks_shopify_with_the_stored_token(signed_in, shopify_env, monkeypatch):
    _connect_shopify(signed_in, monkeypatch, token="shpat_live_check_7777")
    monkeypatch.setenv("TOOLS_MODE", "live")
    seen = {}
    monkeypatch.setattr("resolv.connections.shopify.check",
                        lambda shop, token: seen.update(shop=shop, token=token) or {"ok": True, "detail": "Connected to Demo"})
    reply = signed_in.post("/app/connections/shopify/test", json={}).json()
    assert reply == {"ok": True, "detail": "Connected to Demo"}
    assert seen == {"shop": SHOP, "token": "shpat_live_check_7777"}


def test_test_connection_without_a_store_says_not_connected(signed_in, monkeypatch):
    monkeypatch.setenv("TOOLS_MODE", "live")
    assert signed_in.post("/app/connections/shopify/test", json={}).json()["ok"] is False
