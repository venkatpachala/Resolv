"""A1 sign up, A2 log in (password and Google), A3 forgot/reset, A5 log out."""
from __future__ import annotations

import hmac
import secrets
from datetime import datetime, timedelta
from urllib.parse import quote

from starlette.background import BackgroundTask

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse

from db.session import SessionLocal
from observability.logging import log_event
from resolv import config
from resolv.auth import accounts, edge, limits, reset, sessions
from resolv.auth.tokens import digest
from resolv.models import OAuthStateRow
from resolv.web.common import (auth_event, body, clear_session, render, reply, safe_next, set_session,
                               wants_json)

router = APIRouter()
STATE_SECONDS = 10 * 60
INVALID = "Email or password is incorrect."
SERVER_ERROR = "We couldn't create your account. Try again."


def _report(request: Request, exc: Exception) -> None:
    """Tell us what broke without writing the form (and the owner's email) into the log."""
    log_event("signup_error", getattr(request.state, "request_id", ""), node="auth",
              data={"type": type(exc).__name__})
    try:
        import sentry_sdk

        sentry_sdk.capture_exception(exc)  # scrubbed by observability.sentry
    except Exception:
        pass


def _signed_in(request: Request):
    return sessions.read(request.cookies.get(config.SESSION_COOKIE))


def _already(request: Request, current, console: str = "/app"):
    """You're logged in: open the console, make another account, or switch."""
    row = accounts.get(current.owner_id)
    return render(request, "already.html", console=console,
                  email=row.email if row else "another account")


def _land(request: Request, owner_row, next_path: str, *, status_json: int = 200, welcome: str = "signin"):
    token = sessions.start(owner_row.id, owner_row.tenant_id)
    target = safe_next(next_path)
    response = (JSONResponse({"ok": True, "next": target}, status_code=status_json) if wants_json(request)
                else RedirectResponse(target, status_code=303))
    # read once by welcome.js on the next page, which shows the success tick and deletes it
    response.set_cookie("resolv_welcome", welcome, max_age=60, path="/", samesite="lax",
                        secure=config.cookie_secure(request))
    return set_session(response, request, token)


# ---- A2 log in ----------------------------------------------------------------------------

@router.get("/login")
def login_page(request: Request, next: str = ""):
    current = _signed_in(request)
    if current:  # a page, not a jump: the browser's Back button must not bounce into the console again
        return _already(request, current, safe_next(next))
    if request.cookies.get(config.SESSION_COOKIE):
        # a session cookie that no longer works: expired, or revoked by a password change elsewhere
        back = "/login" + (f"?next={quote(safe_next(next), safe='')}" if next else "")
        return clear_session(render(request, "expired.html", back=back))
    return render(request, "login.html", next=safe_next(next) if next else "")


@router.post("/login")
async def login(request: Request):
    data = await body(request)
    email, password, next_path = data.get("email", ""), data.get("password", ""), data.get("next", "")
    context = {"email": email, "next": next_path}
    if not edge.turnstile_passes(data.get("cf-turnstile-response", ""), edge.client_ip(request)):
        auth_event(request, "bot_check", "refused")
        return reply(request, status=400, detail="Please complete the check and try again", template="login.html", **context)
    if limits.login_locked(email):
        auth_event(request, "lockout", "refused")
        seconds = limits.login_lock_remaining(email)
        minutes = (seconds + 59) // 60
        detail = f"Too many attempts. Try again in {minutes} minute{'' if minutes == 1 else 's'}."
        if wants_json(request):
            return reply(request, status=429, detail=detail)
        return render(request, "login.html", status_code=429, error=detail, lock_seconds=seconds, **context)
    row = accounts.check_password(email, password)
    if row is None:
        limits.note_login_failure(email)
        auth_event(request, "login", "failed")
        if limits.login_locked(email):
            auth_event(request, "lockout", "started")
        return reply(request, status=401, detail=INVALID, template="login.html", **context)
    limits.note_login_success(email)
    auth_event(request, "login", "ok")
    return _land(request, row, next_path)


