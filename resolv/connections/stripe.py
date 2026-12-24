"""Connect Stripe (Part 8). The owner pastes a key; Stripe is asked (read-only) whether it works.
While the brand is in test mode only test keys are accepted. Saved, sealed, by the legacy store."""
from __future__ import annotations

import httpx

from controlplane.connections import save_connection
from controlplane.tenant_context import use_tenant
from db.models import TenantAccountRow
from db.session import SessionLocal

TEST_PREFIXES = ("sk_test_", "rk_test_")
LIVE_PREFIXES = ("sk_live_", "rk_live_")


def verify_key(key: str) -> dict:
    try:
        reply = httpx.get("https://api.stripe.com/v1/account", timeout=10.0, auth=(key, ""))
        if reply.status_code != 200:
            return {"ok": False, "livemode": None}
        balance = httpx.get("https://api.stripe.com/v1/balance", timeout=10.0, auth=(key, ""))
        return {"ok": True, "livemode": bool(balance.json().get("livemode")) if balance.status_code == 200 else None,
                "account": reply.json().get("id", "")}
    except Exception:
        return {"ok": False, "livemode": None}


def _live(tenant_id: str) -> bool:
    with SessionLocal() as db:
        row = db.get(TenantAccountRow, tenant_id)
        return bool(row and row.live_enabled_at)


def save_key(tenant_id: str, key: str) -> dict:
    key = (key or "").strip()
    live = _live(tenant_id)
    if key.startswith(LIVE_PREFIXES) and not live:
        raise ValueError("Your brand is in test mode. Use a test key (sk_test_ or rk_test_).")
    if not key.startswith(TEST_PREFIXES + LIVE_PREFIXES):
        raise ValueError("That is not a Stripe secret or restricted key")
    from resolv.connections import stripe as me  # looked up at call time so tests can replace it

    result = me.verify_key(key)
    if not result.get("ok"):
        raise ValueError("Stripe did not accept that key")
    if result.get("livemode") is True and not live:
        raise ValueError("Your brand is in test mode. Use a test key (sk_test_ or rk_test_).")
    with use_tenant(tenant_id):
        return save_connection(tenant_id, "stripe", shop_domain="", token=key)
