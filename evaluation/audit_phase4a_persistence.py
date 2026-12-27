"""Read-only durable-state audit of completed synthetic benchmark runs."""
import argparse,json,os
from pathlib import Path


def main():
 p=argparse.ArgumentParser();p.add_argument('--target',choices=['local','staging'],required=True);p.add_argument('--project-ref');a=p.parse_args()
 from evaluation.supabase_stage import PROJECT,environment
 if a.target=='staging':
  if a.project_ref!=PROJECT:p.error('Pinned staging required')
  os.environ.update(environment('resolv_app'))
 else:os.environ.update(APP_ENV='development',DATABASE_URL='postgresql+psycopg2://d2c_test_app:integration-test-only@127.0.0.1:55432/d2c_test',DB_POOL_SIZE='2',DB_MAX_OVERFLOW='0')
 from db.session import SessionLocal,engine
 from db.models import OwnerAccountRow,CaseRow,MessageRow,InteractionRow,OutboxRow,SessionRow
 from controlplane.tenant_context import use_tenant
 from sqlalchemy import select,func
 E=Path('docs/backend-release/evidence/phase4a');out=[]
 for p in sorted(E.glob('*/benchmark.json')):
  r=json.loads(p.read_text())
  if r.get('target')!=a.target or r.get('status')!='PASS':continue
  with SessionLocal()as db:tenant=db.scalar(select(OwnerAccountRow.tenant_id).where(OwnerAccountRow.email==r['run_id']+'@example.invalid'))
  assert tenant,'Missing synthetic benchmark account'
  expected=sum(s['status']=='PASS'and s['operation']in {'new_conversation','existing_conversation','policy_question','multi_turn_followup','merchant_test','concurrent_policy'}for s in r['samples'])
  with use_tenant(tenant),SessionLocal()as db:
   cases=dict(db.execute(select(CaseRow.provenance,func.count()).where(CaseRow.tenant_id==tenant).group_by(CaseRow.provenance)).all())
   messages=db.scalar(select(func.count()).select_from(MessageRow).join(SessionRow,SessionRow.session_id==MessageRow.session_id).where(SessionRow.tenant_id==tenant))
   interactions=db.scalar(select(func.count()).select_from(InteractionRow).where(InteractionRow.tenant_id==tenant))
   test_jobs=db.scalar(select(func.count()).select_from(OutboxRow).where(OutboxRow.tenant_id==tenant,OutboxRow.provenance=='TEST'))
   assert messages>=2*expected,(p.parent.name,'durable messages missing')
   assert interactions>=expected,(p.parent.name,'durable interactions missing')
   assert test_jobs==0,'TEST notification side effect'
   out.append({'run':p.parent.name,'expected_normal_turns':expected,'stored_messages':messages,'stored_interactions':interactions,'case_provenance_counts':cases,'test_outbox_jobs':test_jobs,'status':'PASS'})
 (E/('persistence-audit-'+a.target+'.json')).write_text(json.dumps({'target':a.target,'status':'PASS','checks':out,'scope':'Actual restricted-role persisted row counts; no runtime data/credential values recorded'},indent=2)+'\n');engine.dispose();print(a.target,'durable benchmark audit PASS',len(out),'completed runs')


if __name__=='__main__':main()
