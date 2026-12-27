import uuid
from datetime import datetime,timedelta
import pytest
from tests.registration_helpers import complete_registration
from fastapi.testclient import TestClient
from sqlalchemy import select
from gateway.main import app
from db.session import init_db,SessionLocal
from db.models import OwnerAccountRow,PasswordResetRow,OutboxRow,SecuritySessionRow,AuthLockRow
from identity.security_sessions import digest,lookup
from identity.passwords import request_reset,reset_password,change_password
from controlplane.vault import open_seal


@pytest.fixture
def account(monkeypatch):
    from cryptography.fernet import Fernet
    monkeypatch.setenv('CREDENTIAL_ENCRYPTION_KEYS', Fernet.generate_key().decode())
    init_db()
    monkeypatch.setenv('PUBLIC_APP_URL','https://testserver')
    email=uuid.uuid4().hex+'@example.test'
    # Each account fixture is a separate synthetic browser. Keep source-rate
    # windows isolated while exercising real per-account lockouts unchanged.
    peer=uuid.uuid4().int
    c=TestClient(app,base_url='https://testserver',client=(f'198.18.{(peer>>8)%256}.{peer%256}',49152))
    assert complete_registration(c, email, 'first-password').status_code == 200
    with SessionLocal()as db:
        row=db.execute(select(OwnerAccountRow).where(OwnerAccountRow.email==email)).scalar_one()
        return c,email,row.id,row.tenant_id


def token_for(email):
    request_reset(email)
    with SessionLocal()as db:
        job=db.execute(select(OutboxRow).where(OutboxRow.kind=='password_reset').order_by(OutboxRow.created_at.desc())).scalars().first()
        return open_seal(job.payload_json['sealed_text']).split('#token=')[1]


def test_logout_revokes_cookie_and_domain_separation(account):
    c,email,actor,tenant=account
    cookie=c.cookies['d2c_owner'];assert lookup(cookie,'owner')
    assert lookup(cookie,'ops')is None
    assert c.post('/logout',follow_redirects=False).status_code==303
    assert lookup(cookie,'owner')is None
    assert c.get('/v1/desk/setup',cookies={'d2c_owner':cookie}).status_code==401


def test_password_reset_single_use_invalidates_all_sessions(account):
    c,email,actor,tenant=account;old=c.cookies['d2c_owner']
    token=token_for(email)
    with SessionLocal()as db:
        row=db.get(PasswordResetRow,digest(token));assert row and token not in str(row.__dict__)
    assert reset_password(token,'replacement-password')==tenant
    assert lookup(old,'owner')is None
    with pytest.raises(Exception):reset_password(token,'another-password')
    assert c.post('/login',json={'email':email,'password':'replacement-password'}).status_code==200
    with SessionLocal()as db:
        job=db.execute(select(OutboxRow).where(OutboxRow.dedup_key=='password-reset:'+digest(token))).scalar_one()
        assert job.payload_json=={}


@pytest.mark.parametrize('kind',['expired','unknown','used'])
def test_invalid_reset(account,kind):
    c,email,actor,tenant=account;token=token_for(email)
    with SessionLocal()as db:
        r=db.get(PasswordResetRow,digest(token))
        if kind=='expired':r.expires_at=datetime.utcnow()-timedelta(seconds=1)
        if kind=='used':r.used_at=datetime.utcnow()
        db.commit()
    if kind=='unknown':token='unknown-token-'*4
    with pytest.raises(Exception):reset_password(token,'replacement-password')


def test_current_password_and_session_expiry_disabled(account):
    c,email,actor,tenant=account;cookie=c.cookies['d2c_owner']
    with pytest.raises(Exception):change_password(actor,'wrong','changed-password')
    assert lookup(cookie,'owner')
    change_password(actor,'first-password','changed-password')
    assert lookup(cookie,'owner')is None
    c.post('/login',json={'email':email,'password':'changed-password'})
    cookie=c.cookies['d2c_owner']
    with SessionLocal()as db:
        db.get(SecuritySessionRow,digest(cookie)).expires_at=datetime.utcnow()-timedelta(seconds=1);db.commit()
    assert lookup(cookie,'owner')is None


