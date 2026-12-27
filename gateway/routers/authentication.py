"""Security lifecycle DTOs; owner/ops identity domains remain separate."""
from fastapi import APIRouter, Request, HTTPException, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel,Field,ConfigDict,ValidationError
from starlette.concurrency import run_in_threadpool
from typing import Literal
from identity.security_sessions import lookup,revoke,digest
from identity.owner_session import COOKIE_NAME as OWNER
from identity.ops_session import COOKIE_NAME as OPS
from identity.passwords import request_reset,reset_password,change_password
from gateway import owner_ui

router=APIRouter(tags=['authentication-security'])


class SecurityInput(BaseModel):
    model_config=ConfigDict(extra="forbid")


class ForgotPassword(SecurityInput):
    email:str=Field(min_length=3,max_length=256,pattern=r'^[^\s@]+@[^\s@]+\.[^\s@]+$')


class ResetPassword(SecurityInput):
    token:str=Field(min_length=32,max_length=128)
    password:str=Field(min_length=8,max_length=256)


class ChangePassword(SecurityInput):
    current_password:str=Field(min_length=1,max_length=256)
    new_password:str=Field(min_length=8,max_length=256)


class OwnerSessionResponse(BaseModel):
    role:Literal['owner']='owner'
    tenant_id:str
    csrf_token:str


class OpsSessionResponse(BaseModel):
    role:Literal['ops']='ops'
    actor_id:str
    csrf_token:str


class RecoveryResponse(BaseModel):
    message:str


class LoginRequiredResponse(BaseModel):
    ok:Literal[True]=True
    login_required:Literal[True]=True


class LogoutResponse(BaseModel):
    ok:Literal[True]=True


def body_contract(model: type[SecurityInput], **form_fields):
    schema = model.model_json_schema()
    form_schema = {**schema, "properties": {**schema["properties"], "_csrf": {"type": "string"}, **form_fields}}
    return {"requestBody": {"required": True, "content": {
        "application/json": {"schema": schema},
        "application/x-www-form-urlencoded": {"schema": form_schema},
    }}}


async def read_input(request: Request, model: type[SecurityInput], *, confirm: bool = False):
    try:
        if owner_ui.has_form_body(request):
            raw = await request.form()
            values = {key: value for key, value in raw.items() if key not in {"_csrf", "confirm"}}
            if confirm and raw.get("password") != raw.get("confirm"):
                raise HTTPException(422, "Passwords do not match")
            if isinstance(values.get("email"), str):
                values["email"] = values["email"].strip()
        else:
            values = await request.json()
        return model.model_validate(values)
    except (ValidationError, ValueError):
        raise HTTPException(422, "Request validation failed") from None


def _clear_owner(response):
    response.headers["cache-control"] = "no-store"
    response.delete_cookie(OWNER, path="/")
    response.delete_cookie("d2c_csrf", path="/")
    return response


@router.get("/v1/auth/session", response_model=OwnerSessionResponse)
def session(request: Request, response: Response):
    owner = lookup(request.cookies.get(OWNER), "owner")
    if not owner:
        raise HTTPException(401, "Session expired")
    from security.browser import csrf
    response.headers["cache-control"] = "no-store"
    return {"role": "owner", "tenant_id": owner["tenant_id"], "csrf_token": csrf(request.cookies[OWNER])}


@router.get("/forgot-password", response_class=HTMLResponse, include_in_schema=False)
def forgot_page(request: Request):
    return owner_ui.render(request, "forgot.html")


@router.get("/reset-password", response_class=HTMLResponse, include_in_schema=False)
def reset_page(request: Request):
    return owner_ui.render(request, "reset.html")


@router.get("/app/account", response_class=HTMLResponse, include_in_schema=False)
def account(request: Request):
    return owner_ui.account_page(request)


@router.post("/v1/auth/forgot-password", response_model=RecoveryResponse, openapi_extra=body_contract(ForgotPassword))
async def forgot(request: Request):
    from controlplane.shared_limits import allow
    form = owner_ui.has_form_body(request)
    try:
        body = await read_input(request, ForgotPassword)
        ip = request.client.host if request.client else "unknown"
        if not allow("recovery-ip:" + ip, 20, 900) or not allow("recovery-email:" + digest(body.email.lower()), 3, 900):
            raise HTTPException(429, "Please try again later")
        await run_in_threadpool(request_reset, body.email)
    except HTTPException as exc:
        if not form:
            raise
        message = "Enter a valid email" if exc.status_code == 422 else exc.detail
        return owner_ui.render(request, "forgot.html", status_code=exc.status_code, error=message)
    if form:
        return owner_ui.render(request, "forgot.html", sent=True)
    return {"message": "If the account exists, a reset link will be sent."}


@router.post("/v1/auth/reset-password", response_model=LoginRequiredResponse,
             openapi_extra=body_contract(ResetPassword, confirm={"type": "string"}))
async def reset(request: Request):
    form = owner_ui.has_form_body(request)
    try:
        body = await read_input(request, ResetPassword, confirm=form)
        await run_in_threadpool(reset_password, body.token, body.password)
    except HTTPException as exc:
        if not form:
            raise
        return owner_ui.render(request, "reset.html", status_code=exc.status_code,
                               expired=True, error=exc.detail if exc.status_code == 422 else "")
    if form:
        return _clear_owner(RedirectResponse("/login?password_updated=1", status_code=303))
    # Issuing a new session always requires a fresh login after credential replacement.
    return _clear_owner(JSONResponse({"ok": True, "login_required": True}))


@router.post("/v1/auth/password", response_model=LoginRequiredResponse, openapi_extra=body_contract(ChangePassword))
async def change(request: Request):
    owner = lookup(request.cookies.get(OWNER), "owner")
    if not owner:
        raise HTTPException(401, "Session expired")
    form = owner_ui.has_form_body(request)
    try:
        body = await read_input(request, ChangePassword)
        await run_in_threadpool(change_password, owner["actor_id"], body.current_password, body.new_password)
    except HTTPException as exc:
        if not form:
            raise
        return owner_ui.account_page(request, status_code=exc.status_code, error=exc.detail)
    if form:
        return _clear_owner(RedirectResponse("/login?password_updated=1", status_code=303))
    return _clear_owner(JSONResponse({"ok": True, "login_required": True}))


@router.post('/v1/ops/logout',response_model=LogoutResponse)
def ops_logout(request:Request):
    revoke(request.cookies.get(OPS),'ops')
    response=JSONResponse({'ok':True});response.delete_cookie(OPS,path='/')
    return response


@router.get('/v1/ops/session',response_model=OpsSessionResponse)
def ops_session(request:Request):
    actor=lookup(request.cookies.get(OPS),'ops')
    if not actor:raise HTTPException(401,'Session expired')
    return {'role':'ops','actor_id':actor['actor_id'],'csrf_token':__import__('security.browser',fromlist=['csrf']).csrf(request.cookies.get(OPS,''))}
