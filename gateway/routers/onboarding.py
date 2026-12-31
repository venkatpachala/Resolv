"""V3 presentation adapters over the canonical merchant profile services."""
import re
import hashlib
import hmac
import os
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError

from controlplane.tenant_context import use_tenant
from controlplane.keys import tenant_record
from db.session import SessionLocal
from gateway import owner_ui
from gateway.contracts import BrandSettingsUpdate

router = APIRouter(tags=["merchant-onboarding"])
STEPS = {
    "brand": "/app/brand?setup=1",
    "policies": "/app/setup/policies",
    "test": "/app/setup/test",
    "install": "/app/setup/install",
}

_EDITABLE_FIELDS = {
    "brand_name", "website_url", "support_email", "support_hours", "timezone", "tone",
    "widget_greeting", "widget_accent_colour", "widget_position", "expected_revision",
}
_FORM_PROPERTIES = BrandSettingsUpdate.model_json_schema()["properties"]
_FORM_BODY = {
    "required": True,
    "content": {"application/x-www-form-urlencoded": {"schema": {
        "type": "object",
        "required": ["_csrf", "expected_revision"],
        "properties": {
            **{key: _FORM_PROPERTIES[key] for key in sorted(_EDITABLE_FIELDS - {"expected_revision"})},
            "_csrf": {"type": "string", "description": "Session-bound native form proof"},
            "expected_revision": {"type": "string", "pattern": "^[0-9]{1,19}$"},
            "flow": {"enum": ["setup", "settings"]},
            "intent": {"enum": ["continue", "save", "save_exit"]},
        },
    }}},
}


def _account(request):
    account = owner_ui.account_context(request)
    if account is None:
        raise HTTPException(303, headers={"Location": owner_ui.login_location("/app", expired=True)})
    return account


def _tenant(request):
    from identity.security_sessions import lookup
    owner = lookup(request.cookies.get("d2c_owner"), "owner")
    if owner is None:
        raise HTTPException(401, "Owner session required")
    return owner["tenant_id"]


def stored_profile(db, tenant):
    from controlplane.profile import profile
    return profile(db, tenant)


def _read(tenant):
    from controlplane.profile import settings, setup
    with use_tenant(tenant), SessionLocal() as db:
        return settings(db, tenant).model_dump(mode="json"), setup(db, tenant)


def next_path(state):
    return "/app/home" if state.completed else STEPS[state.current_step]


def merchant_entry(request):
    tenant = _tenant(request)
    _, state = _read(tenant)
    return RedirectResponse(next_path(state), status_code=303, headers={"cache-control": "no-store"})