# ---- A1 sign up ---------------------------------------------------------------------------

@router.get("/signup")
def signup_page(request: Request):
    current = _signed_in(request)
    if current:
        return _already(request, current)
    return render(request, "signup.html")


@router.post("/signup")
async def signup(request: Request):
    data = await body(request)
    context = {"email": data.get("email", ""), "brand": data.get("brand", "")}
    ip = edge.client_ip(request)
    if not edge.turnstile_passes(data.get("cf-turnstile-response", ""), ip):
        auth_event(request, "bot_check", "refused")
        return reply(request, status=400, detail="Please complete the check and try again", template="signup.html", **context)
    if not limits.take_signup_slot(ip):
        auth_event(request, "signup", "limited")
        return reply(request, status=429, detail="Too many sign-ups from this network. Try again later.",
                     template="signup.html", **context)
    email, password, brand = data.get("email", ""), data.get("password", ""), data.get("brand", "").strip()
    fields = accounts.sign_up_errors(email, password, brand)
    row = None
    if not fields:
        try:
            row = accounts.create(email, password, brand)
        except ValueError as exc:  # taken between the check and the insert
            fields = {"email": str(exc)}
        except Exception as exc:
            _report(request, exc)
            auth_event(request, "signup", "failed")
            return reply(request, status=500, detail=SERVER_ERROR, template="signup.html", **context)
    if fields:
        auth_event(request, "signup", "refused")
        if wants_json(request):
            return reply(request, status=400, detail=" ".join(fields.values()), fields=fields)
        return render(request, "signup.html", status_code=400, fields=fields, **context)
    auth_event(request, "signup", "ok", method="password")
    return _land(request, row, "/app/brand", status_json=201, welcome="signup")


# ---- A5 log out ---------------------------------------------------------------------------

@router.post("/logout")
async def logout(request: Request):
    after = (await body(request)).get("next", "")
    target = after if after in {"/signup", "/login"} else "/login?signed_out=1"
    sessions.end(request.cookies.get(config.SESSION_COOKIE))
    auth_event(request, "logout", "ok")
    response = JSONResponse({"ok": True}) if wants_json(request) else RedirectResponse(target, status_code=303)
    return clear_session(response)


# ---- A3 forgot and reset ------------------------------------------------------------------

SENT = "If that email has an account, we've sent a link to reset the password. It works for one hour."


@router.get("/forgot-password")
def forgot_page(request: Request):
    return render(request, "forgot.html")


@router.post("/forgot-password")
async def forgot(request: Request):
    data = await body(request)
    ip = edge.client_ip(request)
    if not edge.turnstile_passes(data.get("cf-turnstile-response", ""), ip):
        auth_event(request, "bot_check", "refused")
        return reply(request, status=400, detail="Please complete the check and try again", template="forgot.html")
    if limits.take_slot("reset-ip", ip, 20, 3600) and limits.take_slot("reset-email", data.get("email", ""), 5, 3600):
        # sent after the reply, so an account's email takes no longer to answer than an unknown one
        later = BackgroundTask(reset.request_reset, data.get("email", ""), config.public_url(request))
    else:
        later = None
    auth_event(request, "reset", "requested")
    if wants_json(request):
        return JSONResponse({"ok": True, "detail": SENT}, background=later)
    page = render(request, "forgot.html", sent=True, sent_to=data.get("email", "").strip())
    page.background = later
    return page


@router.get("/reset-password")
def reset_page(request: Request, token: str = ""):
    try:
        reset.token_owner(token)
    except ValueError as exc:
        return render(request, "reset.html", status_code=400, expired=str(exc))
    return render(request, "reset.html", token=token)


