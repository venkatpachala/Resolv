"""Bounded local-vs-staging SQL diagnostics with identical deterministic model output."""
import argparse,os,json,time,uuid
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch
from evaluation.supabase_stage import PROJECT,environment


def main():
 p=argparse.ArgumentParser();p.add_argument('--target',choices=['local','staging'],required=True);p.add_argument('--project-ref');p.add_argument('--authorize-synthetic-writes',action='store_true');a=p.parse_args()
 if not a.authorize_synthetic_writes or(a.target=='staging'and a.project_ref!=PROJECT):p.error('Explicit synthetic write scope / pinned staging required')
 from sqlalchemy import create_engine,select
 from sqlalchemy.engine import make_url
 values=environment('resolv_app')
 if a.target=='local':
  u=make_url(os.environ['POSTGRES_TEST_ADMIN_URL']);assert (u.host,u.port,u.database)==('127.0.0.1',55432,'d2c_test')
  url=u.set(username='d2c_test_app',password='integration-test-only')
 else:url=make_url(values['DATABASE_URL']);assert url.host=='aws-1-eu-west-1.pooler.supabase.com'and url.database=='postgres'
 os.environ.update(values);os.environ['DATABASE_URL']='sqlite:///:memory:'
 import db.session as session_module
 from db.session import SessionLocal,build_database_engine
 if a.target=='staging':engine=build_database_engine(url.render_as_string(hide_password=False))
 else:engine=create_engine(url,pool_size=2,max_overflow=0,pool_pre_ping=True)
 SessionLocal.configure(bind=engine);session_module.engine=engine;os.environ['DATABASE_URL']=url.render_as_string(hide_password=False)
 from identity.accounts import signup
 from identity.security_sessions import issue
 from db.models import OwnerAccountRow
 from controlplane.knowledge import store_text
 from controlplane.tenant_context import use_tenant
 from identity.session import create_customer_session
 from rag.managed import TenantRetriever
 from fastapi.testclient import TestClient
 from gateway.main import app,support_runtime
 from langchain_core.messages import AIMessage
 from observability.db_profile import measure
 run='p3a_profile_'+uuid.uuid4().hex[:10];account=signup(run+'@example.invalid','synthetic-profile-password');tenant=account['tenant_id']
 with SessionLocal()as db:actor=db.scalar(select(OwnerAccountRow.id).where(OwnerAccountRow.tenant_id==tenant))
 owner=issue('owner',actor,tenant)
 with use_tenant(tenant):
  store_text(tenant,'Returns','returns','1. Returns are accepted in original packaging within thirty days.')
  auth=create_customer_session(tenant,run+'_customer')
 def graph(inputs):
  docs=TenantRetriever().retrieve('returns packaging',metadata_filter={'tenant_id':tenant})
  return {**inputs,'messages':list(inputs.get('messages')or[])+[AIMessage(content='Returns are accepted within thirty days in original packaging.')],'intent':'policy_query','intent_type':'knowledge','citations':[d.metadata['citation']for d in docs],'retrieved_docs':docs,'needs_escalation':False,'escalated':False}
 result={'target':a.target,'project_ref':PROJECT if a.target=='staging'else None,'run_id':run,'tenant':tenant,'pool_size':2,'max_overflow':0,'AI':'deterministic double; actual retrieval and persistence','checks':{},'samples_per_operation':1,'TLS':'verify-full'if a.target=='staging'else'local disposable Docker without TLS','measurement_limits':'Execute time includes driver/network waits; commit/rollback, TLS and network components not separately attributed; acquisition time not instrumented; no throughput claim'}
 def timed(name,fn):
  with measure(engine)as stats:
   started=time.perf_counter();value=fn();wall=time.perf_counter()-started
  stats['wall_seconds']=wall;stats['acquisition_seconds']=None;stats['status']='PASS'
  if hasattr(value,'status_code'):assert value.status_code==200,(name,value.status_code);stats['http_status']=value.status_code
  else:assert value;stats['returned_documents']=len(value)
  result['checks'][name]=stats;Path('docs/backend-release/evidence/phase3a/performance-'+a.target+'.json').write_text(json.dumps(result,indent=2)+'\n');print(name,'PASS',round(wall,3),flush=True)
 client=TestClient(app,base_url='https://resolv-staging.invalid')
 def forbidden(*a,**k):raise RuntimeError('Paid model/provider/mail IO forbidden')
 with ExitStack()as stack:
  stack.enter_context(patch.object(support_runtime,'graph_invoker',graph))
  for target in ('requests.sessions.Session.request','smtplib.SMTP','langchain_openai.ChatOpenAI.invoke','langchain_ollama.ChatOllama.invoke'):stack.enter_context(patch(target,forbidden))
  timed('authentication_only',lambda:client.get('/v1/auth/session',cookies={'d2c_owner':owner}))
  timed('new_session_chat',lambda:client.post('/v1/chat',headers={'Authorization':'Session '+auth.id},json={'message':'What is the return policy?'}))
  timed('existing_session_chat',lambda:client.post('/v1/chat',headers={'Authorization':'Session '+auth.id},json={'message':'Tell me the return policy again.'}))
  timed('dashboard',lambda:client.get('/v1/desk/dashboard',cookies={'d2c_owner':owner}))
  timed('inbox',lambda:client.get('/v1/desk/cases',cookies={'d2c_owner':owner}))
  def retrieve():
   with use_tenant(tenant):return TenantRetriever().retrieve('returns packaging',metadata_filter={'tenant_id':tenant})
  timed('knowledge_retrieval_service',retrieve)
 client.close();engine.dispose()


if __name__=='__main__':main()
