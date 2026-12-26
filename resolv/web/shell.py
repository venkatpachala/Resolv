"""What the sidebar shows on every console page."""
from __future__ import annotations

from controlplane.keys import tenant_record
from controlplane.tenant_context import use_tenant
from resolv.auth import accounts
from resolv.brand import profile, setup


def shell(owner) -> dict:
    tenant = owner.tenant_id
    try:
        with use_tenant(tenant):
            record = tenant_record(tenant)
        row = accounts.get(owner.owner_id)
        brand = profile.load(tenant)
        paused = bool(record and record.killed_at)
        state = "paused" if paused else "live" if setup.load(tenant)["installed"] else "off"
        email = row.email if row else ""
        return {"brand": brand["name"] or "Your brand", "initial": (brand["name"] or "R")[:1].upper(), "email": email,
                "person": email.split("@")[0], "state": state,
                "state_label": {"paused": "Paused", "live": "Installed", "off": "Not live"}[state],
                "support_email": brand["support_email"]}
    except Exception:  # an error page must still render when the database is the thing that broke
        return {"brand": "Your brand", "initial": "R", "email": "", "person": "", "state": "off", "state_label": "",
                "support_email": ""}
