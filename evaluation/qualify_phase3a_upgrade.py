"""Direct003→004 qualification from the actual accepted pre-Phase3 source checkpoint."""
import os,json,subprocess,uuid,sys
from pathlib import Path


def main():
 from sqlalchemy import create_engine,text,inspect
 from sqlalchemy.engine import make_url
 url=make_url(os.environ['POSTGRES_TEST_ADMIN_URL'])
 if (url.host,url.port,url.database,url.username)!=('127.0.0.1',55432,'d2c_test','testadmin'):raise RuntimeError('Disposable local source only')
 evidence=Path('docs/backend-release/evidence/phase3a');evidence.mkdir(exist_ok=True)
 checkpoints=json.loads((evidence/'git-checkpoints.json').read_text());commit=checkpoints['accepted_checkpoint']
 source=Path('artifacts/backend-release/phase3a/accepted-source').resolve();source.mkdir(parents=True,exist_ok=True)
 for n in subprocess.check_output(['git','ls-tree','-r','--name-only',commit],text=True).splitlines():
  if not n.endswith(('.py','.sql','.yaml')) or n.startswith(('web/','tests/')):continue
  p=source/n;expected=subprocess.check_output(['git','show',commit+':'+n]);p.parent.mkdir(parents=True,exist_ok=True)
  if p.exists():assert p.read_bytes()==expected,'Unexpected accepted-source content'
  else:p.write_bytes(expected)
 name='d2c_test_p3a_'+uuid.uuid4().hex[:10]
 admin=create_engine(url,isolation_level='AUTOCOMMIT')
 with admin.connect()as c:c.exec_driver_sql('CREATE DATABASE "'+name+'"')
 target=url.set(database=name)
 env=dict(os.environ,DATABASE_URL=target.render_as_string(hide_password=False),PYTHONPATH=str(source),TOOLS_MODE='mock',KNOWLEDGE_EMBEDDINGS='none',LIVE_REFUNDS_ENABLED='0',OPS_SESSION_SECRET=uuid.uuid4().hex,APP_ENV='development')
 seed=r'''
import json,os,uuid
from sqlalchemy import text,select
from db.migrate import apply_migrations,VERSIONS
from db.session import engine,SessionLocal
from db import models as m
from controlplane.keys import ensure_tenant
from controlplane.tenant_context import use_tenant
from controlplane.provenance import provenance_scope
from identity.session import create_customer_session
from memory.service import MemoryService
from controlplane.knowledge import store_text
assert len(VERSIONS)==3
apply_migrations()
with engine.begin()as c:
 c.execute(text('GRANT USAGE ON SCHEMA public TO d2c_test_app'))
 c.execute(text('GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO d2c_test_app'))
 c.execute(text('GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO d2c_test_app'))
 c.execute(text('REVOKE INSERT,UPDATE,DELETE ON schema_migrations FROM d2c_test_app'))
for tenant in ('p3a_upgrade_a','p3a_upgrade_b'):
 with use_tenant(tenant),provenance_scope('TEST'):
  ensure_tenant(tenant,'Synthetic003 upgrade')
  auth=create_customer_session(tenant,tenant+'-customer')
  memory=MemoryService();session=memory.create_session(tenant_id=tenant,customer_id=auth.customer_ref)
  case=memory.create_case(tenant_id=tenant,customer_id=auth.customer_ref,session_id=session.session_id)
  store_text(tenant,'Returns','returns','1. Returns accepted within thirty days in original packaging.')
  with SessionLocal()as d:
   d.add(m.MessageRow(session_id=session.session_id,case_id=case.case_id,role='user',content='Synthetic historical003 question'))
   d.add(m.WorkflowRunRow(id=uuid.uuid4().hex,tenant_id=tenant,case_id=case.case_id,workflow_name='refund',status='waiting_input',input_json={'tools_mode':'live'}));d.commit()
with engine.connect()as c:assert len(c.execute(text('SELECT version FROM schema_migrations')).all())==3
'''
 result=subprocess.run([sys.executable,'-c',seed],cwd=source,env=env,capture_output=True)
 if result.returncode:raise RuntimeError('Accepted003 seeding failed: '+result.stderr.decode()[-2000:])
 engine=create_engine(target)
 def snapshot():
  with engine.connect()as c:
   return {table:[list(row)for row in c.execute(text('SELECT * FROM '+table+' ORDER BY 1')).all()]for table in ('cases','sessions','messages','workflow_runs','knowledge_documents','knowledge_versions','knowledge_contents')}
 before=snapshot();assert len(before['cases'])==2 and len(before['workflow_runs'])==2
 os.environ.update(DATABASE_URL='sqlite:///:memory:',TOOLS_MODE='mock')
 from db.migrate import apply_migrations,verify_schema,VERSIONS
 apply_migrations(engine);verify_schema(engine);apply_migrations(engine)
 assert snapshot()==before
 restricted=create_engine(target.set(username='d2c_test_app',password='integration-test-only'))
 with restricted.connect()as c:
  assert c.execute(text('SELECT count(*) FROM cases')).scalar_one()==0
  c.execute(text("SELECT set_config('app.tenant_id','p3a_upgrade_a',true)"))
  assert c.execute(text('SELECT count(*) FROM cases')).scalar_one()==1
  assert c.execute(text("SELECT count(*) FROM cases WHERE tenant_id='p3a_upgrade_b'")).scalar_one()==0
  assert c.execute(text('SELECT DISTINCT provenance FROM workflow_runs')).scalar_one()=='TEST'
 report={'status':'PASS','database':name,'accepted_source_commit':commit,'from_revision':'003_integrity_and_documents','to_revision':VERSIONS[-1],'historical_rows_unchanged':{k:len(v)for k,v in before.items()},'replay':'PASS','restricted_role_tenant_isolation':'PASS','TEST_workflow_state':'preserved waiting_input, no execution','new_tables':sorted(set(inspect(engine).get_table_names())-set(before))}
 (evidence/'direct003-upgrade.json').write_text(json.dumps(report,indent=2)+'\n');print('Direct actual003→004 upgrade PASS')
 restricted.dispose();engine.dispose();admin.dispose()


if __name__=='__main__':main()
