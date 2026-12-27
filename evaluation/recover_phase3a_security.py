"""Populated synthetic security export; isolated new local PG17 DB, source never restored."""
import argparse,json,os,secrets,subprocess,time,hashlib,uuid
from pathlib import Path
from evaluation.supabase_stage import PROJECT,HOST,PRIVATE,environment,write_private
OUT=Path('docs/backend-release/evidence/phase3a');CONTAINER='resolv-phase2b-restore'


def main():
 p=argparse.ArgumentParser();p.add_argument('--project-ref',required=True);p.add_argument('--run-id',required=True);p.add_argument('--authorize-synthetic-restore',action='store_true');a=p.parse_args()
 if a.project_ref!=PROJECT or not a.authorize_synthetic_restore or not __import__('re').fullmatch(r'p3a_[a-f0-9]{12}',a.run_id):p.error('Pinned project and synthetic restore scope required')
 fixture=json.loads((PRIVATE/(a.run_id+'-fixture.json')).read_text());qualified=json.loads((OUT/(a.run_id+'-security.json')).read_text());assert qualified['status']=='PASS'
 os.environ.update(environment('resolv_app'));os.environ.update(fixture['config'])
 from sqlalchemy import create_engine,select,text
 from sqlalchemy.engine import URL
 from sqlalchemy.orm import sessionmaker
 from db.session import engine,SessionLocal
 from db import models as m
 from controlplane.tenant_context import use_tenant
 from identity.security_sessions import digest,lookup
 from controlplane.vault import open_seal
 from psycopg2.extras import execute_values,Json
 import psycopg2
 selected={}
 def rows(cls,where):
  with engine.connect()as c:return [dict(r)for r in c.execute(select(cls.__table__).where(where)).mappings()]
 selected['tenants']=rows(m.TenantAccountRow,m.TenantAccountRow.id.in_(fixture['tenants']))
 selected['owner_accounts']=rows(m.OwnerAccountRow,m.OwnerAccountRow.id.in_(fixture['accounts']))
 selected['security_sessions']=rows(m.SecuritySessionRow,(m.SecuritySessionRow.actor_id.in_(fixture['accounts']+[fixture['config']['OPS_USER'],fixture.get('ops_actor','')])) )
 selected['password_resets']=rows(m.PasswordResetRow,m.PasswordResetRow.account_id.in_(fixture['accounts']))
 selected['auth_locks']=rows(m.AuthLockRow,m.AuthLockRow.id.in_(fixture['lock_ids']))
 selected['security_audit']=rows(m.SecurityAuditRow,(m.SecurityAuditRow.tenant_id.in_(fixture['tenants']))|(m.SecurityAuditRow.actor_id.in_(fixture['accounts']+[fixture['config']['OPS_USER'],fixture.get('ops_actor','')]+fixture['lock_ids'])))
 selected['tenant_pauses']=[];selected['delivery_outbox']=[]
 for tenant in fixture['tenants']:
  with use_tenant(tenant),SessionLocal()as db:
   for cls in (m.TenantPauseRow,m.OutboxRow):selected[cls.__tablename__]+=[{col.name:getattr(row,col.name)for col in cls.__table__.columns}for row in db.scalars(select(cls).where(cls.tenant_id==tenant))]
 assert all(selected[x]for x in ('tenants','owner_accounts','security_sessions','password_resets','auth_locks','security_audit','tenant_pauses','delivery_outbox'))
 assert any(r['revoked_at']for r in selected['security_sessions'])and any(r['used_at']for r in selected['password_resets'])
 # JSON stores synthetic hashes and encrypted payload, never raw session/reset tokens or key material.
 export=PRIVATE/(a.run_id+'-security-data.json');write_private(export,json.dumps(selected,default=str))
 def run(argv,input=None):
  r=subprocess.run(argv,input=input,capture_output=True,timeout=180)
  if r.returncode:raise RuntimeError('Synthetic restore command failed: '+r.stderr.decode(errors='replace')[-600:])
  return r.stdout
 info=json.loads(run(['docker','inspect',CONTAINER]))[0];assert info['Config']['Image']=='postgres:17'and info['NetworkSettings']['Ports']['5432/tcp']==[{'HostIp':'127.0.0.1','HostPort':'55433'}]
 schema=PRIVATE/(a.run_id+'-schema.dump')
 start=time.monotonic()
 run(['docker','run','--rm','--user',f'{os.getuid()}:{os.getgid()}','--network','host','--mount',f'type=bind,src={PRIVATE},dst=/work','-e','PGPASSFILE=/work/admin.pgpass','-e','PGSSLMODE=verify-full','-e','PGSSLROOTCERT=/work/prod-ca-2021.crt','postgres:17','pg_dump','--host',HOST,'--port','5432','--username','postgres.'+PROJECT,'--dbname','postgres','--schema','public','--schema-only','--format','custom','--file','/work/'+schema.name])
 schema.chmod(0o600);backup_seconds=time.monotonic()-start
 nonce=uuid.uuid4().hex[:8];database='d2c_phase3a_restore_'+nonce;role='p3a_restore_app_'+nonce;password=secrets.token_urlsafe(32)
 adminenv={l.split('=',1)[0]:l.split('=',1)[1]for l in (PRIVATE/'restore-container.env').read_text().splitlines()}
 admin=psycopg2.connect(host='127.0.0.1',port=55433,dbname='postgres',user='restoreadmin',password=adminenv['POSTGRES_PASSWORD']);admin.autocommit=True
 from psycopg2 import sql
 with admin.cursor()as c:
  c.execute('SELECT version()');assert c.fetchone()[0].startswith('PostgreSQL 17.12 ')
  c.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(database)))
  c.execute(sql.SQL('CREATE ROLE {} LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE PASSWORD %s').format(sql.Identifier(role)),(password,))
 admin.close()
 run(['docker','cp',str(schema),CONTAINER+':/tmp/'+schema.name])
 listing=run(['docker','exec',CONTAINER,'pg_restore','--list','/tmp/'+schema.name]).decode();filtered='\n'.join(l for l in listing.splitlines()if l.startswith(';')or'resolv_migrator'in l)+'\n'
 run(['docker','exec','-i',CONTAINER,'sh','-c','cat > /tmp/p3a-'+nonce+'.list'],filtered.encode())
 started=time.monotonic();run(['docker','exec',CONTAINER,'pg_restore','--exit-on-error','--no-owner','--no-acl','--use-list','/tmp/p3a-'+nonce+'.list','-U','restoreadmin','-d',database,'/tmp/'+schema.name])
 target=psycopg2.connect(host='127.0.0.1',port=55433,dbname=database,user='restoreadmin',password=adminenv['POSTGRES_PASSWORD'])
 with target.cursor()as c:
  # Use source ledger only as version metadata; no source customer data is restored.
  for version in ('001_pilot','002_conversation_provenance','003_integrity_and_documents','004_security_lifecycle'):c.execute('INSERT INTO schema_migrations(version) VALUES (%s)',(version,))
  for table,items in selected.items():
   columns=list(items[0]);values=[tuple(Json(row[k])if isinstance(row[k],(dict,list))else row[k]for k in columns)for row in items]
   execute_values(c,sql.SQL('INSERT INTO {} ({}) VALUES %s').format(sql.Identifier(table),sql.SQL(',').join(map(sql.Identifier,columns))),values)
  c.execute('REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC,anon,authenticated,service_role')
  # Clone only runtime policies into a dedicated restricted restore role. Existing local roles/passwords are untouched.
  c.execute("SELECT tablename,policyname,cmd,qual,with_check FROM pg_policies WHERE schemaname='public' AND 'resolv_app'=ANY(roles)")
  policies=c.fetchall()
  for table,name,cmd,qual,check in policies:
   statement=sql.SQL('CREATE POLICY {} ON {} FOR '+cmd+' TO {}').format(sql.Identifier('restore_'+name),sql.Identifier(table),sql.Identifier(role))
   if qual:statement+=sql.SQL(' USING ('+qual+')')
   if check:statement+=sql.SQL(' WITH CHECK ('+check+')')
   c.execute(statement)
  c.execute(sql.SQL('GRANT USAGE ON SCHEMA public TO {}').format(sql.Identifier(role)))
  grants=Path('deployments/supabase-phase3-grants.sql').read_text()
  # Required existing roles are present from the earlier isolated drill. Only this new database is targeted.
  c.execute(sql.SQL('GRANT SELECT,INSERT ON tenants,owner_accounts,delivery_outbox,schema_migrations TO {}').format(sql.Identifier(role)))
  for table in ('security_sessions','password_resets','auth_locks','security_audit','tenant_pauses'):c.execute(sql.SQL('GRANT SELECT,INSERT ON {} TO {}').format(sql.Identifier(table),sql.Identifier(role)))
  for table,cols in [('security_sessions','last_seen_at,revoked_at'),('password_resets','used_at'),('auth_locks','failures,window_start,locked_until,disabled'),('tenant_pauses','active,actor_id,reason,updated_at'),('owner_accounts','password_hash')]:c.execute(sql.SQL('GRANT UPDATE('+cols+') ON {} TO {}').format(sql.Identifier(table),sql.Identifier(role)))
  counts={}
  for table,items in selected.items():c.execute(sql.SQL('SELECT count(*) FROM {}').format(sql.Identifier(table)));counts[table]=c.fetchone()[0];assert counts[table]==len(items)
 target.commit();restore_seconds=time.monotonic()-started
 with target.cursor() as c:
  try:c.execute('UPDATE security_audit SET reason=reason')
  except Exception as exc:assert exc.pgcode=='P0001';target.rollback()
  else:raise AssertionError('Restored immutable audit trigger did not fire')
 url=URL.create('postgresql+psycopg2',username=role,password=password,host='127.0.0.1',port=55433,database=database)
 restricted=create_engine(url,pool_size=2,max_overflow=0);SessionLocal.configure(bind=restricted)
 from db.migrate import verify_schema
 verify_schema(restricted)
 with restricted.connect()as c:
  assert not any(c.execute(text('SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user')).one())
  assert c.scalar(text('SELECT count(*) FROM tenant_pauses'))==0
  try:c.execute(text('DELETE FROM security_audit WHERE false'))
  except Exception as exc:assert exc.orig.pgcode=='42501'
  else:raise AssertionError('Audit mutation allowed')
 assert lookup(fixture['sessions']['revoked'],'owner')is None
 assert lookup(fixture['sessions']['owner_active'],'owner')is not None
 for token in fixture['reset_tokens']:
  with SessionLocal()as db:assert db.get(m.PasswordResetRow,digest(token)).used_at
 pending=[r for r in selected['delivery_outbox']if r['status']=='pending'and r['kind']=='password_reset'];assert pending
 # Wrong synthetic vault key fails, separately retained synthetic key succeeds.
 from cryptography.fernet import Fernet
 with __import__('unittest.mock',fromlist=['patch']).patch.dict(os.environ,{'CREDENTIAL_ENCRYPTION_KEYS':Fernet.generate_key().decode()}):
  try:open_seal(pending[0]['payload_json']['sealed_text'])
  except ValueError:pass
  else:raise AssertionError('Wrong vault key accepted')
 assert '#token='in open_seal(pending[0]['payload_json']['sealed_text'])
 # Recovery gate: revoke all restored sessions/tokens before service startup; proof/key rotation is an additional runbook step.
 # Fingerprint invalidation is the release gate for an older backup; do not start with historical credentials.
 with target.cursor()as c:
  c.execute('UPDATE security_sessions SET revoked_at=COALESCE(revoked_at,CURRENT_TIMESTAMP)')
  c.execute('UPDATE password_resets SET used_at=COALESCE(used_at,CURRENT_TIMESTAMP)')
  c.execute("UPDATE delivery_outbox SET status='dead',payload_json='{}'::json WHERE kind='password_reset'")
 target.commit()
 for token in fixture['sessions'].values():assert lookup(token,'owner')is None and lookup(token,'ops')is None
 report={'status':'PASS','project_ref':PROJECT,'run_id':a.run_id,'source_overwritten':False,'restore_database':database,'restore_role':role,'postgresql':'17.12','export_tables_counts':counts,'backup_seconds':round(backup_seconds,3),'restore_seconds':round(restore_seconds,3),'schema_bytes':schema.stat().st_size,'data_bytes':export.stat().st_size,'schema_sha256':hashlib.sha256(schema.read_bytes()).hexdigest(),'data_sha256':hashlib.sha256(export.read_bytes()).hexdigest(),'RLS':'FORCE RLS retained; missing-context pauses hidden; restricted role; append-only audit denied','revoked_sessions_consumed_tokens':'preserved','encrypted_payload':'correct separately held synthetic key succeeds; wrong key denied','post_restore_gate':'all restored sessions/reset tokens revoked; reset payloads suppressed before application startup','limitations':['Targeted synthetic security export plus schema; not full database disaster recovery','A backup alone cannot know revocations after its snapshot; revoke sessions/reset tokens and rotate API/provider credentials or reconcile an authoritative revocation journal before release','No real SMTP/providers or frontend browser tested','No source production secret keys included in export']}
 (OUT/'populated-security-recovery.json').write_text(json.dumps(report,indent=2)+'\n')
 target.close();restricted.dispose();engine.dispose();print('Populated synthetic PostgreSQL17 security restore PASS')


if __name__=='__main__':main()
