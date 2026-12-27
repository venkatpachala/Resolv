"""Google authorization routes. Only the canonical owner domain can be issued."""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from gateway import owner_ui
from identity.federation import google_session
from identity.google_auth import (
    FLOW_COOKIE, FLOW_TTL_SECONDS, GoogleConfig, GoogleFlowError, GoogleRateLimited, begin, consume, exchange,
)
from identity.owner_session import COOKIE_NAME
from identity.security_sessions import revoke

router = APIRouter(tags=["authentication-security"])
FLOW_PATH = "/v1/auth/google"
HEADERS = {"cache-control": "no-store", "referrer-policy": "no-referrer"}


def _config(request):
    config = GoogleConfig.from_env()
    if config is None or str(request.base_url).rstrip("/") != config.origin:
        return None
    return config


def _redirect(path):
    return RedirectResponse(path, status_code=303, headers=HEADERS)


def _clear(response):
    response.delete_cookie(FLOW_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    return response


@router.get(FLOW_PATH + "/start", response_class=RedirectResponse, status_code=303)
def google_start(request: Request, next: str = ""):
    config = _config(request)
    if config is None:
        raise HTTPException(503, "Google sign-in is unavailable.", headers=HEADERS)
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Start sign-in from Resolv.", headers=HEADERS)
    try:
        target, binding = begin(config, owner_ui.safe_return(next[:512]), request.client.host if request.client else "unknown")
    except GoogleRateLimited:
        raise HTTPException(429, "Too many sign-in attempts.", headers=HEADERS) from None
    except GoogleFlowError:
        return _redirect("/login?google=unavailable")
    response = _redirect(target)
    response.set_cookie(FLOW_COOKIE, binding, max_age=FLOW_TTL_SECONDS, path="/",
                        secure=True, httponly=True, samesite="lax")
    return response


@router.get(FLOW_PATH + "/callback", response_class=RedirectResponse, status_code=303)
def google_callback(request: Request):
    error = "/login?google=unavailable"
    config = _config(request)
    if config is None:
        return _clear(_redirect(error))
    args = request.query_params
    if any(len(args.getlist(name)) > 1 for name in ("state", "code", "error")):
        return _redirect(error)
    try:
        attempt = consume(args.get("state"), request.cookies.get(FLOW_COOKIE))
    except GoogleFlowError:
        return _clear(_redirect(error))
    if attempt is None:
        return _redirect(error)
    if args.get("error"):
        return _clear(_redirect(error))
    try:
        identity = exchange(config, args.get("code", ""), attempt)
        session, created = google_session(identity)
    except GoogleFlowError:
        return _clear(_redirect(error))
    revoke(request.cookies.get(COOKIE_NAME), "owner")
    target = "/app/install" if created else owner_ui.safe_return(attempt.return_to)
    return _clear(owner_ui.set_owner_cookie(_redirect(target), session, request))
