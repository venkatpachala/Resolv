"""Security lifecycle DTOs; owner/ops identity domains remain separate."""
import os
from urllib.parse import urlsplit
from fastapi import APIRouter,Request,HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel,Field,ConfigDict
from typing import Literal
from identity.security_sessions import lookup,revoke,digest
from identity.owner_session import COOKIE_NAME as OWNER
from identity.ops_session import COOKIE_NAME as OPS
from identity.passwords import request_reset,reset_password,change_password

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


@router.get('/v1/auth/session',response_model=OwnerSessionResponse)
def session(request:Request):
    owner=lookup(request.cookies.get(OWNER),'owner')
    if not owner:raise HTTPException(401,'Session expired')
    return {'role':'owner','tenant_id':owner['tenant_id'],'csrf_token':__import__('security.browser',fromlist=['csrf']).csrf(request.cookies.get(OWNER,''))}


@router.post('/v1/auth/forgot-password',response_model=RecoveryResponse)
def forgot(body:ForgotPassword,request:Request):
    from controlplane.shared_limits import allow
    ip=request.client.host if request.client else 'unknown'
    if not allow('recovery-ip:'+ip,20,900) or not allow('recovery-email:'+digest(body.email.lower()),3,900):
        raise HTTPException(429,'Please try again later')
    request_reset(body.email)
    return {'message':'If the account exists, a reset link will be sent.'}


@router.post('/v1/auth/reset-password',response_model=LoginRequiredResponse)
def reset(body:ResetPassword):
    tenant=reset_password(body.token,body.password)
    # Password reset deliberately requires a fresh login, never silently reuses old cookies.
    return {'ok':True,'login_required':True}


@router.post('/v1/auth/password',response_model=LoginRequiredResponse)
def change(body:ChangePassword,request:Request):
    owner=lookup(request.cookies.get(OWNER),'owner')
    if not owner:raise HTTPException(401,'Session expired')
    change_password(owner['actor_id'],body.current_password,body.new_password)
    response=JSONResponse({'ok':True,'login_required':True})
    response.delete_cookie(OWNER,path='/')
    return response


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
