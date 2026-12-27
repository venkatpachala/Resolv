"""Attributed pause sources and order-check decisions; no provider enablement."""
from datetime import datetime
import hashlib,secrets
from sqlalchemy import select
from fastapi import HTTPException
from db.session import SessionLocal
from db.models import TenantPauseRow,TenantAccountRow,IntakeRequestRow
from identity.security_sessions import audit


def pause(db,tenant,source,active,actor,reason,request_id=''):
    row=db.get(TenantAccountRow,tenant,with_for_update=True)
    if row is None:raise HTTPException(404,'Brand not found')
    identity=tenant+':'+source
    state=db.get(TenantPauseRow,identity)
    if state is None:
        state=TenantPauseRow(id=identity,tenant_id=tenant,source=source,actor_id=actor,reason=reason,active=active);db.add(state)
    state.active=active;state.actor_id=actor;state.reason=reason;state.updated_at=datetime.utcnow()
    db.flush()
    ops=db.get(TenantPauseRow,tenant+':ops')
    if source=='merchant' and not active and ops and ops.active:raise HTTPException(403,'Operations pause requires operations resume')
    states=db.execute(select(TenantPauseRow).where(TenantPauseRow.tenant_id==tenant,TenantPauseRow.active.is_(True))).scalars().all()
    row.killed_at=datetime.utcnow()if states else None
    audit(db,source,actor,'tenant_pause'if active else'tenant_resume',tenant,tenant,request_id,reason='ops_policy'if source=='ops'else'merchant_request')
    return {'paused':bool(states),'source':source,'financial_actions_enabled':False,'order_checks_enabled':False}


def decide(db,identity,status,actor,reason,request_id='',checklist=None):
    row=db.get(IntakeRequestRow,identity,with_for_update=True)
    if row is None or not row.kind.startswith('order_checks_'):raise HTTPException(404,'Request not found')
    current=row.kind.removeprefix('order_checks_').upper()
    from db.models import PlatformEventRow
    event_id=hashlib.sha256(('order-decision:'+identity).encode()).hexdigest()
    previous=db.get(PlatformEventRow,event_id)
    if current==status:
        if previous and (previous.payload_json.get('reason')!=reason or previous.payload_json.get('checklist')!=(checklist or {})):
            raise HTTPException(409,'Decision replay payload conflicts')
        return {'id':identity,'status':status,'enabled':False,'provider_qualification_required':True}
    if current!='PENDING':raise HTTPException(409,'Request already decided')
    if status=='APPROVED' and not all((checklist or {}).get(k) is True for k in ('owner_contact_verified','scope_reviewed','provider_remains_disabled')):raise HTTPException(409,'Review checklist required')
    row.kind='order_checks_'+status.lower()
    # Decision metadata is separate from client-controlled intake text.
    audit(db,'ops',actor,'order_checks_'+status.lower(),identity,row.tenant_id,request_id,reason='review_completed')
    from db.models import PlatformEventRow
    db.add(PlatformEventRow(id=event_id,tenant_id=row.tenant_id,event_type='order_checks.decision',payload_json={'request_id':identity,'status':status,'actor':actor,'reason':reason,'decided_at':datetime.utcnow().isoformat(),'checklist':checklist or {}}))
    return {'id':identity,'status':status,'enabled':False,'provider_qualification_required':True}