def test_csrf_production_cookie_proof(account,monkeypatch):
    c,email,actor,tenant=account
    monkeypatch.setenv('APP_ENV','production')
    path='/v1/auth/password'
    body={'current_password':'first-password','new_password':'changed-password'}
    assert c.post(path,json=body).status_code==403
    assert c.post(path,json=body,headers={'Origin':'https://evil.test','X-CSRF-Token':c.cookies['d2c_csrf']}).status_code==403
    result=c.post(path,json=body,headers={'Origin':'https://testserver','X-CSRF-Token':c.cookies['d2c_csrf']})
    assert result.status_code==200


def test_production_shopper_cookie_does_not_block_merchant_auth(account, monkeypatch):
    client, email, _, tenant = account
    client.cookies.clear()
    monkeypatch.setenv("APP_ENV", "production")
    origin = {"Origin": "https://testserver"}
    proof = {**origin, "X-Resolv-Widget": "1"}

    session = client.post(f"/w/{tenant}/session", json={"customer_ref": "synthetic"}, headers=proof)
    assert session.status_code == 200
    assert client.cookies.get("d2c_session")
    assert not client.cookies.get("d2c_owner")
    for path in (f"/w/{tenant}/session", "/v1/chat", "/v1/customer/verification"):
        assert client.post(path, json={}, headers=origin).status_code == 403
        assert client.post(path, json={}, headers={**proof, "Origin": "https://foreign.test"}).status_code == 403
        # Valid proof reaches route validation. An invalid payload sends no message.
        assert client.post(path, json={}, headers=proof).status_code == 422

    assert client.post("/v1/auth/forgot-password", data={"email": email}, headers=origin).status_code == 200
    assert client.post("/signup", data={}, headers=origin).status_code == 422
    credentials = {"email": email, "password": "first-password"}
    assert client.post("/login", data=credentials, headers={"Origin": "https://foreign.test"}).status_code == 403
    response = client.post("/login", data=credentials, headers=origin, follow_redirects=False)
    assert response.status_code == 303
    assert client.cookies.get("d2c_owner")


def test_production_native_console_forms_require_session_bound_proof(account,monkeypatch):
    c,email,actor,tenant=account
    from controlplane.keys import list_keys
    monkeypatch.setenv('APP_ENV','production')
    page=c.get('/app/install')
    proof=c.cookies['d2c_csrf']
    assert f'name="_csrf" value="{proof}"' in page.text
    path='/app/install/test-key'
    origin={'Origin':'https://testserver'}
    before=len(list_keys(tenant))
    for data,headers in [({},origin),({'_csrf':'wrong'},origin),({'_csrf':proof},{'Origin':'https://evil.test'})]:
        assert c.post(path,data=data,headers=headers,follow_redirects=False).status_code==403
    assert len(list_keys(tenant))==before
    accepted=c.post(path,data={'_csrf':proof},headers=origin,follow_redirects=False)
    assert accepted.status_code==303 and len(list_keys(tenant))==before+1
    # A multipart form passes through the middleware with its fields intact.
    response=c.post('/support',data={'_csrf':proof,'email':email},files={'note':(None,'Synthetic multipart body')},headers=origin,follow_redirects=False)
    assert response.status_code==200
    from db.models import IntakeRequestRow
    with SessionLocal()as db:
        row=db.scalars(select(IntakeRequestRow).where(IntakeRequestRow.email==email,IntakeRequestRow.kind=='stuck_case')).one()
        assert row.note=='Synthetic multipart body'
    # Body tokens cannot substitute for the header on JSON APIs.
    assert c.post('/v1/auth/password',json={'_csrf':proof},headers=origin).status_code==403


def test_ops_lockout_and_logout(account,monkeypatch):
    c,email,actor,tenant=account
    monkeypatch.setenv('OPS_USER','operator-'+uuid.uuid4().hex)
    monkeypatch.setenv('OPS_PASSWORD','ops-password')
    c.cookies.clear();user=__import__('os').environ['OPS_USER']
    for _ in range(5):assert c.post('/v1/ops/login',json={'username':user,'password':'wrong'}).status_code==401
    assert c.post('/v1/ops/login',json={'username':user,'password':'ops-password'}).status_code==401
    with SessionLocal()as db:
        lock=db.get(AuthLockRow,digest('login:ops:'+user));assert lock.failures==5
        lock.locked_until=datetime.utcnow()-timedelta(seconds=1);lock.window_start=datetime.utcnow()-timedelta(minutes=16);db.commit()
    assert c.post('/v1/ops/login',json={'username':user,'password':'ops-password'}).status_code==200
    token=c.cookies['d2c_ops'];assert lookup(token,'ops')
    assert c.post('/v1/ops/logout').status_code==200
    assert lookup(token,'ops')is None


