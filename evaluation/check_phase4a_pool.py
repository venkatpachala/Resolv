"""Restricted-role physical reuse, tenant reset and bounded pool recovery."""
import argparse,os,time,json
from pathlib import Path


def main():
 p=argparse.ArgumentParser();p.add_argument('--evidence-phase',choices=['phase4a','phase4b'],default='phase4a');p.add_argument('--target',choices=['local','staging'],required=True);p.add_argument('--project-ref');a=p.parse_args()
 from evaluation.supabase_stage import PROJECT,environment
 if a.target=='staging':
  if a.project_ref!=PROJECT:p.error('Pinned staging required')
  os.environ.update(environment('resolv_app'))
 else:os.environ.update(APP_ENV='development',DATABASE_URL='postgresql+psycopg2://d2c_test_app:integration-test-only@127.0.0.1:55432/d2c_test',DB_POOL_SIZE='2',DB_MAX_OVERFLOW='0',DB_STATEMENT_TIMEOUT_MS='20000')
 # Isolated diagnostic pool: shortened pool-admission timeout only, no change to
 # persistent API/worker settings or20-second SQL deadline.
 os.environ['DB_POOL_TIMEOUT_SECONDS']='0.1'
 from db.session import SessionLocal,engine
 from db.models import OwnerAccountRow,CaseRow
 from sqlalchemy import select,text,func
 from sqlalchemy.exc import TimeoutError
 from controlplane.tenant_context import use_tenant
 with SessionLocal()as db:tenant=db.scalar(select(OwnerAccountRow.tenant_id).where(OwnerAccountRow.email.like('p3a_profile4_%@example.invalid')).limit(1))
 assert tenant
 identities=[];checks=[]
 for scope,visible in [(tenant,True),('phase4a_nonexistent_tenant',False),('',False),(tenant,True)]:
  with use_tenant(scope),SessionLocal()as db:
   identities.append(db.execute(text('SELECT pg_backend_pid()')).scalar_one())
   count=db.scalar(select(func.count()).select_from(CaseRow))
   assert bool(count)==visible
   assert db.execute(text("SELECT current_setting('app.tenant_id',true)")).scalar_one()==scope
   checks.append({'expected_visible':visible,'visible':bool(count)})
 with engine.connect()as c:
  assert c.execute(text("SELECT current_setting('app.tenant_id',true)")).scalar_one()in (None,'')
  assert c.execute(text("SELECT current_setting('app.customer_session_id',true)")).scalar_one()in (None,'')
  assert c.execute(text('SHOW statement_timeout')).scalar_one()=='20s'
  role=c.execute(text('SELECT current_user')).scalar_one()
 assert role==('resolv_app'if a.target=='staging'else'd2c_test_app')
 with engine.connect()as first,engine.connect()as second:
  started=time.perf_counter()
  try:
   with engine.connect():raise AssertionError('Pool exceeded configured budget')
  except TimeoutError:elapsed=time.perf_counter()-started
 with engine.connect()as c:assert c.execute(text('SELECT 1')).scalar_one()==1
 out={'status':'PASS','target':a.target,'role':role,'sequential_checkouts':len(identities),'distinct_backend_processes':len(set(identities)),'same_backend_reused':len(set(identities))==1,'scope_checks':checks,'tenant_and_customer_context_cleared':True,'pool_size':2,'max_overflow':0,'diagnostic_pool_wait_timeout_seconds':.1,'observed_wait_seconds':elapsed,'timeout_and_recovery':'PASS','SQL_statement_timeout':'20s','scope':'Synthetic tenant counts and context only; no session identifiers or backend PIDs exported; shortened diagnostic admission timeout does not alter runtime configuration.'}
 (Path('docs/backend-release/evidence')/a.evidence_phase/('pool-'+a.target+'.json')).write_text(json.dumps(out,indent=2)+'\n');engine.dispose();print(a.target,'pool reuse/reset/capacity recovery PASS')


if __name__=='__main__':main()
