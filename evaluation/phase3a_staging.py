"""Owner-approved, pinned003→004 staging migration; no local destructive runner reuse."""
import argparse,json,os,hashlib,time,subprocess
from pathlib import Path
from evaluation.supabase_stage import PROJECT,HOST,PRIVATE,connect,environment
EVIDENCE=Path('docs/backend-release/evidence/phase3a')
NEW=('security_sessions','password_resets','auth_locks','security_audit','tenant_pauses')


def admin_connection():
 import psycopg2
 c=psycopg2.connect(host=HOST,port=5432,dbname='postgres',user='postgres.'+PROJECT,
   passfile=str(PRIVATE/'admin.pgpass'),sslmode='verify-full',sslrootcert=str(PRIVATE/'prod-ca-2021.crt'),connect_timeout=10,options='-c statement_timeout=20000',application_name='resolv-phase3a-catalog-export')
 return c


def catalog(c):
 result={}
 with c.cursor()as q:
  for label,sql in {
   'identity':'SELECT current_database(),current_user,version()',
   'roles':"SELECT rolname,rolsuper,rolbypassrls,rolcreatedb,rolcreaterole FROM pg_roles WHERE rolname IN ('resolv_app','resolv_migrator') ORDER BY 1",
   'ledger':'SELECT version FROM public.schema_migrations ORDER BY version',
   'tables':"SELECT c.relname,pg_get_userbyid(c.relowner),c.relrowsecurity,c.relforcerowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind='r' ORDER BY 1",
   'policies':"SELECT tablename,policyname,roles,cmd,qual,with_check FROM pg_policies WHERE schemaname='public' ORDER BY 1,2",
   'indexes':"SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='public' ORDER BY 1,2",
   'constraints':"SELECT c.relname,con.conname,pg_get_constraintdef(con.oid) FROM pg_constraint con JOIN pg_class c ON c.oid=con.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' ORDER BY 1,2",
   'triggers':"SELECT c.relname,t.tgname,pg_get_triggerdef(t.oid) FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND NOT t.tgisinternal ORDER BY 1,2",
   'tenants':'SELECT id FROM public.tenants ORDER BY id',
  }.items():q.execute(sql);result[label]=q.fetchall()
 assert result['identity'][0][0]=='postgres' and result['identity'][0][2].startswith('PostgreSQL 17.12 ')
 assert all(not any(r[1:])for r in result['roles'])
 assert all(t[0].startswith(('p2b_','p3a_'))for t in result['tenants']),'Non-synthetic staging tenant: stop'
 with c.cursor()as q:
  q.execute("SELECT count(*) FROM owner_accounts WHERE email NOT LIKE '%@example.invalid' AND email NOT LIKE '%@example.test'")
  assert q.fetchone()[0]==0,'Unexpected non-synthetic account: stop'
 result['tls_in_use']=c.info.ssl_in_use
 return result


def main():
 p=argparse.ArgumentParser();p.add_argument('--project-ref',required=True);p.add_argument('--apply-authorized004',action='store_true');a=p.parse_args()
 if a.project_ref!=PROJECT or not a.apply_authorized004:p.error('Pinned project and explicit approved004 required')
 EVIDENCE.mkdir(exist_ok=True);beforefile=EVIDENCE/'staging-before004.json'
 if beforefile.exists():raise RuntimeError('Prior prechange evidence exists; inspect before resume')
 admin=admin_connection();admin.set_session(readonly=True)
 before=catalog(admin);assert [x[0]for x in before['ledger']]==['001_pilot','002_conversation_provenance','003_integrity_and_documents']
 assert len(before['tables'])==38 and all(x[1]=='resolv_migrator'for x in before['tables'])
 admin.rollback();admin.close();beforefile.write_text(json.dumps(before,indent=2,default=str)+'\n')
 # Prechange schema-only recovery archive contains no data/credentials.
 archive=PRIVATE/'phase3a-before004-schema.dump'
 if archive.exists():raise RuntimeError('Prechange schema archive already exists')
 argv=['docker','run','--rm','--user',f'{os.getuid()}:{os.getgid()}','--network','host','--mount',f'type=bind,src={PRIVATE},dst=/work','-e','PGPASSFILE=/work/admin.pgpass','-e','PGSSLMODE=verify-full','-e','PGSSLROOTCERT=/work/prod-ca-2021.crt','-e','PGCONNECT_TIMEOUT=10','postgres:17','pg_dump','--host',HOST,'--port','5432','--username','postgres.'+PROJECT,'--dbname','postgres','--schema','public','--schema-only','--format','custom','--lock-wait-timeout=10000','--file','/work/'+archive.name]
 started=time.monotonic();r=subprocess.run(argv,capture_output=True,timeout=180)
 if r.returncode:raise RuntimeError('Prechange schema export failed')
 archive.chmod(0o600)
 recovery={'archive':str(archive),'schema_only':True,'bytes':archive.stat().st_size,'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'seconds':time.monotonic()-started}
 values=environment('resolv_migrator');os.environ.update(values);os.environ['DATABASE_URL']='sqlite:///:memory:'
 from db.session import build_database_engine
 from db.migrate import apply_migrations,verify_schema,VERSIONS
 from sqlalchemy import text
 engine=build_database_engine(values['MIGRATION_DATABASE_URL'])
 # Authorized migration and grants commit atomically under the normal serialized lifecycle.
 apply_migrations(engine);verify_schema(engine)
 sql=Path('deployments/supabase-phase3-grants.sql').read_text()
 with engine.begin()as c:c.execute(text(sql))
 apply_migrations(engine);verify_schema(engine)
 admin=admin_connection();admin.set_session(readonly=True);after=catalog(admin);admin.close()
 oldpolicies=[row for row in after['policies']if row[0]not in NEW and row[1]!='security_owner_password_update']
 assert oldpolicies==before['policies'],'Existing policies changed'
 assert [r[0]for r in after['ledger']]==list(VERSIONS)
 assert len(after['tables'])==43
 assert all(r[2]and r[3]for r in after['tables'])
 (EVIDENCE/'staging-after004.json').write_text(json.dumps(after,indent=2,default=str)+'\n')
 (EVIDENCE/'migration004.json').write_text(json.dumps({'status':'PASS','project_ref':PROJECT,'principal':'resolv_migrator','ledger':list(VERSIONS),'replay':'PASS','existing_policy_preservation':'PASS','tables':43,'certificate_sha256':hashlib.sha256((PRIVATE/'prod-ca-2021.crt').read_bytes()).hexdigest(),'authorized_sql_sha256':hashlib.sha256(sql.encode()).hexdigest(),'prechange_recovery':recovery},indent=2)+'\n')
 engine.dispose();print('Authorized staging004 migration and grant lifecycle PASS')


if __name__=='__main__':
 try:main()
 except Exception as exc:
  print(json.dumps({'status':'FAIL','exception':type(exc).__name__,'sqlstate':getattr(getattr(exc,'orig',exc),'pgcode',None)}));raise SystemExit(1)
