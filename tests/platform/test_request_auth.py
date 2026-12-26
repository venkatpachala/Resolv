"""Request reuse must not survive boundaries or apply to sensitive writes."""
import uuid
from datetime import datetime,timedelta
from sqlalchemy import event,select,update
from identity.request_auth import request_auth,principal
from identity.security_sessions import lookup,issue,revoke,digest
from identity.accounts import signup
from db.session import SessionLocal,init_db
from db.models import OwnerAccountRow,SecuritySessionRow,AuthLockRow


def account():
    init_db();result=signup(uuid.uuid4().hex+'@example.test','synthetic-password')
    with SessionLocal()as db:actor=db.scalar(select(OwnerAccountRow.id).where(OwnerAccountRow.tenant_id==result['tenant_id']))
    return actor,result['tenant_id'],issue('owner',actor,result['tenant_id'])


def test_get_reuses_verified_session_but_next_request_rechecks():
    actor,tenant,token=account()
    with request_auth('GET'):
        first=lookup(token,'owner');assert first
        assert principal('owner').actor_id==actor
        with SessionLocal()as db:
            db.execute(update(SecuritySessionRow).where(SecuritySessionRow.id==digest(token)).values(revoked_at=datetime.utcnow()));db.commit()
        # In-flight read snapshot is scoped explicitly; sensitive revalidation
        # rejects it and must also discard the earlier read snapshot.
        assert lookup(token,'owner',fresh=True)is None
        assert lookup(token,'owner')is None
    with request_auth('GET'):assert lookup(token,'owner')is None
    assert principal('owner')is None


def test_mutation_never_reuses_snapshot_and_domains_do_not_mix():
    actor,tenant,token=account()
    with request_auth('POST'):
        assert lookup(token,'owner')
        revoke(token,'owner')
        assert lookup(token,'owner')is None
        assert lookup(token,'ops')is None


def test_expiry_and_disabled_account_revalidated_between_requests():
    actor,tenant,token=account()
    with request_auth('GET'):assert lookup(token,'owner')
    with SessionLocal()as db:
        db.add(AuthLockRow(id=digest('disabled:owner:'+actor),disabled=True,failures=0,window_start=datetime.utcnow()));db.commit()
    with request_auth('GET'):assert lookup(token,'owner')is None
    actor,tenant,token=account()
    with request_auth('GET'):
        assert lookup(token,'owner')
        assert lookup(token,'owner',now=datetime.utcnow()+timedelta(hours=13))is None
        assert lookup(token,'owner',fresh=True) # actual current time remains valid


def test_read_only_scope_does_not_escape_after_exception():
    actor,tenant,token=account()
    try:
        with request_auth('GET'):
            assert lookup(token,'owner')
            raise RuntimeError('synthetic interruption')
    except RuntimeError:pass
    assert principal('owner')is None
    revoke(token,'owner');assert lookup(token,'owner')is None


def test_legacy_get_side_effects_never_inherit_read_snapshot():
    actor,tenant,token=account()
    with request_auth('GET',path='/app/install'):
        assert lookup(token,'owner')
        with SessionLocal()as db:
            db.execute(update(SecuritySessionRow).where(SecuritySessionRow.id==digest(token)).values(revoked_at=datetime.utcnow()));db.commit()
        assert lookup(token,'owner')is None
    # Unreviewed future GET routes are fresh by default as well.
    actor,tenant,token=account()
    with request_auth('GET',path='/v1/unreviewed'):
        assert lookup(token,'owner')
        with SessionLocal()as db:
            db.execute(update(SecuritySessionRow).where(SecuritySessionRow.id==digest(token)).values(revoked_at=datetime.utcnow()));db.commit()
        assert lookup(token,'owner')is None
