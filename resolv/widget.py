"""The public settings the shopper widget shows. Everything here is visible to anyone on the shop's site,
so only add a field a shopper is meant to see.

Name, colour, logo, support email and hours come from the owner's Settings page. Greeting, position and
time zone have no field there yet, so they come from the backend's brand settings.
"""
from __future__ import annotations

import re
from typing import Optional

from sqlalchemy import select

from controlplane.profile import profile as brand_settings
from controlplane.tenant_context import use_tenant
from db.models import TenantAccountRow
from db.session import SessionLocal
from gateway.contracts import WidgetConfig
from resolv.brand import profile
from resolv.models import BrandProfileRow, PolicyRow

_TENANT = re.compile(r"[A-Za-z0-9_-]{1,64}")


class PublicWidgetConfig(WidgetConfig):
    logo_url: str = ""


def public_config(tenant_id: str) -> Optional[PublicWidgetConfig]:
    """None when there is no such brand."""
    if not _TENANT.fullmatch(tenant_id or ""):
        return None
    with use_tenant(tenant_id), SessionLocal() as db:
        account = db.get(TenantAccountRow, tenant_id)
        if account is None:
            return None
        config, fields = brand_settings(db, tenant_id)
        owner_saved = db.get(BrandProfileRow, tenant_id) is not None
        published = db.scalar(select(PolicyRow.id).where(PolicyRow.tenant_id == tenant_id,
                                                         PolicyRow.snapshot_id != "").limit(1))
        name, paused = account.name, bool(account.killed_at)

    saved = profile.load(tenant_id) if owner_saved else {}
    switched = config.get("policy_assistant_active")  # unset: chat answers, so publishing is what counts
    active = bool(published) if switched is None else bool(switched)
    return PublicWidgetConfig(
        tenant_id=tenant_id,
        display_name=name,
        support_email=saved.get("support_email") or config.get("brand_settings", {}).get("support_email", ""),
        support_hours=saved.get("support_hours") or fields.support_hours,
        timezone=fields.timezone,
        greeting=fields.widget_greeting,
        accent_colour=saved.get("colour") or fields.widget_accent_colour,
        position=fields.widget_position,
        state="paused" if paused else "active" if active else "not_active",
        logo_url=saved.get("logo", ""),
    )
