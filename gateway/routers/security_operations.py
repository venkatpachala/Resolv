import secrets
from fastapi import APIRouter,Request,HTTPException
from pydantic import BaseModel,Field,ConfigDict
from typing import Literal
from identity.security_sessions import lookup
from db.session import SessionLocal
from controlplane.tenant_context import use_tenant
from gateway.routers.desk import staff
from controlplane.security_controls import pause,decide
from db.models import IntakeRequestRow

router=APIRouter(tags=['security-operations'])


class PauseInput(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    paused:bool
    reason:Literal['merchant_request','security_review','support_request','provider_pending','policy_review','other']


class DecisionInput(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    status:Literal['APPROVED','DECLINED','CANCELLED']
    reason:Literal['merchant_request','security_review','support_request','provider_pending','policy_review','other']
    checklist:dict[str,bool]=Field(default_factory=dict,max_length=10)


class PauseResponse(BaseModel):
    paused:bool
    source:Literal['merchant','ops']
    financial_actions_enabled:Literal[False]=False
    order_checks_enabled:Literal[False]=False


class DecisionResponse(BaseModel):
    id:str
    status:Literal['APPROVED','DECLINED','CANCELLED']
    enabled:Literal[False]=False
    provider_qualification_required:Literal[True]=True


def ops(request):
    if request.headers.get('authorization'):raise HTTPException(403,'Operations session required')
    actor=lookup(request.cookies.get('d2c_ops'),'ops')
    if not actor:raise HTTPException(401,'Operations session required')
    return actor


@router.post('/v1/desk/pause',response_model=PauseResponse)
def merchant_pause(body:PauseInput,request:Request):
    principal=staff(request)
    with use_tenant(principal.tenant_id),SessionLocal()as db:
        result=pause(db,principal.tenant_id,'merchant',body.paused,principal.key_id,body.reason,getattr(request.state,'request_id',''))
        db.commit();return result


@router.post('/v1/ops/brands/{tenant}/pause',response_model=PauseResponse)
def ops_pause(tenant:str,body:PauseInput,request:Request):
    actor=ops(request)
    with use_tenant(tenant),SessionLocal()as db:
        result=pause(db,tenant,'ops',body.paused,actor['actor_id'],body.reason,getattr(request.state,'request_id',''))
        db.commit();return result


@router.post('/v1/ops/order-check-requests/{identity}/decision',response_model=DecisionResponse)
def decision(identity:str,body:DecisionInput,request:Request):
    actor=ops(request)
    # Pre-auth global intake enumeration is forbidden. Ops resolves a request using
    # a required explicit tenant scope, never a merchant principal/header role.
    tenant=request.headers.get('x-ops-tenant','')
    if not tenant or len(tenant)>64:raise HTTPException(422,'Explicit operations tenant scope required')
    with use_tenant(tenant),SessionLocal()as db:
        result=decide(db,identity,body.status,actor['actor_id'],body.reason,getattr(request.state,'request_id',''),body.checklist)
        db.commit();return result
