"""Supervisor queue page. The customer widget does not link here."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from identity.ops_session import COOKIE_NAME, TTL_SECONDS, credentials_match, issue_ops_token

router = APIRouter(tags=["ops"])
_PAGE = Path(__file__).resolve().parents[2] / "ops" / "index.html"


class LoginBody(BaseModel):
    username: str = Field(min_length=1,max_length=128)
    password: str = Field(min_length=1,max_length=256)


@router.get("/ops")
def ops_page():
    if not _PAGE.is_file():
        raise HTTPException(status_code=404, detail="ops page missing")
    return FileResponse(_PAGE)


@router.post("/v1/ops/login")
def ops_login(body: LoginBody, request: __import__("fastapi",fromlist=["Request"]).Request):
    from controlplane.shared_limits import allow
    if not allow("ops-login-ip:"+(request.client.host if request.client else "unknown"),30,900):
        raise HTTPException(429,"Please try again later")
    from identity.passwords import authenticate_attempt
    result=authenticate_attempt("ops",body.username,body.password,credentials_match)
    if not result:
        from identity.passwords import lockout_remaining
        raise HTTPException(status_code=401, detail="invalid credentials",headers={"Retry-After":str(lockout_remaining('ops',body.username))} if result is None else None)
    from identity.security_sessions import revoke
    revoke(request.cookies.get(COOKIE_NAME),"ops")
    response = JSONResponse({"role": "supervisor"})
    response.set_cookie(
        key=COOKIE_NAME,
        value=issue_ops_token(),
        httponly=True,
        secure=__import__("controlplane.settings",fromlist=["cookie_secure"]).cookie_secure(),
        samesite="lax",
        max_age=TTL_SECONDS,
        path="/",
    )
    return response
