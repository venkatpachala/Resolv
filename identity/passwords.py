"""Persistent password recovery and locked credential changes; no delivery IO here."""
import os
import secrets
from datetime import datetime,timedelta
from urllib.parse import urlsplit,quote
from sqlalchemy import select,update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from fastapi import HTTPException
from db.session import SessionLocal
from db.models import OwnerAccountRow,PasswordResetRow,AuthLockRow,OutboxRow
from identity.security_sessions import digest,revoke_actor,audit
from identity.accounts import hash_password,verify_password


def password_valid(value):
    if not 8<=len(value)<=256:raise HTTPException(422,'Password must contain 8 to 256 characters')


def authenticate_attempt(domain,name,password,verify):
    from controlplane.shared_limits import allow
    now=datetime.utcnow();key=digest('login:'+domain+':'+name.lower().strip())
    interval=900 if domain=='ops'else 60
    with SessionLocal()as db:
        insert=pg_insert if db.bind.dialect.name=='postgresql'else sqlite_insert
        db.execute(insert(AuthLockRow).values(id=key,failures=0,window_start=now,disabled=False).on_conflict_do_nothing(index_elements=['id']))
        row=db.execute(select(AuthLockRow).where(AuthLockRow.id==key).with_for_update()).scalar_one()
        if row.locked_until and row.locked_until>now:
            return None
        if row.window_start<=now-timedelta(seconds=interval):row.failures=0;row.window_start=now;row.locked_until=None
        result=verify(name,password)
        if result:
            row.failures=0;row.locked_until=None
        else:
            row.failures+=1
            if row.failures>=5:row.locked_until=now+timedelta(seconds=interval)
        audit(db,domain,key,'login',key,outcome='success'if result else'denied',reason='credentials_checked')
        db.commit()
        return None if row.locked_until and row.locked_until>now else result


def request_reset(email):
    base=os.getenv('PUBLIC_APP_URL','').rstrip('/')
    parsed=urlsplit(base)
    if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise HTTPException(503,'Recovery temporarily unavailable')
    from controlplane.vault import seal
    from controlplane.provenance import provenance_scope
    now=datetime.utcnow()
    with SessionLocal()as db:
        account=db.execute(select(OwnerAccountRow).where(OwnerAccountRow.email==email.lower()).with_for_update()).scalar_one_or_none()
        if account is None:return
        from identity.security_sessions import credential
        if not credential("owner",account.id,db):return
        if db.bind.dialect.name=="postgresql":
            from sqlalchemy import text
            db.execute(text("SELECT set_config('app.tenant_id',:tenant,true)"),{"tenant":account.tenant_id})
        token=secrets.token_urlsafe(32)
        identity=digest(token)
        db.add(PasswordResetRow(id=identity,account_id=account.id,credential_digest=digest(account.password_hash),expires_at=now+timedelta(minutes=30)))
        # Payload secret is encrypted, never returned; outbox worker removes it after delivery/expiry.
        with provenance_scope('LIVE'):
            db.add(OutboxRow(id=secrets.token_hex(16),tenant_id=account.tenant_id,dedup_key='password-reset:'+identity,kind='password_reset',
                payload_json={'to':account.email,'subject':'Reset your password','sealed_text':seal(base+'/reset-password#token='+quote(token)),
                    'expires_at':(now+timedelta(minutes=30)).isoformat()},provenance='LIVE'))
        audit(db,'anonymous','anonymous','password_reset_requested',account.id,account.tenant_id)
        with provenance_scope('LIVE'):
            db.commit()


def reset_password(token,password):
    password_valid(password);now=datetime.utcnow()
    with SessionLocal()as db:
        reset=db.get(PasswordResetRow,digest(token))
        if reset is None:raise HTTPException(400,'Reset link is invalid or expired')
        account=db.execute(select(OwnerAccountRow).where(OwnerAccountRow.id==reset.account_id).with_for_update()).scalar_one_or_none()
        if not account or reset.used_at or reset.expires_at<=now or reset.credential_digest!=digest(account.password_hash):raise HTTPException(400,'Reset link is invalid or expired')
        changed=db.execute(update(PasswordResetRow).where(PasswordResetRow.id==reset.id,PasswordResetRow.used_at.is_(None),PasswordResetRow.expires_at>now).values(used_at=now)).rowcount
        if changed!=1:raise HTTPException(400,'Reset link is invalid or expired')
        if db.bind.dialect.name=="postgresql":
            from sqlalchemy import text
            db.execute(text("SELECT set_config('app.tenant_id',:tenant,true)"),{"tenant":account.tenant_id})
        account.password_hash=hash_password(password)
        invalidate_resets(db,account)
        revoke_actor(db,'owner',account.id)
        audit(db,'owner',account.id,'password_reset',account.id,account.tenant_id)
        # Remove transient encrypted reset secret in the same credential transaction.
        job=db.execute(select(OutboxRow).where(OutboxRow.dedup_key=='password-reset:'+reset.id)).scalar_one_or_none()
        if job:job.payload_json={};job.status='dead'
        db.commit()
        return account.tenant_id


def invalidate_resets(db,account):
    from sqlalchemy import text
    if db.bind.dialect.name=='postgresql':db.execute(text("SELECT set_config('app.tenant_id',:tenant,true)"),{'tenant':account.tenant_id})
    rows=db.execute(select(PasswordResetRow).where(PasswordResetRow.account_id==account.id,PasswordResetRow.used_at.is_(None))).scalars().all()
    for row in rows:
        row.used_at=datetime.utcnow()
        job=db.execute(select(OutboxRow).where(OutboxRow.dedup_key=='password-reset:'+row.id)).scalar_one_or_none()
        if job:job.payload_json={};job.status='dead'


def change_password(actor,current,replacement):
    password_valid(replacement)
    with SessionLocal()as db:
        row=db.execute(select(OwnerAccountRow).where(OwnerAccountRow.id==actor).with_for_update()).scalar_one_or_none()
        if not row or not verify_password(current,row.password_hash):raise HTTPException(400,'Current password is incorrect')
        row.password_hash=hash_password(replacement);revoke_actor(db,'owner',actor)
        invalidate_resets(db,row)
        audit(db,'owner',actor,'password_change',actor,row.tenant_id)
        db.commit()


def lockout_remaining(domain,name):
    with SessionLocal()as db:
        row=db.get(AuthLockRow,digest('login:'+domain+':'+name.lower().strip()))
        return max(1,int((row.locked_until-datetime.utcnow()).total_seconds())+1)if row and row.locked_until and row.locked_until>datetime.utcnow() else 0
