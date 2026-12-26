"""Read-only runtime-role plans and bounded pool/round-trip diagnostics."""
import argparse,os,json,time,statistics,socket,uuid
from pathlib import Path


def main():
 p=argparse.ArgumentParser();p.add_argument('--target',choices=['local','staging'],required=True);p.add_argument('--project-ref');p.add_argument('--label',required=True);a=p.parse_args()
 from evaluation.supabase_stage import PROJECT,environment,HOST
 if a.target=='staging'and a.project_ref!=PROJECT:p.error('Pinned staging required')
 O=Path('docs/backend-release/evidence/phase4a')/a.label
 if O.exists():p.error('Evidence exists')
 O.mkdir(parents=True)
 if a.target=='staging':values=environment('resolv_app')
 else:values={'DATABASE_URL':'postgresql+psycopg2://d2c_test_app:integration-test-only@127.0.0.1:55432/d2c_test','APP_ENV':'development','DB_POOL_SIZE':'2','DB_MAX_OVERFLOW':'0','DB_POOL_TIMEOUT_SECONDS':'1','DB_STATEMENT_TIMEOUT_MS':'20000'}
 os.environ.update(values)
 from sqlalchemy import text,select
 from db.session import engine,SessionLocal
 from db.models import OwnerAccountRow
 from controlplane.tenant_context import use_tenant
 # Select only an explicitly synthetic profiling tenant. No customer/session
 # identifiers are included in plans or diagnostic output.
 with SessionLocal()as db:
  tenant=db.scalar(select(OwnerAccountRow.tenant_id).where(OwnerAccountRow.email.like('p3a_profile4_%@example.invalid')).order_by(OwnerAccountRow.created_at.desc()).limit(1))
 assert tenant,'No phase4 profiling fixture available'
 out={'target':a.target,'runtime_role':None,'plans':{},'round_trip_probe':{},'limits':[]}
 with engine.connect()as c:
  out['runtime_role']=c.execute(text('SELECT current_user')).scalar_one();out['server_max_connections']=c.execute(text('SHOW max_connections')).scalar_one()
  assert out['runtime_role']==('resolv_app'if a.target=='staging'else'd2c_test_app')
  out['statement_timeout']=c.execute(text('SHOW statement_timeout')).scalar_one()
  out['region_settings']={k:c.execute(text("SELECT current_setting(:key,true)"),{'key':k}).scalar_one_or_none()for k in ['supabase.region','app.settings.region']}
  samples=[]
  for _ in range(8):
   started=time.perf_counter();assert c.execute(text('SELECT 1')).scalar_one()==1;samples.append(time.perf_counter()-started)
  out['round_trip_probe']={'samples':samples,'median_seconds':statistics.median(samples),'scope':'Client driver SELECT1 over an already held connection; includes server/driver/pooler/network, not isolated network RTT'}
 allowed={'Node Type','Relation Name','Index Name','Join Type','Startup Cost','Total Cost','Plan Rows','Plan Width','Actual Startup Time','Actual Total Time','Actual Rows','Actual Loops','Rows Removed by Filter','Shared Hit Blocks','Shared Read Blocks','Sort Method','Sort Space Used'}
 def safe(plan):return {**{k:v for k,v in plan.items()if k in allowed},'Plans':[safe(x)for x in plan.get('Plans',[])]}
 queries={
 'inbox':"SELECT case_id FROM cases WHERE tenant_id=:tenant AND provenance<>'TEST' ORDER BY created_at DESC,case_id DESC LIMIT 101",
 'customer_sessions':"SELECT session_id FROM sessions WHERE tenant_id=:tenant ORDER BY updated_at DESC LIMIT 1",
 'active_knowledge':"SELECT c.id FROM knowledge_contents c JOIN knowledge_snapshots s ON s.id=c.id JOIN knowledge_documents d ON d.active_version_id=s.id WHERE d.tenant_id=:tenant AND c.tenant_id=:tenant AND s.tenant_id=:tenant AND NOT d.deleted AND s.status='ingested'",
 'usage':"SELECT requests FROM daily_usage WHERE tenant_id=:tenant ORDER BY day DESC LIMIT 1",
 }
 # Resolve actual table names from mapped metadata rather than assuming API names.
 from db.models import KnowledgeContentRow,KnowledgeSnapshotRow,KnowledgeDocumentRow,DailyUsageRow
 queries['active_knowledge']=queries['active_knowledge'].replace('knowledge_contents',KnowledgeContentRow.__tablename__).replace('knowledge_snapshots',KnowledgeSnapshotRow.__tablename__).replace('knowledge_documents',KnowledgeDocumentRow.__tablename__)
 for name,sql in queries.items():
  with use_tenant(tenant),SessionLocal()as db:
   data=db.execute(text('EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) '+sql),{'tenant':tenant}).scalar_one()[0]
   out['plans'][name]={'plan':safe(data['Plan']),'planning_ms':data.get('Planning Time'),'server_execution_ms':data.get('Execution Time'),'scope':'Safe synthetic SELECT under actual restricted runtime RLS; condition values excluded'}
 from sqlalchemy.exc import DBAPIError
 with engine.connect()as c:
  c.execute(text("SELECT set_config('statement_timeout','50',true)"));started=time.perf_counter()
  try:c.execute(text('SELECT pg_sleep(0.2)'))
  except DBAPIError as exc:
   assert exc.orig.pgcode=='57014';out['cancellation']={'sqlstate':'57014','seconds':time.perf_counter()-started,'scope':'transaction-local50ms diagnostic; default20s remains'}
  else:raise AssertionError('Timeout did not cancel')
 with engine.connect()as c:
  assert c.execute(text('SELECT 1')).scalar_one()==1
  assert c.execute(text('SHOW statement_timeout')).scalar_one()=='20s'
 out['cancellation']['recovered']=True
 out['pool_budget']={'per_process':2,'max_overflow':0,'formula':'2*(API processes + worker processes) plus explicit admin/migration/provider headroom; session-pooler backend use persists for physical client connection lifetime','measured_capacity_limit':'max_connections is not the shared-pooler per-role allowance; hosted production budget not qualified'}
 out['region_evidence']={'host':HOST if a.target=='staging'else'127.0.0.1','endpoint_region':'eu-west-1'if a.target=='staging'else None,'project_region_source':'Accepted region-bearing session-pooler endpoint; database custom region settings may be absent; dashboard/control-plane metadata not independently available','official_sources':['https://supabase.com/docs/guides/platform/regions','https://supabase.com/kb/troubleshooting/how-do-i-update-connection-pool-settings-in-my-dashboard-wAxTJ_'],'retrieved':'2026-12-26'}
 out['status']='PASS';(O/'queries.json').write_text(json.dumps(out,indent=2)+'\n');engine.dispose();print(a.target,'runtime plans/round-trip/cancellation PASS')


if __name__=='__main__':main()
