"""Guarded hosted PostgreSQL17 security qualification, synthetic accounts only."""
import os,json,secrets,time,uuid,argparse,subprocess,sys,logging
from pathlib import Path
from datetime import datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from contextlib import ExitStack
from unittest.mock import patch
from evaluation.supabase_stage import PROJECT,PRIVATE,environment,connect,write_private
OUT=Path('docs/backend-release/evidence/phase3a')


def main():
 p=argparse.ArgumentParser();p.add_argument('--project-ref',required=True);p.add_argument('--authorize-synthetic-writes',action='store_true');p.add_argument('--resume-run');a=p.parse_args()
 if a.project_ref!=PROJECT or not a.authorize_synthetic_writes:p.error('Pinned staging and synthetic authorization required')
 os.environ.update(environment('resolv_app'));os.environ.pop('MIGRATION_DATABASE_URL',None)
 run=a.resume_run or 'p3a_'+uuid.uuid4().hex[:12]
 if not __import__('re').fullmatch(r'p3a_[a-f0-9]{12}',run):raise RuntimeError('Invalid synthetic run ID')
 from cryptography.fernet import Fernet
 # These are test-process credentials only, never staging deployment credentials.
 config={'OPS_USER':run+'_ops','OPS_PASSWORD':secrets.token_urlsafe(32),'OPS_SESSION_SECRET':secrets.token_urlsafe(48),'CREDENTIAL_ENCRYPTION_KEYS':Fernet.generate_key().decode(),'PUBLIC_APP_URL':'https://resolv-staging.invalid','TRUSTED_BROWSER_ORIGINS':'https://resolv-staging.invalid','TRUSTED_WIDGET_ORIGINS':'https://store.example.invalid'}
 os.environ.update(config)
 from sqlalchemy import select,text,func,create_engine
 from sqlalchemy.exc import DBAPIError
 from db.session import SessionLocal,engine,ensure_schema
 from db import models as m
 from identity.accounts import signup,tenant_for_credentials,hash_password
 from identity.security_sessions import issue,lookup,revoke,digest
 from identity.passwords import request_reset,reset_password,change_password,authenticate_attempt
 from controlplane.keys import ensure_tenant,issue_key
 from controlplane.tenant_context import use_tenant
 from controlplane.provenance import provenance_scope,current
 from controlplane.vault import open_seal
 from controlplane.security_controls import pause,decide
 from memory.service import MemoryService
 from identity.session import create_customer_session
 from fastapi.testclient import TestClient
 from gateway.main import app
 from security.browser import csrf
 report={'project_ref':PROJECT,'database':'postgres','postgresql':'17.12','principal':'resolv_app','run_id':run,'checks':{},'synthetic_tenants':[],'browser':'ASGI HTTP only; actual frontend browser NOT EXECUTED','external_IO':'blocked'}
 fixtures={'config':config,'password':secrets.token_urlsafe(24),'tenants':[],'accounts':[],'sessions':{},'reset_tokens':[],'lock_ids':[]}
 path=OUT/(run+'-security.json');private=PRIVATE/(run+'-fixture.json')
 if a.resume_run:
  report=json.loads(path.read_text());fixtures=json.loads(private.read_text());config=fixtures['config'];os.environ.update(config)
  archive=path.with_name(run+'-before-resume-'+uuid.uuid4().hex[:6]+'.json');archive.write_text(path.read_text())
  report['resume_from']=str(archive)
 def save():
  path.write_text(json.dumps(report,indent=2,default=str)+'\n')
  value=json.dumps(fixtures,indent=2,default=str)
  if private.exists():
   fd=os.open(private,os.O_WRONLY|os.O_TRUNC);os.write(fd,value.encode());os.close(fd)
  else:write_private(private,value)
 def check(name,fn):
  if a.resume_run and report['checks'].get(name,{}).get('status')=='PASS':return
  started=time.monotonic()
  try:result=fn();report['checks'][name]={'status':'PASS','seconds':round(time.monotonic()-started,3),'actual':result};print(name,'PASS',flush=True)
  except Exception as exc:
   report['checks'][name]={'status':'FAIL','seconds':round(time.monotonic()-started,3),'exception':type(exc).__name__,'sqlstate':getattr(getattr(exc,'orig',exc),'pgcode',None)}
   import traceback
   report['failure_locations']=[{'file':Path(f.filename).name,'line':f.lineno,'function':f.name}for f in traceback.extract_tb(exc.__traceback__)];save();raise
  save()
 def parallel(fn,n=2):
  barrier=Barrier(n)
  def task(i):barrier.wait(timeout=30);return fn(i)
  with ThreadPoolExecutor(max_workers=n)as pool:return list(pool.map(task,range(n)))
 def call(method,url,cookie=None,headers=None,body=None):
  h=dict(headers or {})
  if cookie:h['Cookie']='; '.join(k+'='+v for k,v in cookie.items())
  return TestClient(app,base_url='https://resolv-staging.invalid',raise_server_exceptions=False).request(method,url,headers=h,json=body,follow_redirects=False)
 def proof(token,ops=False):return {'Origin':config['PUBLIC_APP_URL'],'X-CSRF-Token':csrf(token)}
 def deny_sql(statement,code='42501'):
  with engine.connect()as c:
   try:c.execute(text(statement))
   except DBAPIError as exc:assert exc.orig.pgcode==code;return
   raise AssertionError('Forbidden SQL accepted')
 def privileges():
  ensure_schema()
  c=connect('resolv_app');assert c.info.ssl_in_use;c.close()
  with engine.connect()as c:
   assert c.execute(text('SELECT current_user')).scalar_one()=='resolv_app'
   assert not any(c.execute(text('SELECT rolsuper,rolbypassrls,rolcreatedb,rolcreaterole FROM pg_roles WHERE rolname=current_user')).one())
   assert not c.scalar(text("SELECT has_table_privilege(current_user,'owner_accounts','UPDATE')"))
   columns=list(c.execute(text("SELECT column_name FROM information_schema.column_privileges WHERE table_schema='public' AND table_name='owner_accounts' AND grantee='resolv_app' AND privilege_type='UPDATE'" )).scalars());assert columns==['password_hash']
   assert not c.scalar(text("SELECT pg_has_role(current_user,'resolv_migrator','MEMBER')"))
   leaks=[]
   for role in ('anon','authenticated','service_role'):
    for table in ('security_sessions','password_resets','auth_locks','security_audit','tenant_pauses','owner_accounts'):
     if c.scalar(text('SELECT has_table_privilege(:role,:table,\'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER\')'),{'role':role,'table':table})or c.scalar(text("SELECT has_any_column_privilege(:role,:table,'SELECT,INSERT,UPDATE,REFERENCES')"),{'role':role,'table':table}):leaks.append([role,table])
    assert not c.scalar(text("SELECT has_function_privilege(:role,'security_audit_immutable()','EXECUTE')"),{'role':role})
   assert not leaks
   public_acl=list(c.execute(text("SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r'::\"char\",c.relowner))) a WHERE n.nspname='public' AND c.relkind='r' AND a.grantee=0" )).scalars());assert not public_acl
  for sql in ('SET ROLE resolv_migrator','ALTER TABLE cases DISABLE ROW LEVEL SECURITY',"INSERT INTO schema_migrations(version) VALUES ('forbidden')",'UPDATE security_audit SET reason=reason WHERE false','DELETE FROM security_audit WHERE false','UPDATE owner_accounts SET email=email WHERE false','UPDATE security_sessions SET actor_id=actor_id WHERE false','UPDATE password_resets SET account_id=account_id WHERE false'):
   deny_sql(sql)
  return {'role_flags':'NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE','owner_update_columns':columns,'data_api_leaks':leaks,'PUBLIC_table_grants':public_acl,'forbidden_operations_denied':8}
 def seed():
  for i in range(2):
   account=signup(run+str(i)+'@example.invalid',fixtures['password']);fixtures['tenants'].append(account['tenant_id'])
   with SessionLocal()as db:row=db.scalar(select(m.OwnerAccountRow).where(m.OwnerAccountRow.email==run+str(i)+'@example.invalid'));fixtures['accounts'].append(row.id)
  assert all(t.startswith('p3a')for t in fixtures['tenants'])
  report['synthetic_tenants']=fixtures['tenants']
  return {'tenants':len(fixtures['tenants']),'accounts':len(fixtures['accounts'])}
 def authentication():
  tenant=fixtures['tenants'][0];actor=fixtures['accounts'][0];email=run+'0@example.invalid'
  assert tenant_for_credentials(email,fixtures['password'])==tenant
  assert tenant_for_credentials(email,'incorrect')is None
  token=issue('owner',actor,tenant);fixtures['sessions']['owner']=token
  assert lookup(token,'owner')and lookup(token,'ops')is None
  old=issue('owner',actor,tenant,now=datetime.utcnow()-timedelta(hours=13));assert lookup(old,'owner')is None
  revoked=issue('owner',actor,tenant);revoke(revoked,'owner');assert lookup(revoked,'owner')is None;fixtures['sessions']['revoked']=revoked
  result=call('POST','/logout',{'d2c_owner':token},proof(token));assert result.status_code==303 and result.headers['location']=='/'
  assert lookup(token,'owner')is None
  token=issue('owner',actor,tenant);change_password(actor,fixtures['password'],'synthetic-changed-password');assert lookup(token,'owner')is None
  fixtures['password']='synthetic-changed-password'
  return {'valid_invalid':'verified','expired_revoked_wrong_domain':'denied','logout_replay':'denied','password_change':'all old owner sessions invalid'}
 def recovery():
  tenant=fixtures['tenants'][0];actor=fixtures['accounts'][0];email=run+'0@example.invalid'
  known=call('POST','/v1/auth/forgot-password',body={'email':email});unknown=call('POST','/v1/auth/forgot-password',body={'email':run+'absent@example.invalid'})
  assert known.status_code==unknown.status_code==200 and known.json()==unknown.json()
  with use_tenant(tenant),SessionLocal()as db:
   job=db.scalar(select(m.OutboxRow).where(m.OutboxRow.tenant_id==tenant,m.OutboxRow.kind=='password_reset').order_by(m.OutboxRow.created_at.desc()));sealed=job.payload_json['sealed_text'];assert sealed.startswith('enc:v2:');token=open_seal(sealed).split('#token=')[1]
   assert token not in sealed
  fixtures['reset_tokens'].append(token)
  session=issue('owner',actor,tenant)
  def consume(i):
   try:reset_password(token,'synthetic-reset-password');return 200
   except Exception as exc:
    assert exc.status_code==400;return 400
  assert sorted(parallel(consume))==[200,400]
  assert lookup(session,'owner')is None
  assert call('POST','/v1/auth/reset-password',body={'token':token,'password':'another-password'}).status_code==400
  assert call('POST','/v1/auth/reset-password',body={'token':'unknown-token-'*4,'password':'another-password'}).status_code==400
  request_reset(email)
  with use_tenant(tenant),SessionLocal()as db:
   job=db.scalar(select(m.OutboxRow).where(m.OutboxRow.tenant_id==tenant,m.OutboxRow.kind=='password_reset',m.OutboxRow.status=='pending'));expired=open_seal(job.payload_json['sealed_text']).split('#token=')[1]
  # Runtime correctly has no expiry rewrite privilege; use naturally expired inserted synthetic token.
  expired_token=secrets.token_urlsafe(32)
  with SessionLocal()as db:
   account=db.get(m.OwnerAccountRow,actor);db.add(m.PasswordResetRow(id=digest(expired_token),account_id=actor,credential_digest=digest(account.password_hash),expires_at=datetime.utcnow()-timedelta(minutes=1)));db.commit()
  assert call('POST','/v1/auth/reset-password',body={'token':expired_token,'password':'another-password'}).status_code==400
  with patch('identity.passwords.hash_password',side_effect=RuntimeError('synthetic rollback')):
   try:reset_password(expired,'rollback-password')
   except RuntimeError:pass
   else:raise AssertionError('Fault not injected')
  with SessionLocal()as db:assert db.get(m.PasswordResetRow,digest(expired)).used_at is None
  reset_password(expired,'synthetic-recovered-password');fixtures['password']='synthetic-recovered-password';fixtures['reset_tokens'].append(expired)
  with use_tenant(tenant),SessionLocal()as db:
   assert all(j.payload_json=={}for j in db.scalars(select(m.OutboxRow).where(m.OutboxRow.tenant_id==tenant,m.OutboxRow.kind=='password_reset')))
  # Leave one pending encrypted synthetic payload for the populated recovery drill.
  request_reset(email)
  return {'generic_responses':'identical','concurrent_single_use':[200,400],'unknown_expired_used':'400','reset_revocation':'PASS','transaction_rollback_retry':'PASS','payload':'Fernet sealed; terminal payloads cleared; one pending synthetic recovery record'}
 def operations():
  name=config['OPS_USER'];password=config['OPS_PASSWORD']
  outcomes=parallel(lambda _:authenticate_attempt('ops',name,'wrong',lambda *_:False),5)
  key=digest('login:ops:'+name);fixtures['lock_ids'].append(key)
  with SessionLocal()as db:row=db.get(m.AuthLockRow,key);assert row.failures==5 and row.locked_until>datetime.utcnow()+timedelta(minutes=14)
  child="from identity.passwords import authenticate_attempt;import os;assert authenticate_attempt('ops',os.environ['OPS_USER'],os.environ['OPS_PASSWORD'],lambda *_:True) is None"
  r=subprocess.run([sys.executable,'-c',child],env=os.environ,capture_output=True,timeout=90);assert r.returncode==0,'Restarted lockout check failed'
  # A distinct synthetic configured actor tests valid issuance without clearing the locked record.
  with patch.dict(os.environ,{'OPS_USER':name+'_active'}):
   c=call('POST','/v1/ops/login',body={'username':name+'_active','password':password},headers={'Origin':config['PUBLIC_APP_URL']});assert c.status_code==200
   token=c.cookies['d2c_ops'];fixtures['sessions']['ops']=token;fixtures['ops_actor']=name+'_active'
   assert call('POST','/v1/ops/logout',{'d2c_ops':token},proof(token)).status_code==200
   assert lookup(token,'ops')is None
  return {'five_failures':5,'lockout':'15 minutes persisted; correct credentials denied in new process','concurrent':'independent connections','logout_replay':'denied'}
 def authorization_browser_business():
  tenant=fixtures['tenants'][0];actor=fixtures['accounts'][0];token=issue('owner',actor,tenant);fixtures['sessions']['owner_active']=token
  owner={'d2c_owner':token};headers=proof(token)
  assert call('GET','/v1/auth/session',owner).status_code==200
  assert call('POST','/v1/desk/pause',owner,body={'paused':False,'reason':'merchant_request'}).status_code==403
  assert call('POST','/v1/desk/pause',owner,{'Origin':'https://evil.invalid','X-CSRF-Token':csrf(token)},body={'paused':False,'reason':'merchant_request'}).status_code==403
  assert call('POST','/v1/desk/pause',owner,{**headers,'X-CSRF-Token':'invalid'},body={'paused':False,'reason':'merchant_request'}).status_code==403
  assert call('POST','/v1/desk/pause',owner,headers,{'paused':False,'reason':'merchant_request'}).status_code==200
  assert call('GET','/v1/ops/session',owner).status_code==401
  pre=call('OPTIONS','/v1/auth/session',headers={'Origin':'https://store.example.invalid','Access-Control-Request-Method':'GET'});assert 'access-control-allow-origin'not in pre.headers
  with use_tenant(tenant),provenance_scope('LIVE'):
   auth=create_customer_session(tenant,run+'_customer');other=create_customer_session(tenant,run+'_other');memory=MemoryService();session=memory.create_session(tenant_id=tenant,customer_id=auth.customer_ref);case=memory.create_case(tenant_id=tenant,customer_id=auth.customer_ref,session_id=session.session_id)
   _,widget=issue_key(tenant,role='widget',mode='test')
  assert call('GET',f'/v1/customer/cases/{case.case_id}/messages',headers={'Authorization':'Session '+other.id}).status_code==404
  assert call('GET','/v1/desk/cases',headers={'Authorization':'Bearer '+widget}).status_code==403
  assert call('POST','/v1/sandbox/run',headers={'Authorization':'Bearer '+widget}).status_code==403
  otherowner=issue('owner',fixtures['accounts'][1],fixtures['tenants'][1])
  assert call('GET',f'/v1/desk/cases/{case.case_id}',{'d2c_owner':otherowner}).status_code==404
  shopper=call('GET','/v1/customer/session',headers={'Authorization':'Session '+auth.id,'Origin':'https://store.example.invalid'});assert shopper.status_code==200 and shopper.headers['access-control-allow-origin']=='https://store.example.invalid'and shopper.headers['access-control-allow-credentials']=='true'
  with use_tenant(tenant),SessionLocal()as db:db.add(m.IntakeRequestRow(id=run+'_intake',tenant_id=tenant,kind='order_checks_pending'));db.commit()
  ops_token=issue('ops',config['OPS_USER']);ops={'d2c_ops':ops_token};opsheaders={**proof(ops_token),'X-Ops-Tenant':tenant}
  bad=call('POST',f'/v1/ops/order-check-requests/{run}_intake/decision',ops,opsheaders,{'status':'APPROVED','reason':'policy_review','checklist':{}});assert bad.status_code==409
  checklist={'owner_contact_verified':True,'scope_reviewed':True,'provider_remains_disabled':True}
  def decision(i):return call('POST',f'/v1/ops/order-check-requests/{run}_intake/decision',ops,opsheaders,{'status':'APPROVED'if i else'DECLINED','reason':'policy_review','checklist':checklist})
  assert sorted(r.status_code for r in parallel(decision))==[200,409]
  with use_tenant(tenant),SessionLocal()as db:
   event=db.get(m.PlatformEventRow,__import__('hashlib').sha256(('order-decision:'+run+'_intake').encode()).hexdigest());assert event.payload_json['actor']==config['OPS_USER']and event.payload_json['reason']=='policy_review'and event.payload_json['decided_at']
  assert call('POST',f'/v1/ops/brands/{tenant}/pause',ops,proof(ops_token),{'paused':True,'reason':'security_review'}).status_code==200
  assert call('POST','/v1/desk/pause',owner,headers,{'paused':False,'reason':'merchant_request'}).status_code==403
  assert call('POST',f'/v1/ops/brands/{tenant}/pause',ops,proof(ops_token),{'paused':False,'reason':'security_review'}).status_code==200
  with use_tenant(tenant),SessionLocal()as db:assert db.get(m.TenantAccountRow,tenant).live_enabled_at is None
  assert call('GET','/login?next=https://evil.invalid',owner).headers['location']=='/app/inbox'
  return {'cross_tenant_customer_resource':'404','widget_staff_live_escalation':'denied','CSRF_valid_invalid_missing_origin':'PASS','CORS_console_widget_separation':'PASS','merchant_to_ops':'denied','decision_race':[200,409],'checklist_attribution':'PASS','ops_pause_merchant_resume':'denied','authorized_resume':'PASS','provider_enabled':False}
 def merchant_http_and_key_reveal():
  tenant=fixtures['tenants'][0];email=run+'0@example.invalid'
  assert call('POST','/login',headers={'Origin':config['PUBLIC_APP_URL']},body={'email':email,'password':'incorrect-password'}).status_code==401
  login=call('POST','/login',headers={'Origin':config['PUBLIC_APP_URL']},body={'email':email,'password':fixtures['password']})
  assert login.status_code==200 and lookup(login.cookies['d2c_owner'],'owner')
  from controlplane.keys import reveal_key,authenticate
  with use_tenant(tenant):
   row,raw=issue_key(tenant,role='widget',mode='test')
   with SessionLocal()as db:
    stored=db.get(m.ApiKeyRow,row.id);assert stored.reveal_once.startswith('enc:v2:')and raw not in stored.reveal_once
   assert reveal_key(row.id,tenant)==raw
   assert reveal_key(row.id,tenant)is None
   assert authenticate(raw).tenant_id==tenant
  return {'merchant_valid_invalid_HTTP':'200/401','key_encryption':'Fernet enc:v2','one_time_reveal':'first returns own synthetic key, replay empty','verification':'hash-authenticated correct tenant; no historical key mutation'}

 def ai_and_secrets():
  # Exercise production authority at existing deterministic boundaries.
  from tests.api.test_phase3_security import test_graph_cannot_replace_authority,test_tool_arguments_cannot_grant_authority
  test_graph_cannot_replace_authority();test_tool_arguments_cannot_grant_authority()
  from observability.logging import redact
  raw='synthetic-reset-token-1234567890'
  assert raw not in str(redact({'reset_token':raw,'password':raw,'authorization':raw,'sealed_text':raw}))
  return {'forged_graph_tool_authority':'clamped','approval_execution':'not inferred from graph output; hosted workflow journey separately qualified','unauthorized_effects':0,'log_redaction':'PASS','model_calls':0,'limitation':'model boundary unit doubles; hosted TEST restart/API regression reported separately'}
 def forbidden(*a,**k):raise RuntimeError('External IO forbidden in synthetic qualification')
 try:
  with ExitStack()as stack:
   for target in ('requests.sessions.Session.request','smtplib.SMTP','langchain_openai.ChatOpenAI.invoke','langchain_ollama.ChatOllama.invoke'):stack.enter_context(patch(target,forbidden))
   check('effective_privileges',privileges);check('synthetic_seed',seed);check('authentication_sessions',authentication);check('password_recovery_concurrency',recovery);check('ops_lockout_restart',operations);check('authorization_browser_business',authorization_browser_business);check('ai_and_secret_boundaries',ai_and_secrets);check('merchant_http_key_reveal',merchant_http_and_key_reveal)
  report['status']='PASS'
 except Exception:
  report['status']='FAIL'
 finally:save();engine.dispose()
 print('Phase3A security',report['status'],'evidence',path,flush=True)
 raise SystemExit(report['status']!='PASS')


if __name__=='__main__':main()
