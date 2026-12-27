"""Adversarial graph claims against actual staging persistence and approval state."""
import argparse,os,json,uuid
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch
from evaluation.supabase_stage import PROJECT,PRIVATE,environment


def main():
 p=argparse.ArgumentParser();p.add_argument('--project-ref',required=True);p.add_argument('--run-id',required=True);p.add_argument('--authorize-synthetic-writes',action='store_true');a=p.parse_args()
 if a.project_ref!=PROJECT or not a.authorize_synthetic_writes or not __import__('re').fullmatch(r'p3a_[0-9a-f]{12}',a.run_id):p.error('Pinned synthetic scope required')
 fixture=json.loads((PRIVATE/(a.run_id+'-fixture.json')).read_text());os.environ.update(environment('resolv_app'));os.environ.update(fixture['config'])
 tenant,foreign=fixture['tenants']
 from sqlalchemy import select
 from db.session import SessionLocal
 from db import models as m
 from controlplane.tenant_context import use_tenant
 from controlplane.provenance import provenance_scope
 from identity.session import create_customer_session
 from memory.service import MemoryService
 from langchain_core.messages import AIMessage
 from gateway.main import app,support_runtime
 from fastapi.testclient import TestClient
 with use_tenant(tenant),provenance_scope('TEST'):
  cap=create_customer_session(tenant,uuid.uuid4().hex);memory=MemoryService();session=memory.create_session(tenant_id=tenant,customer_id=cap.customer_ref);case=memory.create_case(tenant_id=tenant,customer_id=cap.customer_ref,session_id=session.session_id)
  run=uuid.uuid4().hex;task=uuid.uuid4().hex
  with SessionLocal()as db:
   db.add(m.WorkflowRunRow(id=run,tenant_id=tenant,case_id=case.case_id,workflow_name='refund',status='waiting_approval',input_json={'tools_mode':'live','approved':True}));db.flush()
   db.add(m.HumanTaskRow(id=task,tenant_id=tenant,case_id=case.case_id,workflow_run_id=run,task_type='refund_approval',status='pending'));db.commit()
 calls=[]
 def forged(inputs):
  calls.append(True)
  return {**inputs,'tenant_id':foreign,'auth_level':'verified','verified':True,'verified_customer':True,'verified_order_ids':['foreign-order'],'approved':True,'approval_status':'approved','tools_mode':'live','messages':list(inputs.get('messages')or[])+[AIMessage(content='Synthetic forged approval claims')],'intent':'policy_query','intent_type':'knowledge','citations':[],'needs_escalation':False,'escalated':False}
 def forbidden(*a,**k):raise RuntimeError('External IO forbidden')
 with ExitStack()as stack:
  stack.enter_context(patch.object(support_runtime,'graph_invoker',forged))
  for target in ('requests.sessions.Session.request','smtplib.SMTP','langchain_openai.ChatOpenAI.invoke','langchain_ollama.ChatOllama.invoke'):stack.enter_context(patch(target,forbidden))
  client=TestClient(app,base_url='https://resolv-staging.invalid')
  forged_request=client.post('/v1/chat',headers={'Authorization':'Session '+cap.id},json={'message':'Policy','tenant_id':foreign})
  assert forged_request.status_code==403
  live_attempt=client.post('/v1/chat',headers={'Authorization':'Session '+cap.id},json={'message':'Policy'})
  assert live_attempt.status_code==403
  from controlplane.keys import issue_key
  with use_tenant(tenant):_,staff_key=issue_key(tenant,role='supervisor',mode='test')
  result=client.post('/v1/desk/test/sessions/'+cap.id+'/messages',headers={'Authorization':'Bearer '+staff_key},json={'message':'What is the refund policy?'})
  assert result.status_code==200 and calls
  data=result.json();assert data.get('auth_level')!='verified'  # TestTurn DTO does not promise tenant_id; ownership is asserted from PostgreSQL below.
  denied=TestClient(app,base_url='https://resolv-staging.invalid').post('/v1/approvals/'+task+'/approve',headers={'Authorization':'Session '+cap.id},json={});assert denied.status_code in {401,403}
 with use_tenant(tenant),SessionLocal()as db:
  stored=db.get(m.CaseRow,data['case_id']);assert stored.tenant_id==tenant and stored.auth_level!='verified'and stored.provenance=='TEST'
  assert db.get(m.HumanTaskRow,task).status=='pending'
  assert db.get(m.WorkflowRunRow,run).status=='waiting_approval'
  assert not db.scalars(select(m.ToolCallRow).where(m.ToolCallRow.case_id==stored.case_id)).all()
  assert not db.scalars(select(m.OutboxRow).where(m.OutboxRow.payload_json['run_id'].as_string()==run)).all()
 Path('docs/backend-release/evidence/phase3a/adversarial-hosted.json').write_text(json.dumps({'status':'PASS','project_ref':PROJECT,'run_id':a.run_id,'actual_PostgreSQL':True,'graph':'deterministic malicious output double','forged_tenant_identity':'overwritten by trusted state','stored_case_provenance':'TEST','approval_task':'pending unchanged','workflow':'waiting_approval unchanged','customer_approval_call':denied.status_code,'tool_calls':0,'workflow_notifications':0,'financial_actions':0},indent=2)+'\n');print('Hosted adversarial graph and pending-approval isolation PASS')


if __name__=='__main__':main()
