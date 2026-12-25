"""Signed-in owner pages: home with the setup checklist (B5), brand details (B1), connections (F2 and
Stripe), account (F4). The gate in resolv.app has already checked the session (request.state.owner)."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import delete, select

from controlplane.connections import save_connection
from controlplane.tenant_context import use_tenant
from db.models import ConnectionRow
from db.session import SessionLocal
from resolv import config
from resolv.auth import accounts, sessions
from resolv.brand import profile
from resolv.connections import shopify, stripe
from resolv.models import OAuthStateRow
from resolv.web.common import auth_event, body, render, reply, wants_json

router = APIRouter(prefix="/app")


def _owner(request: Request) -> sessions.Owner:
    return request.state.owner


def _done(request: Request, location: str, payload: dict | None = None):
    return JSONResponse({"ok": True, **(payload or {})}) if wants_json(request) else RedirectResponse(location, status_code=303)


@router.get("")
def home(request: Request, notice: str = ""):
    tenant = _owner(request).tenant_id
    return render(request, "home.html", section="home", brand=profile.load(tenant),
                  steps=profile.checklist(tenant), notice=notice)


# ---- B1 brand -------------------------------------------------------------------------------

@router.get("/brand")
def brand_page(request: Request, notice: str = ""):
    return render(request, "brand.html", section="brand", brand=profile.load(_owner(request).tenant_id),
                  swatches=profile.SWATCHES, notice=notice)


@router.post("/brand")
async def brand_save(request: Request):
    tenant = _owner(request).tenant_id  # never from the body
    logo, logo_size = None, None
    if "application/json" in (request.headers.get("content-type") or "").lower():
        data = await body(request)
    else:
        form = await request.form()
        data = {key: value for key, value in form.items() if isinstance(value, str)}
        upload = form.get("logo")
        if upload is not None and not isinstance(upload, str) and upload.filename:
            content = await upload.read(profile.LOGO_MAX_BYTES + 1)
            logo, logo_size = (upload.filename, content), getattr(upload, "size", None)
    try:
        saved = profile.save(tenant, data.get("name", ""), data.get("website", ""), data.get("support_email", ""),
                             data.get("support_hours", ""), data.get("colour", ""), logo=logo,
                             remove_logo=str(data.get("remove_logo", "")).lower() in {"1", "true", "on"},
                             logo_size=logo_size)
    except profile.FieldErrors as exc:
        current = profile.load(tenant)
        typed = {**current, **{k: v for k, v in data.items() if isinstance(v, str)}}
        return reply(request, status=400, detail=str(exc), template="brand.html", section="brand",
                     fields=exc.fields, brand=typed, swatches=profile.SWATCHES)
    return _done(request, "/app/brand?notice=brand-saved", {"brand": {k: v for k, v in saved.items() if k != "logo_size"}})


# ---- F2 Shopify and the Stripe card ----------------------------------------------------------

def _cards(tenant: str) -> dict:
    with use_tenant(tenant), SessionLocal() as db:
        rows = {row.provider: row for row in db.execute(
            select(ConnectionRow).where(ConnectionRow.tenant_id == tenant)).scalars() if row.secret_value}
    return {name: ({"connected": True, "shop": rows[name].shop_domain, "last4": rows[name].token_last4}
                   if name in rows else {"connected": False}) for name in ("shopify", "stripe")}


@router.get("/connections")
def connections_page(request: Request, connected: str = "", error: str = ""):
    return render(request, "connections.html", section="connections", cards=_cards(_owner(request).tenant_id),
                  shopify_on=config.shopify_configured(), notice=connected, error=error)


@router.get("/connections/shopify/start")
def shopify_start(request: Request, shop: str = ""):
    if not config.shopify_configured():
        return reply(request, status=503, detail="Shopify connect is not set up on this server", template="error.html")
    try:
        shop = shopify.clean_shop(shop)
    except ValueError as exc:
        return reply(request, status=400, detail=str(exc), template="connections.html", section="connections",
                     cards=_cards(_owner(request).tenant_id), shopify_on=True)
    import secrets

    from resolv.auth.tokens import digest

    state = secrets.token_urlsafe(32)
    with SessionLocal() as db:
        db.add(OAuthStateRow(id=digest(state), provider="shopify", tenant_id=_owner(request).tenant_id, shop=shop))
        db.commit()
    redirect_uri = config.public_url(request) + "/app/connections/shopify/callback"
    return RedirectResponse(shopify.authorize_url(shop, redirect_uri=redirect_uri, state=state), status_code=303)


@router.get("/connections/shopify/callback")
def shopify_callback(request: Request):
    from resolv.web.auth_routes import _take_state

    params = dict(request.query_params)
    tenant = _owner(request).tenant_id
    bad = reply(request, status=400, detail="That Shopify connection could not be confirmed. Try Connect again.",
                template="error.html")
    if not shopify.hmac_ok(params):
        auth_event(request, "shopify_connect", "bad_hmac")
        return bad
    try:
        shop = shopify.clean_shop(params.get("shop", ""))
    except ValueError:
        return bad
    if _take_state(params.get("state", ""), "shopify", tenant_id=tenant, shop=shop) is None:
        auth_event(request, "shopify_connect", "bad_state")
        return bad
    from resolv.connections import shopify as live  # looked up at call time so tests can replace it

    try:
        token = live.exchange_code(shop, params.get("code", ""))
    except ValueError as exc:
        return reply(request, status=502, detail=str(exc), template="error.html")
    with use_tenant(tenant):
        save_connection(tenant, "shopify", shop_domain=shop, token=token)
    auth_event(request, "shopify_connect", "ok")
    return RedirectResponse("/app/connections?connected=shopify", status_code=303)


@router.post("/connections/stripe")
async def stripe_save(request: Request):
    data = await body(request)
    tenant = _owner(request).tenant_id
    try:
        stripe.save_key(tenant, data.get("key", ""))
    except ValueError as exc:
        return reply(request, status=400, detail=str(exc), template="connections.html", section="connections",
                     cards=_cards(tenant), shopify_on=config.shopify_configured())
    auth_event(request, "stripe_connect", "ok")
    return _done(request, "/app/connections?connected=stripe")


@router.post("/connections/{provider}/test")
def connection_test(request: Request, provider: str):
    from resolv.connections.health import test_connection

    return JSONResponse(test_connection(_owner(request).tenant_id, provider))


@router.post("/connections/{provider}/disconnect")
def connection_remove(request: Request, provider: str):
    tenant = _owner(request).tenant_id
    if provider in {"shopify", "stripe"}:
        with use_tenant(tenant), SessionLocal() as db:
            db.execute(delete(ConnectionRow).where(ConnectionRow.tenant_id == tenant)
                       .where(ConnectionRow.provider == provider))
            db.commit()
    return _done(request, "/app/connections")


# ---- F4 account -----------------------------------------------------------------------------

@router.get("/account")
def account_page(request: Request, notice: str = ""):
    row = accounts.get(_owner(request).owner_id)
    return render(request, "account.html", section="account", email=row.email if row else "", notice=notice)


@router.post("/account/password")
async def change_password(request: Request):
    data = await body(request)
    owner = _owner(request)
    row = accounts.get(owner.owner_id)
    page = {"template": "account.html", "section": "account", "email": row.email}
    if accounts.check_password(row.email, data.get("current", "")) is None:
        return reply(request, status=400, detail="Your current password is not right", **page)
    try:
        accounts.set_password(owner.owner_id, data.get("new", ""))
    except ValueError as exc:
        return reply(request, status=400, detail=str(exc), **page)
    sessions.end_all(owner.owner_id, keep_session_id=owner.session_id)
    auth_event(request, "password_change", "ok")
    return _done(request, "/app/account?notice=password-updated")