def _preview(profile):
    colour = profile.get("widget_accent_colour", "")
    return {
        "brand_name": str(profile.get("brand_name", ""))[:128],
        "widget_greeting": str(profile.get("widget_greeting", ""))[:140],
        "widget_accent_colour": colour if isinstance(colour, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", colour) else "#DCF58F",
        "widget_position": profile.get("widget_position") if profile.get("widget_position") in {"bottom_left", "bottom_right"} else "bottom_right",
    }


def _brand_page(request, tenant, *, setup_mode=False, values=None, fields=None, error="", status=200, notice=""):
    profile, state = _read(tenant)
    if values:
        profile.update(values)
    return owner_ui.render(
        request, "setup_brand.html" if setup_mode else "brand.html", status_code=status,
        shell=_account(request), section="brand", step=0, profile=profile, preview=_preview(profile),
        fields=fields or {}, error=error, dirty=bool(values), notice=notice,
        next_step=next_path(state), setup=state,
    )


@router.get("/app/brand", response_class=HTMLResponse)
def brand_page(request: Request, setup: bool = False):
    tenant = _tenant(request)
    flash = request.cookies.get("resolv_profile_saved", "")
    notice = ""
    try:
        revision, expiry, signature = flash.split(".")
        expected = _saved_proof(request, tenant, revision, expiry)
        current, _ = _read(tenant)
        if hmac.compare_digest(signature, expected) and 0 <= int(expiry) - int(time.time()) <= 30 and int(revision) == current["revision"]:
            notice = "brand-saved"
    except (ValueError, TypeError):
        pass
    response = _brand_page(request, tenant, setup_mode=setup, notice=notice)
    response.delete_cookie("resolv_profile_saved", path="/app/brand")
    return response


def _saved_proof(request, tenant, revision, expiry):
    value = f"{tenant}:{request.cookies.get('d2c_owner', '')}:{revision}:{expiry}"
    return hmac.new(os.environ["OPS_SESSION_SECRET"].encode(), value.encode(), hashlib.sha256).hexdigest()


@router.post("/app/brand", response_class=HTMLResponse, status_code=303,
             responses={403: {"description": "Browser origin or CSRF proof rejected"},
                        409: {"description": "Missing, malformed or stale profile revision"},
                        415: {"description": "Expected a URL-encoded brand form"},
                        422: {"description": "Invalid profile"}},
             openapi_extra={"requestBody": _FORM_BODY})
async def brand_save(request: Request):
    from controlplane.profile import save_settings
    tenant = _tenant(request)
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise HTTPException(415, "Expected a URL-encoded brand form")
    form = await request.form()
    setup_mode = form.get("flow") == "setup"
    values = {key: value for key, value in form.items() if key in _EDITABLE_FIELDS}
    if not all(isinstance(value, str) for value in values.values()):
        raise HTTPException(422, "Invalid profile input")
    aliases = {"name": "brand_name", "website": "website_url", "colour": "widget_accent_colour",
               "greeting": "widget_greeting", "position": "widget_position"}
    for source, target in aliases.items():
        if source in form and target not in values and isinstance(form[source], str):
            values[target] = form[source]
    position = values.get("widget_position")
    if position in {"left", "right"}:
        values["widget_position"] = "bottom_" + position
    submitted_revisions = form.getlist("expected_revision")
    revision_text = values.get("expected_revision", "")
    if len(submitted_revisions) != 1 or re.fullmatch(r"[0-9]{1,19}", revision_text) is None:
        return _brand_page(request, tenant, setup_mode=setup_mode, values=values, status=409,
                           error="Reload this page before saving.")
    if form.get("logo") or form.get("remove_logo"):
        return _brand_page(request, tenant, setup_mode=setup_mode, values=values, status=422,
                           error="Logo storage is unavailable.")
    try:
        body = BrandSettingsUpdate.model_validate(values)
        with use_tenant(tenant), SessionLocal() as db:
            revision = save_settings(db, tenant, body, require_complete=setup_mode)
            db.commit()
    except ValidationError as exc:
        fields = {str(item["loc"][0]): item["msg"].removeprefix("Value error, ") for item in exc.errors()}
        return _brand_page(request, tenant, setup_mode=setup_mode, values=values, fields=fields,
                           status=422, error="Check the highlighted fields.")
    except HTTPException as exc:
        return _brand_page(request, tenant, setup_mode=setup_mode, values=values, status=exc.status_code,
                           error=str(exc.detail))
    except ValueError as exc:
        return _brand_page(request, tenant, setup_mode=setup_mode, values=values, status=getattr(exc, "status_code", 422), error=str(exc))
    intent = form.get("intent", "continue" if setup_mode else "save")
    _, persisted_setup = _read(tenant)
    destination = "/app/home" if intent == "save_exit" else next_path(persisted_setup) if setup_mode else "/app/brand?saved=1"
    response = RedirectResponse(destination, status_code=303, headers={"cache-control": "no-store"})
    if not setup_mode:
        expiry = str(int(time.time()) + 30)
        response.set_cookie("resolv_profile_saved", f"{revision}.{expiry}.{_saved_proof(request, tenant, revision, expiry)}",
                            max_age=30, path="/app/brand", httponly=True, samesite="lax",
                            secure=request.url.scheme == "https")
    return response


@router.get("/app/home", response_class=HTMLResponse)
def merchant_home(request: Request):
    from gateway.routers.release import dashboard_view

    tenant = _tenant(request)
    with use_tenant(tenant), SessionLocal() as db:
        dashboard = dashboard_view(db, tenant)
    state = dashboard["setup"]
    step = state["current_step"]
    shell = _account(request)
    if shell["state"] != "paused":
        shell["state"] = "live" if state["policy_active"] else "unavailable"
        shell["state_label"] = "Policy assistant enabled" if state["policy_active"] else "Not active"
    return owner_ui.render(request, "home.html", shell=shell, section="home",
                           dashboard=dashboard, next_step=STEPS[step])


@router.get("/app/setup/{step}", response_class=HTMLResponse)
def resume_step(request: Request, step: str):
    if step not in {"policies", "test", "install"}:
        raise HTTPException(404, "Setup step unavailable")
    tenant = _tenant(request)
    _, state = _read(tenant)
    order = ["brand", "policies", "test", "install"]
    live_install = step == "install" and state.policy_active  # A live chat must stay reachable to turn off.
    if order.index(step) > order.index(state.current_step) and not state.completed and not live_install:
        return RedirectResponse(next_path(state), status_code=303)
    if step != "policies":
        profile, _ = _read(tenant)
        base = str(request.base_url)
        with use_tenant(tenant), SessionLocal() as db:
            progress = stored_profile(db, tenant)[0].get("setup_progress") or {}
        outdated = bool(progress.get("test_accepted")) and not state.test_accepted
        account = tenant_record(tenant)
        return owner_ui.render(request, f"setup_{step}.html", step=order.index(step), setup=state,
                               brand=profile.get("brand_name", ""), tenant=tenant,
                               test_outdated=outdated,
                               script_url=f"{base}widget.js?tenant={tenant}",
                               paused=bool(account and account.killed_at),
                               local=request.url.hostname in {"127.0.0.1", "localhost", "testserver"})
    path, label = "/app/knowledge", "Open Knowledge"
    return owner_ui.render(request, "onboarding_step.html", shell=_account(request), section="home",
                           step=order.index(step), setup=state, heading="Add your policies", action_path=path, action_label=label)
