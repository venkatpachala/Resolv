"""Measure local auth SQL without model calls; remote chat cause stays unestablished."""
import os,json,uuid,time
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from observability.db_profile import ProfilePool,measure


def main():
 url=make_url(os.environ['POSTGRES_TEST_ADMIN_URL'])
 if(url.host,url.port,url.database)!=('127.0.0.1',55432,'d2c_test'):raise RuntimeError('Local test DB only')
 os.environ.update(DATABASE_URL=url.render_as_string(hide_password=False),TOOLS_MODE='mock',LIVE_REFUNDS_ENABLED='0',SUPERVISOR_MODEL='gpt-4o-mini',PLANNER_MODEL='gpt-4o-mini',LLM_PROVIDER='openai',OPENAI_API_KEY='unconfigured',OPS_SESSION_SECRET='synthetic-profile-only-32-characters',KNOWLEDGE_EMBEDDINGS='none')
 from db.session import SessionLocal
 from identity.accounts import signup
 from identity.owner_session import issue_owner_token,read_owner
 from fastapi.testclient import TestClient
 from gateway.main import app
 engine=create_engine(url.set(username='d2c_test_app',password='integration-test-only'),poolclass=ProfilePool,pool_size=2,max_overflow=0)
 SessionLocal.configure(bind=engine)
 account=signup('profile_'+uuid.uuid4().hex+'@example.test','profile-password')
 token=issue_owner_token(account['tenant_id'])
 with measure(engine)as stats:
  start=time.perf_counter()
  result=TestClient(app).get('/v1/auth/session',cookies={'d2c_owner':token})
  assert result.status_code==200
  stats['http_seconds']=time.perf_counter()-start
 stats.update(scope='native local PostgreSQL auth GET only',remote_chat_cause='NOT ESTABLISHED',remote_chat_sql_counts='NOT EXECUTED; staging remains003 pending approval',network_roundtrip_seconds='not separated from database/driver time')
 Path('docs/backend-release/evidence/phase3/auth-profile.json').write_text(json.dumps(stats,indent=2)+'\n')
 engine.dispose()


if __name__=='__main__':main()