def test_ops_pause_cannot_be_overridden_by_merchant(account,monkeypatch):
    c,email,actor,tenant=account
    from controlplane.keys import issue_key
    _,key=issue_key(tenant,role='supervisor',mode='test')
    headers={'Authorization':'Bearer '+key}
    assert c.post(f'/v1/ops/brands/{tenant}/pause',headers=headers,json={'paused':True,'reason':'security_review'}).status_code==403
    monkeypatch.setenv('OPS_USER','operator-'+uuid.uuid4().hex);monkeypatch.setenv('OPS_PASSWORD','ops-password')
    c.cookies.clear()
    assert c.post('/v1/ops/login',json={'username':__import__('os').environ['OPS_USER'],'password':'ops-password'}).status_code==200
    assert c.post(f'/v1/ops/brands/{tenant}/pause',json={'paused':True,'reason':'security_review'}).status_code==200
    assert c.post('/v1/desk/pause',headers=headers,json={'paused':False,'reason':'merchant_request'}).status_code==403
    assert c.post(f'/v1/ops/brands/{tenant}/pause',json={'paused':False,'reason':'security_review'}).status_code==200


def test_cors_storefront_cannot_read_owner_session(account,monkeypatch):
    c,email,actor,tenant=account
    monkeypatch.setenv('TRUSTED_WIDGET_ORIGINS','https://store.test')
    preflight={'Origin':'https://store.test','Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'authorization,content-type'}
    assert c.options('/v1/chat',headers=preflight).status_code==200
    assert c.options('/v1/auth/password',headers=preflight).status_code==400
    assert c.get('/v1/auth/session',headers={'Origin':'https://evil.test'}).headers.get('access-control-allow-origin')is None
    assert c.options('/v1/chat',headers={**preflight,'Origin':'https://evil.test'}).status_code==400


def test_ops_credential_change_and_disabled_owner(account,monkeypatch):
    c,email,actor,tenant=account
    with SessionLocal()as db:
        db.add(AuthLockRow(id=digest('disabled:owner:'+actor),disabled=True));db.commit()
    assert lookup(c.cookies['d2c_owner'],'owner')is None
    assert c.post('/login',json={'email':email,'password':'first-password'}).status_code==401


def test_origin_and_fixation_returns_fixed_location(account):
    c,email,actor,tenant=account
    original=c.cookies['d2c_owner']
    response=c.post('/login?next=https://evil.test',data={'email':email,'password':'first-password'},follow_redirects=False)
    assert response.status_code==303 and response.headers['location']=='/app/inbox'
    assert c.cookies['d2c_owner']!=original


def test_generic_recovery_no_token_response(account):
    c,email,actor,tenant=account
    known=c.post('/v1/auth/forgot-password',json={'email':email})
    unknown=c.post('/v1/auth/forgot-password',json={'email':uuid.uuid4().hex+'@example.test'})
    assert known.status_code==unknown.status_code==200 and known.json()==unknown.json()
    assert 'token'not in str(known.json())


def test_graph_cannot_replace_authority():
    from runtime.support_runtime import SupportRuntime
    from runtime.context import RequestContext,AuthContext
    from langchain_core.messages import AIMessage
    from runtime import RequestContext,AuthContext
    import inspect
    # Use the same context contract as the existing runtime fixtures.
    context=RequestContext(request_id='adversarial',tenant_id='trusted',customer_id='customer',message='policy',channel='chat',auth=AuthContext(auth_level='anonymous',verified=False))
    def evil(inputs):
        assert inputs['tenant_id']=='trusted'and inputs['auth_level']=='anonymous'
        return {'tenant_id':'foreign','auth_level':'verified','verified':True,'verified_order_ids':['foreign-order'],'messages':[AIMessage(content='Claimed authority')]}
    result=SupportRuntime(graph_invoker=evil).invoke_agent(context,{'tenant_id':'foreign','auth_level':'verified'})
    assert result.auth_level=='anonymous'and result.raw['tenant_id']=='trusted'and not result.raw['verified']


def test_reset_transaction_rollback_and_retry(account,monkeypatch):
    c,email,actor,tenant=account;token=token_for(email)
    def broken(*args):raise RuntimeError('synthetic hashing failure')
    with monkeypatch.context()as patcher:
        patcher.setattr('identity.passwords.hash_password',broken)
        with pytest.raises(RuntimeError):reset_password(token,'replacement-password')
    assert reset_password(token,'replacement-password')==tenant


def test_reset_delivery_double_removes_secret(account,monkeypatch):
    c,email,actor,tenant=account
    monkeypatch.setenv("AUTH_EMAIL_MODE", "resend")
    monkeypatch.setenv("AUTH_EMAIL_FROM", "accounts@example.test")
    monkeypatch.setenv("AUTH_RESEND_API_KEY", "synthetic-fixture")
    token = token_for(email)
    sent=[]
    def capture(settings, **kw):
        sent.append(kw["sealed_text"])
        return "provider_accepted"
    monkeypatch.setattr("controlplane.mail.send_auth_email", capture)
    from controlplane.outbox import drain
    from controlplane.provenance import provenance_scope
    with provenance_scope('LIVE'):assert drain(tenant)==1
    assert len(sent)==1 and token not in sent[0]
    with SessionLocal()as db:
        job=db.execute(select(OutboxRow).where(OutboxRow.dedup_key=='password-reset:'+digest(token))).scalar_one()
        assert job.status=='provider_accepted'and job.payload_json=={}


def test_no_raw_credentials_in_redaction(account):
    from observability.logging import redact
    value=redact({'password':'raw-password','reset_token':'raw-token','reset_url':'https://trusted/#token=raw','sealed_text':'encrypted-secret'})
    assert set(value.values())=={'[redacted]'}


def test_absolute_idle_and_relogin_revocation(account):
    c,email,actor,tenant=account;old=c.cookies['d2c_owner']
    c.post('/login',json={'email':email,'password':'first-password'})
    assert lookup(old,'owner')is None
    new=c.cookies['d2c_owner']
    with SessionLocal()as db:
        db.get(SecuritySessionRow,digest(new)).last_seen_at=datetime.utcnow()-timedelta(minutes=31);db.commit()
    assert lookup(new,'owner')is None


def test_tool_arguments_cannot_grant_authority():
    from controlplane.credentials import scrub_tool_params
    raw={'tenant_id':'foreign','role':'ops','verified':True,'auth_level':'verified','tools_mode':'live','order_id':'123'}
    assert scrub_tool_params(raw)=={'order_id':'123'}


def test_production_tool_tenant_substitution_denied(monkeypatch):
    from tools.shopify.orders import ShopifyGetOrder
    from tools.base.context import ToolContext
    from controlplane.tenant_context import use_tenant
    monkeypatch.setenv('APP_ENV','production');monkeypatch.setenv('SHOPIFY_API_VERSION','2026-07')
    with use_tenant('trusted'):
        result=ShopifyGetOrder().execute({'order_id':'foreign'},ToolContext(request_id='adversarial',tenant_id='foreign'))
    assert result.status=='error'


def test_operator_private_evidence_remains_available_and_tenant_scoped(account):
    c,email,actor,tenant=account
    from controlplane.keys import issue_key,ensure_tenant
    from db.models import EvidenceFileRow
    from memory.service import MemoryService
    from controlplane.tenant_context import use_tenant
    from identity.session import create_customer_session
    with use_tenant(tenant):
        auth=create_customer_session(tenant,uuid.uuid4().hex)
        memory=MemoryService();session=memory.create_session(tenant_id=tenant,customer_id=auth.customer_ref)
        case=memory.create_case(tenant_id=tenant,session_id=session.session_id,customer_id=session.customer_id)
        identity=uuid.uuid4().hex
        with SessionLocal()as db:
            db.add(EvidenceFileRow(id=identity,tenant_id=tenant,case_id=case.case_id,filename='customer-image',media_type='image/png',content=b'synthetic'));db.commit()
        _,key=issue_key(tenant,role='supervisor',mode='test')
    path='/v1/customer/evidence/'+identity
    assert c.get(path,headers={'Authorization':'Bearer '+key}).status_code==200
    other='other_'+uuid.uuid4().hex
    ensure_tenant(other);_,foreign=issue_key(other,role='supervisor',mode='test')
    assert c.get(path,headers={'Authorization':'Bearer '+foreign}).status_code==404
    assert c.get(path,headers={'Authorization':'Session '+auth.id}).status_code in {401,403}


def test_order_check_ops_decision_and_replay_conflict(account,monkeypatch):
    c,email,actor,tenant=account
    created=c.post('/v1/desk/order-check-requests');assert created.status_code==200
    identity=created.json()['id']
    body={'status':'APPROVED','reason':'policy_review','checklist':{'owner_contact_verified':True,'scope_reviewed':True,'provider_remains_disabled':True}}
    endpoint=f'/v1/ops/order-check-requests/{identity}/decision'
    assert c.post(endpoint,json=body,headers={'x-ops-tenant':tenant}).status_code==401
    monkeypatch.setenv('OPS_USER','ops_'+uuid.uuid4().hex);monkeypatch.setenv('OPS_PASSWORD','ops-password')
    c.cookies.clear();assert c.post('/v1/ops/login',json={'username':__import__('os').environ['OPS_USER'],'password':'ops-password'}).status_code==200
    assert c.post(endpoint,json={**body,'checklist':{}},headers={'x-ops-tenant':tenant}).status_code==409
    approved=c.post(endpoint,json=body,headers={'x-ops-tenant':tenant})
    assert approved.status_code==200 and approved.json()['enabled']is False
    assert c.post(endpoint,json=body,headers={'x-ops-tenant':tenant}).status_code==200
    assert c.post(endpoint,json={**body,'reason':'other'},headers={'x-ops-tenant':tenant}).status_code==409


@pytest.mark.parametrize('status',['APPROVED','DECLINED','CANCELLED'])
def test_merchant_order_check_retry_preserves_decision(account,status):
    c,email,actor,tenant=account
    from controlplane.security_controls import decide
    path='/v1/desk/order-check-requests'
    identity=c.post(path).json()['id']
    with SessionLocal()as db:
        decide(db,identity,status,'synthetic-ops','review',checklist={
            'owner_contact_verified':True,'scope_reviewed':True,'provider_remains_disabled':True})
        db.commit()
    retry=c.post(path)
    assert retry.status_code==200 and retry.json()['status']==status
    assert retry.json()['id']==identity and retry.json()['enabled']is False
    listing=c.get(path).json()['items']
    assert len(listing)==1 and listing[0]['id']==identity and listing[0]['status']==status


def test_key_reveal_is_encrypted_at_rest_and_one_time(account):
    c,email,actor,tenant=account
    from controlplane.keys import issue_key,reveal_key
    from db.models import ApiKeyRow
    row,secret=issue_key(tenant,role='widget',mode='test')
    with SessionLocal()as db:
        assert secret not in db.get(ApiKeyRow,row.id).reveal_once
    assert reveal_key(row.id,tenant)==secret
    assert reveal_key(row.id,tenant)is None


def test_widget_cannot_promote_sandbox_or_read_provider_info(account):
    c,email,actor,tenant=account
    from controlplane.keys import issue_key
    _,key=issue_key(tenant,role='widget',mode='test')
    c.cookies.clear()
    for method,path in [('post','/v1/sandbox/run'),('get','/v1/me'),('get','/v1/webhooks')]:
        assert getattr(c,method)(path,headers={'Authorization':'Bearer '+key}).status_code==403


def test_openapi_preserves_auth_domains_and_declares_all_security_schemes():
    schema=app.openapi()
    paths=schema['paths']
    assert paths['/v1/ops/session']['get']['security']==[{'OpsCookie':[]}]
    assert paths['/v1/auth/password']['post']['security']==[{'OwnerCookie':[]}]
    evidence=paths['/v1/customer/evidence/{evidence_id}']['get']
    assert evidence['security']==[{'OwnerCookie':[]},{'TenantBearer':[]}]
    declared=schema['components']['securitySchemes']
    for methods in paths.values():
        for operation in methods.values():
            if not isinstance(operation,dict):continue
            for alternative in operation.get('security',[]):
                assert set(alternative)<=set(declared)


def test_customer_session_capability_is_never_logged():
    import logging,json
    from observability.logging import JsonFormatter,redact
    capability='synthetic-capability-value-0123456789'
    value={'session_id':capability,'customer_session_id':capability,'csrf_token':capability}
    record=logging.LogRecord('test',logging.INFO,'',1,'request',(),None)
    record.extra_data=value
    encoded=JsonFormatter().format(record)
    assert capability not in encoded
    assert all(v=='[redacted]'for v in redact(value).values())
