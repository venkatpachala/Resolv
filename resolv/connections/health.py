""""Test connection": first the stored credential (sealed, matches its last four), then, when
CONNECTION_CHECKS (or TOOLS_MODE) is live, a read-only call to the provider. In mock mode nothing leaves the machine."""
from __future__ import annotations

from sqlalchemy import select

from controlplane.connections import probe_connection
from controlplane.tenant_context import use_tenant
from controlplane.vault import open_seal
from db.models import ConnectionRow
from db.session import SessionLocal
from resolv.config import env


def live_checks() -> bool:
    # hosted: CONNECTION_CHECKS=live checks each brand's own key while the legacy tools stay mocked
    return env("CONNECTION_CHECKS", env("TOOLS_MODE", "mock")).lower() == "live"


def test_connection(tenant_id: str, provider: str) -> dict:
    with use_tenant(tenant_id):
        stored = probe_connection(tenant_id, provider)
        if not stored.get("ok") or provider not in {"shopify", "stripe"} or not live_checks():
            return stored
        with SessionLocal() as db:
            row = db.execute(select(ConnectionRow).where(ConnectionRow.tenant_id == tenant_id)
                             .where(ConnectionRow.provider == provider)).scalars().first()
            secret, shop = open_seal(row.secret_value), row.shop_domain
    if provider == "shopify":
        from resolv.connections import shopify

        return shopify.check(shop, secret)
    from resolv.connections import stripe

    result = stripe.verify_key(secret)
    return {"ok": bool(result.get("ok")),
            "detail": "Stripe accepted the key" if result.get("ok") else "Stripe refused the key. Connect again."}
