"""F2 Shopify and the new Stripe card: the owner connects their own store and payment account.

Shopify: OAuth through a Resolv app made in the Shopify Dev Dashboard (SHOPIFY_API_KEY /
SHOPIFY_API_SECRET). The owner types the store address (F2.02), approves on Shopify, and the
callback is checked (HMAC, state) before the code is swapped for a token through
``controlplane.shopify_oauth.exchange_code(shop, code) -> str``; tests never call Shopify.
Stripe: a test-mode key is saved only after ``controlplane.connections.verify_stripe_key(key)``
says it works; while the brand is in test mode a live key is refused.
"""
from __future__ import annotations

import hashlib
import hmac
import uuid
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest

not_built = pytest.mark.xfail(strict=True, reason="Phase 1: not built yet. When this passes, delete the marker.")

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


def _start(client, owner, shop=SHOP):
    return client.get("/app/connections/shopify/start", params={"shop": shop},
                      cookies={"d2c_owner": owner["cookie"]}, follow_redirects=False)


# ---- guards ------------------------------------------------------------------------------

def test_a_saved_store_token_is_sealed_and_never_shown(owner):
    from controlplane.connections import list_cards, save_connection
    from db.models import ConnectionRow
    from db.session import SessionLocal

    token = "shpat_" + uuid.uuid4().hex
    save_connection(owner["tenant_id"], "shopify", shop_domain=SHOP, token=token)
    with SessionLocal() as db:
        row = db.query(ConnectionRow).filter(ConnectionRow.tenant_id == owner["tenant_id"],
                                             ConnectionRow.provider == "shopify").one()
        assert token not in (row.secret_value or "")
    assert token not in str(list_cards(owner["tenant_id"], sandbox_passed=False))


@pytest.mark.parametrize("shop", ["demo.com", "evil.example/.myshopify.com", "https://x.myshopify.com.evil"])
def test_only_a_real_myshopify_address_can_be_saved(owner, shop):
    from controlplane.connections import save_connection

    with pytest.raises(ValueError):
        save_connection(owner["tenant_id"], "shopify", shop_domain=shop, token="shpat_x")


# ---- specs: Shopify OAuth ------------------------------------------------------------------

@not_built
def test_connect_sends_the_owner_to_their_store_to_approve_resolv(client, owner, shopify_env):
    response = _start(client, owner)
    assert response.status_code in (302, 303)
    location = urlsplit(response.headers["location"])
    assert (location.scheme, location.netloc, location.path) == ("https", SHOP, "/admin/oauth/authorize")
    query = parse_qs(location.query)
    assert query["client_id"] == ["test-shopify-client-id"]
    assert query["redirect_uri"] == ["http://testserver/app/connections/shopify/callback"]
    assert "read_orders" in query["scope"][0].split(",") and len(query["state"][0]) >= 32


@not_built
def test_connect_refuses_an_address_that_is_not_a_shopify_store(client, owner, shopify_env):
    assert _start(client, owner, shop="evil.example").status_code == 400


@not_built
def test_a_callback_with_a_bad_signature_saves_nothing(client, owner, shopify_env):
    state = parse_qs(urlsplit(_start(client, owner).headers["location"]).query)["state"][0]
    params = _signed({"shop": SHOP, "code": "c", "state": state, "timestamp": "1"})
    params["hmac"] = "0" * 64
    response = client.get("/app/connections/shopify/callback", params=params,
                          cookies={"d2c_owner": owner["cookie"]}, follow_redirects=False)
    assert response.status_code == 400


@not_built
def test_a_good_callback_stores_the_token_sealed(client, owner, shopify_env, monkeypatch):
    state = parse_qs(urlsplit(_start(client, owner).headers["location"]).query)["state"][0]
    monkeypatch.setattr("controlplane.shopify_oauth.exchange_code", lambda shop, code: "shpat_from_oauth_0001")
    params = _signed({"shop": SHOP, "code": "c", "state": state, "timestamp": "1"})
    response = client.get("/app/connections/shopify/callback", params=params,
                          cookies={"d2c_owner": owner["cookie"]}, follow_redirects=False)
    assert response.status_code == 303
    from controlplane.connections import probe_connection

    assert probe_connection(owner["tenant_id"], "shopify")["ok"] is True


@not_built
def test_a_callback_with_another_sessions_state_is_refused(client, owner, shopify_env):
    params = _signed({"shop": SHOP, "code": "c", "state": "s" * 43, "timestamp": "1"})
    response = client.get("/app/connections/shopify/callback", params=params,
                          cookies={"d2c_owner": owner["cookie"]}, follow_redirects=False)
    assert response.status_code == 400


# ---- specs: Stripe -------------------------------------------------------------------------

@not_built
def test_a_live_stripe_key_is_refused_while_the_brand_is_in_test_mode(owner):
    from controlplane.connections import save_connection

    with pytest.raises(ValueError):
        save_connection(owner["tenant_id"], "stripe", shop_domain="", token="sk_live_" + "x" * 24)


@not_built
def test_a_stripe_key_that_stripe_rejects_is_not_saved(owner, monkeypatch):
    from controlplane import connections

    monkeypatch.setattr(connections, "verify_stripe_key", lambda key: {"ok": False, "livemode": False})
    with pytest.raises(ValueError):
        connections.save_connection(owner["tenant_id"], "stripe", shop_domain="", token="sk_test_" + "x" * 24)
