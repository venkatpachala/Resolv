"""Opaque server-revocable sessions. Standard random tokens and SHA256 digests."""
import hashlib
import os
import secrets
from datetime import datetime,timedelta
from sqlalchemy import select,update
from db.session import SessionLocal
from db.models import SecuritySessionRow,OwnerAccountRow,AuthLockRow,SecurityAuditRow


def digest(value):return hashlib.sha256(value.encode()).hexdigest()


_UNSET=object()


def credential(domain,actor,db,*,state=_UNSET,account=_UNSET):
    if state is _UNSET:state=db.get(AuthLockRow,digest('disabled:'+domain+':'+actor))
    if state and state.disabled:return ''
    if domain=='owner':
        row=db.get(OwnerAccountRow,actor) if account is _UNSET else account
        return row.password_hash if row else ''
    if domain=='ops' and actor==os.getenv('OPS_USER',''):
        return os.getenv('OPS_PASSWORD','')
    return ''


def issue(domain,actor,tenant=None,now=None,expected_password=None):
    now=now or datetime.utcnow()
    token=secrets.token_urlsafe(32)
    with SessionLocal()as db:
        if domain=='owner':
            account=db.get(OwnerAccountRow,actor,with_for_update=True)
            if not account or account.tenant_id!=tenant:raise ValueError('Account scope mismatch')
            if expected_password is not None:
                from identity.accounts import verify_password
                if not account or not verify_password(expected_password,account.password_hash):
                    from fastapi import HTTPException
                    raise HTTPException(401,'Credentials changed; sign in again')
        _stage_session(db, token, domain, actor, tenant, now)
        db.commit()
    return token


def _stage_session(db, token, domain, actor, tenant, now):
    value = credential(domain, actor, db)
    if not value:
        raise ValueError("Account unavailable")
    db.add(SecuritySessionRow(
        id=digest(token), domain=domain, actor_id=actor, tenant_id=tenant,
        credential_digest=digest(value),
        expires_at=now + timedelta(hours=12 if domain == "owner" else 8), last_seen_at=now,
    ))
    audit(db, domain, actor, "session_issue", domain + ":" + actor, tenant)


def stage_owner_session(db, account, now):
    """Use the canonical owner-session record in an identity transaction."""
    token = secrets.token_urlsafe(32)
    _stage_session(db, token, "owner", account.id, account.tenant_id, now)
    return token


def lookup(token,domain,now=None,*,fresh=False):
    if not token or len(token)>128:return None
    from identity.request_auth import cached,remember,remember_principal,forget_session
    explicit_time=now is not None
    now=now or datetime.utcnow()
    identity=digest(token)
    if fresh or explicit_time:forget_session(domain,identity)
    if not fresh and not explicit_time:
        previous=cached('session:'+domain,identity,now=now)
        if previous is not None:return dict(previous)
    with SessionLocal()as db:
        row=db.get(SecuritySessionRow,identity)
        if row is None or row.domain!=domain or row.revoked_at or row.expires_at<=now or row.last_seen_at<=now-timedelta(minutes=30):return None
        state=db.get(AuthLockRow,digest('disabled:'+domain+':'+row.actor_id))
        account=db.get(OwnerAccountRow,row.actor_id) if domain=='owner'else None
        value=credential(domain,row.actor_id,db,state=state,account=account)
        if domain=='owner':
            if not account or account.tenant_id!=row.tenant_id:return None
        if state and state.disabled or not value or row.credential_digest!=digest(value):return None
        result={'id':row.id,'actor_id':row.actor_id,'tenant_id':row.tenant_id,'domain':domain}
        row_expires=row.expires_at
        # Conditional refresh cannot revive a concurrently revoked session.
        changed=db.execute(update(SecuritySessionRow).where(SecuritySessionRow.id==row.id,SecuritySessionRow.revoked_at.is_(None)).values(last_seen_at=now)).rowcount
        if changed!=1:return None
        db.commit()
        remember_principal(result)
        if not fresh and not explicit_time:remember('session:'+domain,identity,dict(result),min(row_expires,now+timedelta(minutes=30)))
        return result


def revoke(token,domain):
    if not token:return
    from identity.request_auth import forget_session
    forget_session(domain,digest(token))
    with SessionLocal()as db:
        row=db.get(SecuritySessionRow,digest(token))
        if row and row.domain==domain:
            row.revoked_at=datetime.utcnow()
            audit(db,domain,row.actor_id,"session_revoke",domain+":"+row.actor_id,row.tenant_id)
        db.commit()


def revoke_actor(db,domain,actor):
    db.execute(update(SecuritySessionRow).where(SecuritySessionRow.domain==domain,SecuritySessionRow.actor_id==actor).values(revoked_at=datetime.utcnow()))


def audit(db,actor_type,actor,operation,resource,tenant=None,request_id='',reason='',outcome='success'):
    from controlplane.tenant_context import current_scope
    request_id=request_id or current_scope().request_id or secrets.token_hex(16)
    db.add(SecurityAuditRow(id=secrets.token_hex(16),tenant_id=tenant,actor_type=actor_type,actor_id=actor,
        operation=operation,resource_id=resource,request_id=request_id[:128],outcome=outcome,reason=reason[:128]))
