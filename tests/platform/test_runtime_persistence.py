import uuid
from datetime import datetime,timedelta
import pytest
from sqlalchemy import event,select,func
from db.session import init_db,SessionLocal
from db.models import CaseRow,SessionRow,PlatformConversationRow,MessageRow,WorkflowRunRow,OperatorCaseRow
from memory.service import MemoryService
from controlplane.keys import ensure_tenant
from controlplane.tenant_context import use_tenant
from controlplane.inbox_projection import load_page_related
from gateway.routers.desk import _case_view


def fixture():
    init_db();tenant='perf_'+uuid.uuid4().hex[:12];ensure_tenant(tenant);mem=MemoryService()
    with use_tenant(tenant):
        session=mem.create_session('synthetic-customer',tenant)
        case=mem.create_case(session.session_id,'synthetic-customer',tenant)
    return tenant,mem,session,case


def test_batched_projection_matches_existing_view_and_bounds_query_growth():
    tenant,mem,session,case=fixture()
    with use_tenant(tenant):
        for _ in range(10):mem.create_case(session.session_id,session.customer_id,tenant)
        with SessionLocal()as seed:
            now=datetime.utcnow()
            seed.add_all([
                MessageRow(session_id=session.session_id,case_id=case.case_id,role='user',content='earlier synthetic message'),
                MessageRow(session_id=session.session_id,case_id=case.case_id,role='assistant',content='latest synthetic message'),
                OperatorCaseRow(id=case.case_id,tenant_id=tenant,human_owned=True,assigned_to='synthetic-operator'),
                WorkflowRunRow(id=uuid.uuid4().hex,tenant_id=tenant,case_id=case.case_id,workflow_name='synthetic',status='pending',created_at=now-timedelta(seconds=1),input_json={'slots':{'amount':10}}),
                WorkflowRunRow(id=uuid.uuid4().hex,tenant_id=tenant,case_id=case.case_id,workflow_name='synthetic',status='waiting_approval',created_at=now,input_json={'slots':{'amount':55}}),
            ]);seed.commit()
        with SessionLocal()as db:
            rows=db.scalars(select(CaseRow).where(CaseRow.tenant_id==tenant)).all()
            legacy=[_case_view(db,row)for row in rows]
            statements=[]
            def count(conn,cursor,statement,params,context,many):statements.append(statement)
            bind=db.get_bind();event.listen(bind,'before_cursor_execute',count)
            try:
                related=load_page_related(db,tenant,rows)
                batched=[_case_view(db,row,related=related)for row in rows]
            finally:event.remove(bind,'before_cursor_execute',count)
            assert batched==legacy
            projected=next(r for r in batched if r['id']==case.case_id)
            assert projected['preview']=='latest synthetic message'
            assert projected['status']=='human_owned'
            assert projected['amountInr']==55
            assert projected['assignee']=='synthetic-operator'
            assert len(statements)==3
            assert len(rows)==11
            with pytest.raises(ValueError,match='tenant mismatch'):load_page_related(db,'another-tenant',rows)


def test_session_link_and_session_metadata_rollback_together():
    tenant,mem,session,case=fixture()
    with use_tenant(tenant),SessionLocal()as db:
        before=db.get(SessionRow,session.session_id).updated_at
    engine=SessionLocal.kw['bind']
    def fail_link(conn,cursor,statement,parameters,context,many):
        if statement.lstrip().upper().startswith('INSERT INTO PLATFORM_CONVERSATIONS'):raise RuntimeError('synthetic link failure')
    event.listen(engine,'before_cursor_execute',fail_link)
    try:
        with use_tenant(tenant),pytest.raises(RuntimeError,match='synthetic link failure'):mem._bind_session_to_case(session,case)
    finally:event.remove(engine,'before_cursor_execute',fail_link)
    with use_tenant(tenant),SessionLocal()as db:
        assert db.get(SessionRow,session.session_id).updated_at==before
        assert db.scalar(select(func.count()).select_from(PlatformConversationRow).where(PlatformConversationRow.session_id==session.session_id))==0
        assert db.get(CaseRow,case.case_id) # intentional durable case-creation checkpoint
