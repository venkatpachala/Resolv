"""Persisted TEST scope survives a real Python process restart on pinned staging."""
import argparse,json,os,subprocess,sys,time,uuid
from pathlib import Path
from evaluation.supabase_stage import PROJECT,EVIDENCE,environment,connect


def main():
 global EVIDENCE
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--project-ref',required=True);p.add_argument('--tenant',required=True)
 p.add_argument('--authorize-synthetic-writes',action='store_true');p.add_argument('--evidence-dir');args=p.parse_args()
 if args.evidence_dir:
  candidate=Path(args.evidence_dir)
  if not candidate.resolve().is_relative_to(Path('docs/backend-release/evidence/phase3a').resolve()):p.error('Evidence must remain in Phase3A')
  EVIDENCE=candidate;EVIDENCE.mkdir(parents=True,exist_ok=True)
 if args.project_ref!=PROJECT or not args.authorize_synthetic_writes or not args.tenant.startswith('p2b_'):
  p.error('Pinned project, synthetic tenant and explicit authorization required')
 started=time.monotonic();os.environ.update(environment('resolv_app'))
 c=connect('resolv_app');c.close()
 from db.session import SessionLocal
 from db.models import TenantAccountRow,WorkflowRunRow
 from controlplane.tenant_context import use_tenant
 from controlplane.provenance import provenance_scope
 from identity.session import create_customer_session
 from memory.service import MemoryService
 tenant=args.tenant
 with SessionLocal()as db:assert db.get(TenantAccountRow,tenant)is not None
 with use_tenant(tenant),provenance_scope('TEST'):
  auth=create_customer_session(tenant,'restart_'+uuid.uuid4().hex)
  memory=MemoryService();session=memory.create_session(tenant_id=tenant,customer_id=auth.customer_ref)
  case=memory.create_case(session_id=session.session_id,tenant_id=tenant,customer_id=auth.customer_ref)
  run_id=uuid.uuid4().hex;interaction=uuid.uuid4().hex
  with SessionLocal()as db:
   db.add(WorkflowRunRow(id=run_id,tenant_id=tenant,case_id=case.case_id,workflow_name='order_status',status='waiting_auth',input_json={'tools_mode':'live'}));db.commit()
 values=dict(tenant=tenant,case=case.case_id,customer=auth.customer_ref,session=session.session_id,run=run_id,interaction=interaction)
 script='''
import json,os
v=json.loads(os.environ['RESOLV_RESTART_FIXTURE'])
from db.session import SessionLocal
from db.models import InteractionRow,OutboxRow
from sqlalchemy import select,func
from controlplane.tenant_context import use_tenant
from controlplane.provenance import current
from controlplane.mode import current_tools_mode
from workflows.engine import WorkflowEngine
from workflows.context import WorkflowContext
from controlplane.outbox import enqueue
engine=WorkflowEngine()
def guarded_step(*args):
 assert current()=='TEST' and current_tools_mode()=='mock'
 with SessionLocal()as db:
  db.add(InteractionRow(interaction_id=v['interaction'],conversation_id=v['session'],tenant_id=v['tenant'],customer_id=v['customer'],case_id=v['case'],response='Restart double'))
  enqueue(db,tenant_id=v['tenant'],key='restart:'+v['run'],kind='email',payload={'run_id':v['run'],'to':'never@example.invalid'})
  db.commit()
 return 'safe'
engine._walk_steps=guarded_step
with use_tenant(v['tenant']):
 assert engine._walk(v['run'],WorkflowContext(tenant_id=v['tenant'],case_id=v['case'],customer_id=v['customer'],tools_mode='live'),None)=='safe'
 with SessionLocal()as db:
  assert db.get(InteractionRow,v['interaction']).provenance=='TEST'
  assert db.scalar(select(func.count()).select_from(OutboxRow).where(OutboxRow.dedup_key=='restart:'+v['run']))==0
print('PostgreSQL17 persisted TEST restart PASS')
'''
 result=subprocess.run([sys.executable,'-B','-c',script],env=dict(os.environ,RESOLV_RESTART_FIXTURE=json.dumps(values)),capture_output=True,text=True,timeout=90)
 report={'status':'PASS'if result.returncode==0 else'FAIL','project_ref':PROJECT,'tenant':tenant,'run_id':run_id,'real_process_restart':True,'steps':'deterministic boundary double; scope/DB/outbox real','duration_seconds':round(time.monotonic()-started,3),'exit_code':result.returncode}
 if result.returncode:report['diagnostic']=result.stderr[-1200:]
 (EVIDENCE/'persisted-test-restart.json').write_text(json.dumps(report,indent=2)+'\n')
 print('Persisted TEST restart',report['status'])
 raise SystemExit(result.returncode)


if __name__=='__main__':main()
