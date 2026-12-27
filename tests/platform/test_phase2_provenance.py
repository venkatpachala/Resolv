import os
import subprocess
import sys
import uuid
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from db.session import SessionLocal,init_db
from db.models import SessionRow, CaseRow, MessageRow
from controlplane.provenance import test_conversation as conversation_scope, provenance_scope, current
from controlplane.mode import force_tools_mode, reset_tools_mode, current_tools_mode


def test_unset_origin_is_legacy_not_live_and_test_override_fails_closed():
    init_db()
    assert current()=='LEGACY'
    identity=uuid.uuid4().hex
    with SessionLocal() as db:
        db.add(SessionRow(session_id=identity,tenant_id='synthetic',customer_id=identity))
        db.commit()
    with SessionLocal() as db:
        assert db.get(SessionRow,identity).provenance=='LEGACY'
    token=force_tools_mode('live')
    try:
        with conversation_scope():
            assert current_tools_mode()=='mock'
    finally:
        reset_tools_mode(token)


def test_provenance_immutable_in_database_and_parent_tenant_checked():
    init_db()
    identity=uuid.uuid4().hex
    with conversation_scope(),SessionLocal() as db:
        db.add(SessionRow(session_id=identity,tenant_id='tenant-a',customer_id=identity))
        db.commit()
    with SessionLocal() as db:
        with pytest.raises(DBAPIError):
            db.execute(text("UPDATE sessions SET provenance='LIVE' WHERE session_id=:id"),{'id':identity})
            db.commit()
        db.rollback()
        db.add(CaseRow(case_id=uuid.uuid4().hex,session_id=identity,tenant_id='tenant-b',customer_id=identity))
        with pytest.raises(ValueError,match='Cross-tenant'):
            db.commit()
        db.rollback()


def test_persisted_test_workflow_resume_after_process_restart(tmp_path):
    database=tmp_path/'restart.db'
    env=dict(os.environ,DATABASE_URL='sqlite:///'+str(database),TOOLS_MODE='live',LIVE_REFUNDS_ENABLED='0')
    create='''
from db.session import init_db,SessionLocal
from db.models import SessionRow,CaseRow,WorkflowRunRow
from controlplane.provenance import test_conversation as conversation_scope
init_db()
with conversation_scope(),SessionLocal() as db:
 db.add(SessionRow(session_id='s',tenant_id='t',customer_id='c'));db.flush()
 db.add(CaseRow(case_id='c',session_id='s',tenant_id='t',customer_id='c'));db.flush()
 db.add(WorkflowRunRow(id='w',tenant_id='t',case_id='c',workflow_name='refund',input_json={'tools_mode':'live'}));db.commit()
'''
    resume='''
from db.session import SessionLocal
from db.models import WorkflowRunRow,InteractionRow,OutboxRow
from workflows.engine import WorkflowEngine
from workflows.context import WorkflowContext
from controlplane.mode import current_tools_mode
from controlplane.provenance import current
from controlplane.outbox import enqueue
engine=WorkflowEngine()
def step(*args):
 assert current()=='TEST' and current_tools_mode()=='mock'
 with SessionLocal() as db:
  db.add(InteractionRow(interaction_id='i',conversation_id='s',tenant_id='t',customer_id='c',case_id='c'))
  enqueue(db,tenant_id='t',key='notify',kind='email',payload={'run_id':'w','to':'never@example.test'})
  db.commit()
 return 'safe'
engine._walk_steps=step
assert engine._walk('w',WorkflowContext(tenant_id='t',case_id='c',customer_id='c',tools_mode='live'),None)=='safe'
with SessionLocal() as db:
 assert db.get(InteractionRow,'i').provenance=='TEST'
 assert db.query(OutboxRow).count()==0
print('persisted TEST resume PASS')
'''
    for script in (create,resume):
        result=subprocess.run([sys.executable,'-B','-c',script],env=env,capture_output=True,text=True)
        assert result.returncode==0,result.stderr


def test_test_key_session_cannot_be_reused_as_live_customer():
    from fastapi.testclient import TestClient
    from gateway.main import app
    from controlplane.keys import ensure_tenant, issue_key
    from db.models import CustomerSessionRow
    tenant='testcap_'+uuid.uuid4().hex[:8]
    init_db();ensure_tenant(tenant)
    _,key=issue_key(tenant,role='widget',mode='test')
    with TestClient(app) as client:
        result=client.post('/v1/sessions',headers={'Authorization':'Bearer '+key},json={'customer_ref':'synthetic'})
        assert result.status_code==200
        with SessionLocal() as db:
            assert db.get(CustomerSessionRow,result.json()['session_id']).provenance=='TEST'
        assert client.post('/chat',json={'message':'hello'}).status_code==403


def test_direct_mailer_rejects_test_scope_without_calling_transport():
    from tools.gmail.send import GmailSendEmail
    from tools.base.context import ToolContext
    tool=GmailSendEmail()
    tool.client.post=lambda *args,**kwargs: pytest.fail('TEST mail must never reach transport')
    with conversation_scope(), pytest.raises(ValueError,match='not permitted'):
        tool._run({'to':['never@example.test'],'subject':'Synthetic','body':'Synthetic'},ToolContext(request_id='test',tenant_id='test'))


def test_direct_smtp_rejects_test_and_unknown_origin(monkeypatch):
    from controlplane.mail import send_email
    monkeypatch.setattr('smtplib.SMTP',lambda *args,**kwargs: pytest.fail('Unqualified SMTP transport called'))
    with pytest.raises(ValueError,match='LIVE provenance'):
        send_email(to='never@example.test',subject='Synthetic')
    with conversation_scope(),pytest.raises(ValueError,match='LIVE provenance'):
        send_email(to='never@example.test',subject='Synthetic')
