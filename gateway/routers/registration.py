"""HTML and typed API for the anonymous mailbox-verification lifecycle."""

from hmac import compare_digest
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import Field
from starlette.concurrency import run_in_threadpool

from controlplane.settings import cookie_secure
from gateway import owner_ui
from gateway.routers.authentication import SecurityInput, body_contract, read_input
from identity.registration import (
    COOKIE, FLOW_SECONDS, RegistrationError, flow_csrf, resend_verification, verification_view, verify_email,
)
from identity.security_sessions import revoke

router = APIRouter(tags=["authentication-security"])
NO_STORE = {"cache-control": "no-store"}
GENERIC = "If this address can be registered, a verification code will be queued."


class SignupInput(SecurityInput):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=256)
    brand: str = Field("", max_length=128)


class SignupPendingResponse(SecurityInput):
    status: Literal["verification_required"] = "verification_required"
    message: str = GENERIC
    csrf_token: str


class VerifyInput(SecurityInput):
    code: str = Field(pattern=r"^[0-9]{6}$")


class VerifiedResponse(SecurityInput):
    ok: Literal[True] = True
    tenant_id: str


class ResendInput(SecurityInput):
    pass


class ResendResponse(SecurityInput):
    status: Literal["verification_required"] = "verification_required"
    message: str = GENERIC


def signup_result(request, token, form):
    response = (RedirectResponse("/verify-email", status_code=303, headers=NO_STORE) if form else
                JSONResponse(SignupPendingResponse(csrf_token=flow_csrf(token)).model_dump(), 202, headers=NO_STORE))
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax",
                        secure=cookie_secure() or request.url.scheme == "https", max_age=FLOW_SECONDS, path="/")
    return response


def _page(request, token, *, status=200, error="", notice=""):
    try:
        view = verification_view(token)
        proof = flow_csrf(token)
    except RegistrationError as exc:
        return owner_ui.render(request, "signup.html", status_code=exc.status, error=str(exc))
    if view is None:
        return RedirectResponse("/signup", status_code=303, headers=NO_STORE)
    return owner_ui.render(request, "verify_email.html", status_code=status, csrf_proof=proof,
                           masked_email=view.masked_email, resend_seconds=view.resend_seconds,
                           challenge_exhausted=view.challenge_exhausted, verification_expired=view.verification_expired,
                           flow_expired=view.flow_expired, notice=notice, error=error)


@router.get("/verify-email", response_class=HTMLResponse, include_in_schema=False)
def verification_page(request: Request, resent: bool = False):
    return _page(request, request.cookies.get(COOKIE), notice=GENERIC if resent else "")


async def _proof(request, token):
    expected = flow_csrf(token)
    submitted = request.headers.get("X-CSRF-Token", "")
    if owner_ui.has_form_body(request):
        submitted = str((await request.form()).get("_csrf", ""))
    if not expected or not compare_digest(expected.encode(), submitted.encode()):
        raise RegistrationError("Verification request could not be confirmed. Start again.", 403)


def _source(request):
    return request.client.host if request.client else "unknown"


@router.post("/v1/auth/verify-email", response_model=VerifiedResponse, openapi_extra=body_contract(VerifyInput),
             responses={303: {"description": "Verified and redirected."}, 400: {"description": "Invalid challenge."},
                        403: {"description": "Pending-flow proof required."}, 429: {"description": "Attempt limit."}})
async def verify(request: Request):
    token = request.cookies.get(COOKIE)
    form = owner_ui.has_form_body(request)
    try:
        await _proof(request, token)
        body = await read_input(request, VerifyInput)
        tenant, session = await run_in_threadpool(verify_email, token, body.code, _source(request))
    except (HTTPException, RegistrationError) as exc:
        status, message = ((exc.status, str(exc)) if isinstance(exc, RegistrationError) else (exc.status_code, exc.detail))
        if form:
            return _page(request, token, status=status, error=message)
        return JSONResponse({"detail": message}, status, headers=NO_STORE)
    response = (RedirectResponse("/app/install", status_code=303) if form else
                JSONResponse(VerifiedResponse(tenant_id=tenant).model_dump()))
    response.delete_cookie(COOKIE, path="/", secure=cookie_secure() or request.url.scheme == "https",
                           httponly=True, samesite="lax")
    if form:
        response.set_cookie("resolv_welcome", "signup", max_age=15, secure=cookie_secure(), samesite="lax")
    revoke(request.cookies.get("d2c_owner"), "owner")
    return owner_ui.set_owner_cookie(response, session, request)


@router.post("/v1/auth/resend-verification", response_model=ResendResponse, openapi_extra=body_contract(ResendInput),
             responses={303: {"description": "Return to verification."}, 400: {"description": "Expired flow."},
                        403: {"description": "Pending-flow proof required."}, 429: {"description": "Resend cooldown or limit."}})
async def resend(request: Request):
    token = request.cookies.get(COOKIE)
    form = owner_ui.has_form_body(request)
    try:
        await _proof(request, token)
        if not form and await request.body():
            await read_input(request, ResendInput)
        await run_in_threadpool(resend_verification, token, _source(request))
    except (HTTPException, RegistrationError) as exc:
        status, message = ((exc.status, str(exc)) if isinstance(exc, RegistrationError) else (exc.status_code, exc.detail))
        if form:
            return _page(request, token, status=status, error=message)
        return JSONResponse({"detail": message}, status, headers=NO_STORE)
    return (RedirectResponse("/verify-email?resent=1", status_code=303, headers=NO_STORE) if form else
            JSONResponse(ResendResponse().model_dump(), headers=NO_STORE))
