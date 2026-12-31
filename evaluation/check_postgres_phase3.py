"""Phase3 actual locks/roles/RLS tests, fixed disposable local PostgreSQL only."""
import os,json,secrets,time,uuid
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier


def main():
    from sqlalchemy import create_engine,text,select,func
    from sqlalchemy.engine import make_url
    url=make_url(os.environ['POSTGRES_TEST_ADMIN_URL'])
    if(url.host,url.port,url.database,url.username)!=('127.0.0.1',55432,'d2c_test','testadmin'):raise RuntimeError('Dedicated local d2c_test only')
    os.environ.update(DATABASE_URL=url.render_as_string(hide_password=False),TOOLS_MODE='mock',LIVE_REFUNDS_ENABLED='0',PUBLIC_APP_URL='https://example.test',OPS_SESSION_SECRET=secrets.token_hex(32),KNOWLEDGE_EMBEDDINGS='none',APP_ENV='test',AUTH_EMAIL_MODE='capture',RESOLV_GOOGLE_OAUTH_ENABLED='0')
    from db.session import SessionLocal,Base
    from db.migrate import apply_migrations,verify_schema,DEFAULT_VERSIONS as VERSIONS
    from db import models as m
    from controlplane.tenant_context import use_tenant
    from identity.security_sessions import digest,issue,lookup,revoke
    from identity.passwords import authenticate_attempt,request_reset,reset_password
    from identity.accounts import hash_password,verify_password
    from controlplane.vault import open_seal
    from controlplane.keys import ensure_tenant,rotate_key
    from controlplane.security_controls import pause,decide
    admin=create_engine(url)
    apply_migrations(admin);verify_schema(admin);apply_migrations(admin)
    with admin.begin()as c:
        c.execute(text("GRANT SELECT,INSERT ON security_sessions,password_resets,auth_locks,tenant_pauses TO d2c_test_app"))
        c.execute(text("REVOKE UPDATE ON security_sessions,password_resets,auth_locks,tenant_pauses FROM d2c_test_app"))
        c.execute(text("GRANT UPDATE(last_seen_at,revoked_at) ON security_sessions TO d2c_test_app"))
        c.execute(text("GRANT UPDATE(used_at) ON password_resets TO d2c_test_app"))
        c.execute(text("GRANT UPDATE(failures,window_start,locked_until,disabled) ON auth_locks TO d2c_test_app"))
        c.execute(text("GRANT UPDATE(active,actor_id,reason,updated_at) ON tenant_pauses TO d2c_test_app"))
        c.execute(text('REVOKE UPDATE,DELETE,TRUNCATE ON security_audit FROM d2c_test_app'))
        c.execute(text('GRANT SELECT,INSERT ON security_audit TO d2c_test_app'))
        c.execute(text('REVOKE UPDATE,DELETE ON owner_accounts FROM d2c_test_app'))
        c.execute(text('GRANT UPDATE(password_hash) ON owner_accounts TO d2c_test_app'))

    app=create_engine(url.set(username='d2c_test_app',password='integration-test-only'),pool_size=8,max_overflow=0)
    SessionLocal.configure(bind=app)
    report={'scope':'disposable restricted-role PostgreSQL d2c_test','checks':{},'remote_applied':False}
    out=Path(os.getenv('POSTGRES_SECURITY_OUTPUT','docs/backend-release/evidence/phase3/postgres-security.json'))
    out.parent.mkdir(parents=True, exist_ok=True)
    def check(name,fn):
        started=time.monotonic();value=fn()
        report['checks'][name]={'status':'PASS','actual':value,'seconds':round(time.monotonic()-started,3)}
        out.write_text(json.dumps(report,indent=2,default=str)+'\n');print(name,'PASS',flush=True)
    def parallel(fn,count=2):
        barrier=Barrier(count)
        def run(i):barrier.wait(timeout=20);return fn(i)
        with ThreadPoolExecutor(max_workers=count)as pool:return list(pool.map(run,range(count)))
    tenant='phase3_'+uuid.uuid4().hex[:12]
    email=tenant+'@example.test';actor=uuid.uuid4().hex
    with use_tenant(tenant):ensure_tenant(tenant)
    with SessionLocal()as d:d.add(m.OwnerAccountRow(id=actor,email=email,tenant_id=tenant,password_hash=hash_password('first-password')));d.commit()
    def resets():
        request_reset(email)
        with use_tenant(tenant),SessionLocal()as d:
            job=d.execute(select(m.OutboxRow).where(m.OutboxRow.kind=='password_reset',m.OutboxRow.tenant_id==tenant)).scalar_one()
            token=open_seal(job.payload_json['sealed_text']).split('#token=')[1]
        original=issue('owner',actor,tenant)
        def use(i):
            try:reset_password(token,'replacement-'+str(i));return 200
            except Exception as exc:
                if getattr(exc,'status_code',None)==400:return 400
                raise
        assert sorted(parallel(use))==[200,400]
        assert lookup(original,'owner')is None
        with SessionLocal()as d:assert d.get(m.PasswordResetRow,digest(token)).used_at
        return 'one winner, one invalid-token denial; prior session revoked'
    check('concurrent_reset',resets)
    def lockout():
        username='ops_'+uuid.uuid4().hex
        result=parallel(lambda _:authenticate_attempt('ops',username,'wrong',lambda *_:False),5)
        with SessionLocal()as d:
            row=d.get(m.AuthLockRow,digest('login:ops:'+username));assert row.failures==5 and row.locked_until
        assert authenticate_attempt('ops',username,'correct',lambda *_:True)is None
        import subprocess,sys
        child="from identity.passwords import authenticate_attempt; import os; assert authenticate_attempt('ops',os.environ['LOCK_TEST_USER'],'correct',lambda *_:True) is None"
        result=subprocess.run([sys.executable,'-c',child],env=dict(os.environ,DATABASE_URL=url.set(username='d2c_test_app',password='integration-test-only').render_as_string(hide_password=False),LOCK_TEST_USER=username),capture_output=True,text=True)
        assert result.returncode==0,'Restarted restricted-role lockout failed'
        return 'five atomic failures, correct password denied during persisted lockout'
    check('concurrent_ops_lockout',lockout)
    def reset_rollback():
        from unittest.mock import patch
        request_reset(email)
        with use_tenant(tenant),SessionLocal() as d:
            job=d.execute(select(m.OutboxRow).where(m.OutboxRow.kind=='password_reset',m.OutboxRow.tenant_id==tenant,m.OutboxRow.status=='pending')).scalars().one()
            token=open_seal(job.payload_json['sealed_text']).split('#token=')[1]
        with patch('identity.passwords.hash_password',side_effect=RuntimeError('synthetic failure')):
            try:reset_password(token,'retry-password')
            except RuntimeError:pass
            else:raise AssertionError('fault did not run')
        with SessionLocal()as d:assert d.get(m.PasswordResetRow,digest(token)).used_at is None
        assert reset_password(token,'retry-password')==tenant
        return 'actual PostgreSQL token/account transaction rolled back; retry succeeded'
    check('reset_rollback_retry',reset_rollback)
    def revoke_race():
        token=issue('owner',actor,tenant)
        parallel(lambda _:revoke(token,'owner'))
        assert lookup(token,'owner')is None
        return 'concurrent revocation remains revoked'
    check('session_revocation_race',revoke_race)
    def rotation():
        def run(_):
            with use_tenant(tenant):return rotate_key(tenant,role='widget',mode='test')[0].id
        ids=parallel(run)
        with SessionLocal()as d:
            live=d.execute(select(m.ApiKeyRow).where(m.ApiKeyRow.tenant_id==tenant,m.ApiKeyRow.revoked_at.is_(None))).scalars().all()
            assert len(live)==1 and live[0].id in ids
        return 'one active key after two serialized rotations'
    check('concurrent_key_rotation',rotation)
    def decisions():
        identity=uuid.uuid4().hex
        with use_tenant(tenant),SessionLocal()as d:d.add(m.IntakeRequestRow(id=identity,tenant_id=tenant,kind='order_checks_pending'));d.commit()
        def run(i):
            with use_tenant(tenant),SessionLocal()as d:
                try:
                    result=decide(d,identity,'APPROVED'if i else'DECLINED','ops','policy_review',checklist={'owner_contact_verified':True,'scope_reviewed':True,'provider_remains_disabled':True});d.commit();return 200
                except Exception as exc:
                    if getattr(exc,'status_code',None)==409:return 409
                    raise
        assert sorted(parallel(run))==[200,409]
        return 'single decision, disabled provider capability'
    check('concurrent_intake_decision',decisions)
    def pauses():
        with use_tenant(tenant),SessionLocal()as d:pause(d,tenant,'ops',True,'ops','security_review');d.commit()
        def run(_):
            with use_tenant(tenant),SessionLocal()as d:
                try:pause(d,tenant,'merchant',False,'merchant','merchant_request');d.commit();return 200
                except Exception as exc:
                    assert exc.status_code==403;return 403
        assert parallel(run)==[403,403]
        with use_tenant(tenant),SessionLocal()as d:
            assert d.get(m.TenantAccountRow,tenant).killed_at
            before=d.scalar(select(func.count()).select_from(m.SecurityAuditRow).where(m.SecurityAuditRow.tenant_id==tenant))
            pause(d,tenant,'ops',False,'ops','security_review');d.rollback()
        with use_tenant(tenant),SessionLocal()as d:
            assert d.get(m.TenantAccountRow,tenant).killed_at
            assert d.scalar(select(func.count()).select_from(m.SecurityAuditRow).where(m.SecurityAuditRow.tenant_id==tenant))==before
        return 'merchant cannot clear ops source; rollback preserves pause/audit'
    check('pause_resume_and_rollback',pauses)
    def restricted():
        from sqlalchemy.exc import DBAPIError
        with app.connect()as c:
            flags=c.execute(text('SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user')).one();assert flags==(False,False)
            assert c.execute(text('SELECT count(*) FROM tenant_pauses')).scalar_one()==0
            try:c.execute(text('DELETE FROM security_audit'))
            except DBAPIError as exc:assert exc.orig.pgcode in {'42501','P0001'}
            else:raise AssertionError('audit deletion allowed')
        for statement in ('UPDATE security_sessions SET actor_id=actor_id WHERE false',
                          'UPDATE password_resets SET account_id=account_id WHERE false',
                          'UPDATE owner_accounts SET email=email WHERE false'):
            with app.connect() as c:
                try:c.execute(text(statement))
                except DBAPIError as exc:assert exc.orig.pgcode=='42501'
                else:raise AssertionError('Column-scoped runtime ACL bypass')
        return 'restricted role, missing-context pause denied, immutable audit; identity/password account mutation denied by column ACL'
    check('restricted_roles_and_audit',restricted)
    def owner_browser_contract():
        # Exercise the same form handlers used by the V3 browser on the restricted app role.
        from fastapi.testclient import TestClient
        from contextlib import closing
        from gateway.main import app as gateway

        base = 'https://example.test'
        origin = {'Origin': base}
        address = 'v3-' + uuid.uuid4().hex + '@example.test'
        original_password = secrets.token_urlsafe(24)
        with closing(TestClient(gateway, base_url=base, follow_redirects=False)) as client:
            created = client.post('/signup', data={'brand': 'Synthetic V3', 'email': address, 'password': original_password}, headers=origin)
            assert created.status_code == 303
            assert created.headers['location'] == '/verify-email' and 'HttpOnly' in created.headers['set-cookie']
            assert client.get('/v1/auth/session').status_code == 401
            from identity.registration import COOKIE, REGISTRATION_SCOPE, flow_csrf
            pending = client.cookies[COOKIE]
            with use_tenant(REGISTRATION_SCOPE), SessionLocal() as db:
                queued = db.scalar(select(m.OutboxRow).where(m.OutboxRow.dedup_key == 'signup-verification:' + digest(pending) + ':1'))
                code = open_seal(queued.payload_json['sealed_text'])
            activated = client.post('/v1/auth/verify-email', data={'code': code, '_csrf': flow_csrf(pending)}, headers=origin)
            assert activated.status_code == 303 and activated.headers['location'] == '/app'
            assert client.get('/app/account').status_code == 200
            session = client.get('/v1/auth/session').json()
            token = client.cookies['d2c_owner']
            change = {'current_password': original_password, 'new_password': secrets.token_urlsafe(24)}
            assert client.post('/v1/auth/password', data=change, headers=origin).status_code == 403
            proof = session['csrf_token']
            assert client.post('/v1/auth/password', data={**change, '_csrf': proof}, headers={'Origin': 'https://foreign.invalid'}).status_code == 403
            assert client.post('/v1/auth/forgot-password', data={'email': address, '_csrf': proof}, headers=origin).status_code == 200
            with use_tenant(session['tenant_id']), SessionLocal() as db:
                queued = db.execute(select(m.OutboxRow).where(m.OutboxRow.kind=='password_reset', m.OutboxRow.tenant_id==session['tenant_id'])).scalar_one()
                recovery = open_seal(queued.payload_json['sealed_text']).split('#token=')[1]
            replacement = secrets.token_urlsafe(24)

            def submit_reset(_):
                with closing(TestClient(gateway, base_url=base, follow_redirects=False)) as visitor:
                    return visitor.post('/v1/auth/reset-password', data={'token': recovery, 'password': replacement, 'confirm': replacement}, headers=origin).status_code

            assert sorted(parallel(submit_reset)) == [303, 400]
            with closing(TestClient(gateway, base_url=base, cookies={'d2c_owner': token})) as revoked:
                assert revoked.get('/v1/auth/session').status_code == 401
            client.cookies.clear()
            signed_in = client.post('/login', data={'email': address, 'password': replacement, 'next': '/app/account'}, headers=origin)
            assert signed_in.status_code == 303 and signed_in.headers['location'] == '/app/account'
            proof = client.get('/v1/auth/session').json()['csrf_token']
            fresh = client.cookies['d2c_owner']
            assert client.post('/v1/auth/password', data={**change, 'current_password': replacement, '_csrf': proof}, headers=origin).status_code == 303
            with closing(TestClient(gateway, base_url=base, cookies={'d2c_owner': fresh})) as revoked:
                assert revoked.get('/v1/auth/session').status_code == 401
            with use_tenant(session['tenant_id']), SessionLocal() as db:
                used = db.get(m.PasswordResetRow, digest(recovery))
                assert used is not None and used.used_at is not None
                queued = db.execute(select(m.OutboxRow).where(m.OutboxRow.dedup_key=='password-reset:'+digest(recovery))).scalar_one()
                assert queued.payload_json == {} and queued.status == 'dead'
        return 'restricted-role signup, CSRF denial, concurrent native reset, login and password change with persisted revocation'
    check('v3_owner_form_contract',owner_browser_contract)
    report.update(status='PASS',ledger=list(VERSIONS));out.write_text(json.dumps(report,indent=2)+'\n')
    app.dispose();admin.dispose()


if __name__=='__main__':main()
