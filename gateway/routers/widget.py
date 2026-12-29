"""One script tag for the brand site. It posts the message and the session cookie."""
from pathlib import Path

from gateway.contracts import WidgetConfig
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

router = APIRouter(tags=["widget"])
_SCRIPT_PATH = Path(__file__).resolve().parents[1] / "static" / "widget.js"


@router.get("/widget.js")
def widget_script(tenant: str = "zepto"):
    if not _SCRIPT_PATH.is_file():
        raise HTTPException(status_code=404, detail="widget script missing")
    safe = "".join(ch for ch in tenant if ch.isalnum() or ch in {"_", "-"}) or "zepto"
    script = _SCRIPT_PATH.read_text(encoding="utf-8").replace("__TENANT__", safe)
    return Response(content=script, media_type="application/javascript")


@router.get("/w/{tenant}/config", response_model=WidgetConfig)
def widget_config(tenant: str, response: Response):
    from db.session import SessionLocal
    from controlplane.tenant_context import use_tenant
    from controlplane.profile import profile_snapshot, public_support_mailbox, safe_profile_fields

    response.headers["Cache-Control"] = "no-store"
    with use_tenant(tenant), SessionLocal() as db:
        account, stored = profile_snapshot(db, tenant)
        if account is None:
            raise HTTPException(404, "brand is unavailable")
        config = (stored.config_json or {}) if stored else {}
        fields = safe_profile_fields(config.get("brand_settings") or {})
        return WidgetConfig(
            tenant_id=tenant, display_name=account.name,
            support_email=public_support_mailbox(config),
            support_hours=fields.support_hours, timezone=fields.timezone,
            greeting=fields.widget_greeting, accent_colour=fields.widget_accent_colour,
            position=fields.widget_position,
            state="paused" if account.killed_at else "active" if config.get("policy_assistant_active") else "not_active",
        )