@router.post("/reset-password")
async def reset_password(request: Request):
    data = await body(request)
    token, password = data.get("token", ""), data.get("password", "")
    if "confirm" in data and data["confirm"] != password:
        return reply(request, status=400, detail="Passwords don't match", template="reset.html", token=token,
                     fields={"confirm": "Passwords don't match"})
    try:
        owner_id = reset.complete(token, password)
    except ValueError as exc:
        auth_event(request, "reset", "refused")
        expired = "expired" in str(exc)
        return reply(request, status=400, detail=str(exc), template="reset.html",
                     token="" if expired else token, expired=str(exc) if expired else "")
    auth_event(request, "reset", "ok")
    row = accounts.get(owner_id)
    response = _land(request, row, "/app?notice=password-updated")
    return response


# ---- A1/A2 with Google --------------------------------------------------------------------

def _redirect_uri(request: Request) -> str:
    return config.public_url(request) + "/auth/google/callback"


@router.get("/auth/google/start")
def google_start(request: Request, next: str = ""):
    if not config.google_configured():
        return reply(request, status=404, detail="Google sign-in is not set up", template="error.html")
    from resolv.auth import google

    state, nonce, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    with SessionLocal() as db:
        db.add(OAuthStateRow(id=digest(state), provider="google", nonce=nonce, verifier=verifier,
                             next_path=safe_next(next) if next else ""))
        db.commit()
    response = RedirectResponse(google.authorize_url(redirect_uri=_redirect_uri(request), state=state,
                                                     nonce=nonce, verifier=verifier), status_code=303)
    response.set_cookie(config.STATE_COOKIE, state, httponly=True, samesite="lax", path="/auth",
                        secure=config.cookie_secure(request), max_age=STATE_SECONDS)
    return response


def _take_state(state: str, provider: str, *, tenant_id: str = "", shop: str = ""):
    """The state row if it is genuine, unused, fresh and for this provider (and tenant/shop); else None."""
    with SessionLocal() as db:
        row = db.get(OAuthStateRow, digest(state or ""))
        if (row is None or row.used_at is not None or row.provider != provider
                or row.created_at + timedelta(seconds=STATE_SECONDS) <= datetime.utcnow()
                or (tenant_id and row.tenant_id != tenant_id) or (shop and row.shop != shop)):
            return None
        row.used_at = datetime.utcnow()
        db.commit()
        db.refresh(row)
        db.expunge(row)
        return row


@router.get("/auth/google/callback")
def google_callback(request: Request, state: str = "", code: str = "", error: str = ""):
    from resolv.auth import google

    cookie_state = request.cookies.get(config.STATE_COOKIE, "")
    if error or not state or not code or not hmac.compare_digest(cookie_state, state):
        auth_event(request, "google", "bad_state")
        return reply(request, status=400, detail="That sign-in link is no longer valid. Try again.", template="error.html")
    row = _take_state(state, "google")
    if row is None:
        return reply(request, status=400, detail="That sign-in link is no longer valid. Try again.", template="error.html")
    try:
        claims = google.check_claims(google.exchange_code(code, row.verifier, _redirect_uri(request)),
                                     client_id=config.env("GOOGLE_CLIENT_ID"), nonce=row.nonce)
    except ValueError as exc:
        auth_event(request, "google", "refused")
        return reply(request, status=403, detail=f"Google sign-in failed: {exc}", template="error.html")
    owner = accounts.find(claims["email"])
    first = owner is None
    if first:
        owner = accounts.create_without_password(claims["email"], claims.get("name") or "")
    auth_event(request, "google", "ok", first=first)
    response = _land(request, owner, row.next_path or ("/app/brand" if first else "/app"),
                     welcome="signup" if first else "signin")
    response.delete_cookie(config.STATE_COOKIE, path="/auth")
    return response


# ---- the brand's logo, public (the shopper widget shows it) -----------------------------------

@router.get("/brand/{tenant_id}/logo")
def brand_logo(tenant_id: str):
    from fastapi.responses import Response

    from resolv.brand.profile import logo_file

    found = logo_file(tenant_id) if len(tenant_id) <= 64 else None
    if found is None:
        return Response(status_code=404)
    kind, data = found
    return Response(data, media_type=kind, headers={
        "Cache-Control": "public, max-age=300",
        "X-Content-Type-Options": "nosniff",
        # an SVG opened on its own can never run script or load anything
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
    })
