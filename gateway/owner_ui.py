"""Presentation helpers for the canonical merchant authentication routes."""
import re
from urllib.parse import urlencode

from fastapi import HTTPException, Request
from fastapi.templating import Jinja2Templates

from gateway.v3 import V3_STATIC
from identity.owner_session import COOKIE_NAME
from security.browser import csrf

TEMPLATES = Jinja2Templates(directory=str(V3_STATIC.parent / "templates"))
CONSOLE_HOME = "/app"
# The one console page whose query matters: without it the wizard step opens as brand settings.
SETUP_BRAND = "/app/brand?setup=1"
_CONSOLE_PATH = re.compile(r"/app(?:/[a-zA-Z0-9_-]+)*/?")


def safe_return(value: str) -> str:
    """Only clean paths within the merchant console can be redirect targets."""
    return value if value == SETUP_BRAND or _CONSOLE_PATH.fullmatch(value) else CONSOLE_HOME


def login_location(path: str, *, expired: bool = False) -> str:
    params = {"next": safe_return(path)}
    if expired:
        params["expired"] = "1"
    return "/login?" + urlencode(params)


def has_form_body(request: Request) -> bool:
    return request.headers.get("content-type", "").split(";", 1)[0] == "application/x-www-form-urlencoded"


def render(request: Request, template: str, status_code: int = 200, **context):
    token = request.cookies.get(COOKIE_NAME)
    from identity.google_auth import GoogleConfig
    from identity.registration import COOKIE as REGISTRATION_COOKIE

    config = GoogleConfig.from_env()
    context.setdefault("google_on", config is not None and config.origin == str(request.base_url).rstrip("/"))
    context.setdefault("registration_pending", bool(request.cookies.get(REGISTRATION_COOKIE)))
    context.setdefault("csrf_proof", csrf(token) if token else "")
    response = TEMPLATES.TemplateResponse(
        request,
        template,
        {"assets": "v3-shopper-04", **context},
        status_code=status_code,
    )
    response.headers["cache-control"] = "no-store"
    response.headers["referrer-policy"] = "same-origin"
    return response


async def credentials(request: Request) -> tuple[dict, bool]:
    """Read the browser or API credential form without reflecting submitted secrets."""
    try:
        if has_form_body(request):
            raw = await request.form()
        else:
            raw = await request.json()
    except (ValueError, HTTPException):
        raise HTTPException(422, "Invalid credential input") from None
    if not hasattr(raw, "get"):
        raise HTTPException(422, "Invalid credential input")
    names = ("email", "password", "brand", "next")
    values = {name: raw[name] for name in names if name in raw}
    if not all(isinstance(value, str) for value in values.values()):
        raise HTTPException(422, "Invalid credential input")
    return values, has_form_body(request)


def account_context(request: Request) -> dict | None:
    """Read account details authorized by the canonical owner session."""
    from db.models import FederatedIdentityRow, OwnerAccountRow, TenantAccountRow
    from identity.registration import _scope
    from sqlalchemy import select
    from db.session import SessionLocal
    from identity.security_sessions import lookup

    owner = lookup(request.cookies.get(COOKIE_NAME), "owner")
    if owner is None:
        return None
    with SessionLocal() as db:
        account = db.get(OwnerAccountRow, owner["actor_id"])
        tenant = db.get(TenantAccountRow, owner["tenant_id"])
        if account is None or tenant is None or account.tenant_id != tenant.id:
            return None
        _scope(db, "app.identity_owner", account.id)
        google_linked = db.scalar(select(FederatedIdentityRow.id).where(
            FederatedIdentityRow.owner_id == account.id, FederatedIdentityRow.provider == "google",
        )) is not None
        return {"email_verified": account.email_verified_at is not None, "google_linked": google_linked,
                "password_available": not account.password_hash.startswith("oidc-only$"),
                "email": account.email, "person": account.email.partition("@")[0], "brand": tenant.name,
                "initial": tenant.name[:1].upper(), "state": "paused" if tenant.killed_at else "unavailable",
                "state_label": "Paused" if tenant.killed_at else "Support"}


def account_page(request: Request, *, status_code: int = 200, error: str = ""):
    from fastapi.responses import RedirectResponse

    account = account_context(request)
    if account is None:
        return RedirectResponse(login_location("/app/account", expired=True), status_code=303)
    return render(request, "account.html", status_code=status_code, shell=account,
                  email=account["email"], section="account", error=error,
                  email_verified=account["email_verified"], google_linked=account["google_linked"],
                  password_available=account["password_available"])



def set_owner_cookie(response, token, request):
    from controlplane.settings import cookie_secure
    from identity.owner_session import TTL_SECONDS

    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax",
                        secure=cookie_secure() or request.url.scheme == "https",
                        max_age=TTL_SECONDS, path="/")
    response.headers["cache-control"] = "no-store"
    return response
