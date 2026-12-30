"""Run only against disposable d2c_test. Uses restricted-role API concurrency, no models."""
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url


def widget_routes(app, tenant):
    """The shop-page widget's routes, as the restricted role sees them. Fake model, no network."""
    from fastapi.testclient import TestClient
    from evaluation.shopper_fixture import deterministic_models
    widget = {'X-Resolv-Widget': '1'}
    with deterministic_models():
        shopper, stranger = TestClient(app), TestClient(app)
        assert shopper.get('/widget.js?tenant=' + tenant).status_code == 200
        assert shopper.get('/w/' + tenant).status_code == 200
        assert shopper.get('/w/' + tenant + '/config').json()['state'] == 'not_active'
        assert shopper.get('/w/no-such-brand').status_code == 404
        for client in (shopper, stranger):
            assert client.post(f'/w/{tenant}/session', json={'customer_ref': 'widget'}, headers=widget).status_code == 200
        assert shopper.get('/v1/customer/session').json()['tenant_id'] == tenant
        asked = shopper.post('/v1/chat', json={'message': 'Talk to a person'}, headers=widget)
        assert asked.status_code == 200 and asked.json()['disposition'] == 'handoff', asked.text
        history = f"/v1/customer/cases/{asked.json()['case_id']}/messages"
        assert len(shopper.get(history).json()['items']) == 2
        assert stranger.get(history).status_code == 404
    print('Restricted-role widget routes PASS: page, settings, session, handoff and shopper isolation')


def main():
    url = make_url(os.environ['POSTGRES_TEST_ADMIN_URL'])
    if url.database != 'd2c_test':
        raise RuntimeError('Only dedicated d2c_test is accepted')
    os.environ.update(DATABASE_URL=str(url.render_as_string(hide_password=False)), TOOLS_MODE='mock',
        LIVE_REFUNDS_ENABLED='0', KNOWLEDGE_EMBEDDINGS='none', OPENAI_API_KEY='unconfigured', PINECONE_API_KEY='',
        OPS_SESSION_SECRET='dedicated-phase2-synthetic-secret-32-characters', LLM_PROVIDER='openai', SUPERVISOR_MODEL='gpt-4o-mini', PLANNER_MODEL='gpt-4o-mini')
    from evaluation.check_postgres import main as rls
    rls()
    from db.session import SessionLocal, build_database_engine
    from db.models import CaseRow, MessageRow, DailyUsageRow, EvidenceFileRow, HumanTaskRow, PlatformEventRow, IntakeRequestRow, ChatReceiptRow, OutboxRow
    from controlplane.tenant_context import use_tenant
    from controlplane.provenance import provenance_scope
    from controlplane.keys import ensure_tenant, issue_key
    from identity.session import create_customer_session
    from memory.service import MemoryService
    from fastapi.testclient import TestClient
    from gateway.main import app
    from unittest.mock import patch
    from sqlalchemy.exc import DBAPIError
    with patch.dict(os.environ, {'DB_STATEMENT_TIMEOUT_MS': '30', 'DB_POOL_SIZE': '1', 'DB_MAX_OVERFLOW': '0'}):
        deadline_engine = build_database_engine(url.set(username='d2c_test_app', password='integration-test-only').render_as_string(hide_password=False))
    try:
        with deadline_engine.connect() as connection:
            assert connection.execute(text('SHOW statement_timeout')).scalar_one() == '30ms'
            try:
                connection.execute(text('SELECT pg_sleep(0.2)'))
            except DBAPIError as exc:
                assert exc.orig.pgcode == '57014'
            else:
                raise AssertionError('Configured statement deadline did not cancel SQL')
        with deadline_engine.connect() as connection:
            assert connection.execute(text('SHOW statement_timeout')).scalar_one() == '30ms'
            assert connection.execute(text('SELECT 1')).scalar_one() == 1
    finally:
        deadline_engine.dispose()
    print('Restricted-role statement deadline PASS: SQLSTATE 57014, rollback and pooled reuse')
    app_engine = create_engine(url.set(username='d2c_test_app', password='integration-test-only'), pool_size=12, max_overflow=0)
    SessionLocal.configure(bind=app_engine)
    tenant = 'pg_' + uuid.uuid4().hex[:12]
    with use_tenant(tenant), provenance_scope('LIVE'):
        ensure_tenant(tenant)
        _, key = issue_key(tenant, role='supervisor', mode='test')
    merchant = {'Authorization': 'Bearer '+key}
    shop = 'pg_shop_' + uuid.uuid4().hex[:12]  # its own tenant: a live chat spends daily quota
    with use_tenant(shop), provenance_scope('LIVE'):
        ensure_tenant(shop)
    widget_routes(app, shop)
    def fixture():
        with use_tenant(tenant), provenance_scope('LIVE'):
            auth = create_customer_session(tenant, uuid.uuid4().hex)
            memory = MemoryService()
            session = memory.create_session(tenant_id=tenant, customer_id=auth.customer_ref)
            case = memory.create_case(tenant_id=tenant, customer_id=auth.customer_ref, session_id=session.session_id)
            return {'Authorization':'Session '+auth.id}, case.case_id
    def parallel(fn):
        barrier = Barrier(2)
        def synchronized(i):
            barrier.wait(timeout=20)
            return fn(i)
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(synchronized, range(2)))
    def post(path, headers, body):
        # No TestClient lifespan: schema was migrated by the admin role, endpoints
        # exclusively use the restricted SessionLocal factory configured above.
        return TestClient(app).post(path, headers=headers, json=body)
    customer, cid = fixture()
    replies = parallel(lambda _: post(f'/v1/customer/cases/{cid}/handoff', customer, {'email':'same@example.test'}))
    assert [r.status_code for r in replies] == [200,200]
    assert replies[0].json()['id'] == replies[1].json()['id']
    customer2, cid2 = fixture()
    conflicting = parallel(lambda i: post(f'/v1/customer/cases/{cid2}/handoff', customer2, {'email':f'person{i}@example.test'}))
    assert sorted(r.status_code for r in conflicting) == [200,409]
    with use_tenant(tenant), SessionLocal() as db:
        assert db.get(CaseRow,cid).tool_results_summary['handoff']['id']==replies[0].json()['id']
        assert db.get(CaseRow,cid2).tool_results_summary['handoff']['email'] in {'person0@example.test','person1@example.test'}
        for case_id in (cid,cid2):
            assert len(db.execute(select(PlatformEventRow).where(PlatformEventRow.case_id==case_id,PlatformEventRow.event_type=='customer.handoff')).scalars().all())==1
    headers = {**merchant,'Idempotency-Key':'same-reply'}
    sent = parallel(lambda _: post(f'/v1/desk/cases/{cid}/reply', headers, {'body':'Saved once'}))
    assert all(r.status_code==200 for r in sent)
    assert post(f'/v1/desk/cases/{cid}/reply', headers, {'body':'different'}).status_code==409
    with use_tenant(tenant), SessionLocal() as db:
        assert len(db.execute(select(MessageRow).where(MessageRow.case_id==cid, MessageRow.role=='operator')).scalars().all())==1
        assert len(db.execute(select(ChatReceiptRow).where(ChatReceiptRow.tenant_id==tenant,ChatReceiptRow.session_id==cid)).scalars().all())==1
        message_id = sent[0].json()['message_id']
        jobs = db.execute(select(OutboxRow).where(OutboxRow.dedup_key=='operator-reply:'+str(message_id))).scalars().all()
        assert len(jobs)==1 and jobs[0].status=='pending' and jobs[0].provenance=='LIVE'
        assert jobs[0].payload_json['case_id']==cid
    # Force failure after message, receipt and outbox insertion, before commit.
    # A retry must persist the whole operation once, never partial notification work.
    from controlplane.outbox import enqueue
    def fail_after_enqueue(*args, **kwargs):
        enqueue(*args, **kwargs)
        raise RuntimeError('synthetic pre-commit failure')
    retry_headers = {**merchant, 'Idempotency-Key':'rollback-reply'}
    with patch('controlplane.outbox.enqueue', fail_after_enqueue):
        response=TestClient(app,raise_server_exceptions=False).post(f'/v1/desk/cases/{cid}/reply',headers=retry_headers,json={'body':'Atomic retry'})
        assert response.status_code==500
    with use_tenant(tenant), SessionLocal() as db:
        assert len(db.execute(select(MessageRow).where(MessageRow.case_id==cid,MessageRow.role=='operator')).scalars().all())==1
        assert len(db.execute(select(ChatReceiptRow).where(ChatReceiptRow.tenant_id==tenant,ChatReceiptRow.session_id==cid)).scalars().all())==1
        assert len(db.execute(select(OutboxRow).where(OutboxRow.tenant_id==tenant,OutboxRow.kind=='email')).scalars().all())==1
    retried=post(f'/v1/desk/cases/{cid}/reply',retry_headers,{'body':'Atomic retry'})
    assert retried.status_code==200 and retried.json()['email_status']=='queued'
    with use_tenant(tenant), SessionLocal() as db:
        assert len(db.execute(select(MessageRow).where(MessageRow.case_id==cid,MessageRow.role=='operator')).scalars().all())==2
        assert len(db.execute(select(ChatReceiptRow).where(ChatReceiptRow.tenant_id==tenant,ChatReceiptRow.session_id==cid)).scalars().all())==2
        assert len(db.execute(select(OutboxRow).where(OutboxRow.tenant_id==tenant,OutboxRow.kind=='email')).scalars().all())==2
    print('Reply/outbox atomicity PASS: injected rollback leaves no partial rows; retry queues once, never delivers')
    requests = parallel(lambda _: post('/v1/desk/order-check-requests', merchant, None))
    assert all(r.status_code==200 for r in requests) and requests[0].json()['id']==requests[1].json()['id']
    with use_tenant(tenant), SessionLocal() as db:
        assert len(db.execute(select(IntakeRequestRow).where(IntakeRequestRow.tenant_id==tenant,IntakeRequestRow.kind=='order_checks_pending')).scalars().all())==1
    from controlplane.quota import consume_chat, _day
    os.environ['DAILY_REQUEST_CAP']='2'
    with use_tenant(tenant), SessionLocal() as db:
        db.add(DailyUsageRow(tenant_id=tenant,day=_day(),requests=1))
        db.commit()
    def quota(_):
        with use_tenant(tenant):
            return consume_chat(tenant)
    assert sum(parallel(quota))==1
    with use_tenant(tenant), SessionLocal() as db:
        assert db.execute(select(DailyUsageRow.requests).where(DailyUsageRow.tenant_id==tenant)).scalar_one()==2
        for i in range(4):
            db.add(EvidenceFileRow(id=uuid.uuid4().hex,tenant_id=tenant,case_id=cid2,filename='fixture',media_type='image/png',content=b'fixture'))
        db.commit()
    def photo(_):
        return TestClient(app).post(f'/v1/customer/cases/{cid2}/evidence',headers=customer2,files={'file':('fixture.png',b'\x89PNG\r\n\x1a\nfixture','image/png')})
    assert sorted(r.status_code for r in parallel(photo))==[200,400]
    with use_tenant(tenant), SessionLocal() as db:
        assert len(db.execute(select(EvidenceFileRow).where(EvidenceFileRow.case_id==cid2)).scalars().all())==5
        task_id=uuid.uuid4().hex
        db.add(HumanTaskRow(id=task_id,tenant_id=tenant,case_id=cid2,task_type='refund_approval',status='pending',payload_json={}))
        db.commit()
    from workflows.approvals import _decide, ApprovalError
    def decide(i):
        with use_tenant(tenant):
            try:
                _decide(SessionLocal,task_id,status='approved' if i else 'rejected',actor_id='synthetic',note='test')
                return 200
            except ApprovalError as exc:
                return exc.status_code
    assert sorted(parallel(decide))==[200,409]
    with use_tenant(tenant), SessionLocal() as db:
        task=db.get(HumanTaskRow,task_id)
        assert task.status in {'approved','rejected'} and task.decided_by=='synthetic' and task.decided_at is not None
    from controlplane.knowledge import store_text
    from db.models import KnowledgeDocumentRow, KnowledgeVersionRow
    with use_tenant(tenant):
        first=store_text(tenant,'Returns','returns','1. Returns are accepted within thirty days in original packaging.')
    def replacement(i):
        return TestClient(app).put('/v1/knowledge/'+first['document_id']+'/text',headers=merchant,
            json={'title':'Returns','category':'returns','text':f'1. Returns require inspection of package number {i} before processing.','expected_revision':1})
    replaced=parallel(replacement)
    assert sorted(r.status_code for r in replaced)==[200,409]
    with use_tenant(tenant), SessionLocal() as db:
        assert db.get(KnowledgeDocumentRow,first['document_id']).revision==2
        assert len(db.execute(select(KnowledgeVersionRow).where(KnowledgeVersionRow.document_id==first['document_id'])).scalars().all())==2
    with use_tenant(tenant), provenance_scope('LIVE'), SessionLocal() as db:
        source=db.get(CaseRow,cid)
        db.add_all([CaseRow(case_id=uuid.uuid4().hex,tenant_id=tenant,session_id=source.session_id,customer_id=source.customer_id) for _ in range(1000)])
        db.commit()
    with app_engine.connect() as conn:
        conn.execute(text("SELECT set_config('app.tenant_id',:tenant,true)"),{'tenant':tenant})
        # EXPLAIN evidence only; no claim of index effectiveness without measurements.
        plan=conn.execute(text("EXPLAIN SELECT * FROM cases WHERE tenant_id=:tenant ORDER BY created_at DESC,case_id DESC LIMIT 20"),{'tenant':tenant}).scalars().all()
        print('Synthetic inbox EXPLAIN:', '; '.join(plan))
    app_engine.dispose()
    print('PostgreSQL Phase2 PASS: restricted-role handoff/reply/intake/quota/evidence/approval concurrency; SQL row counts verified')


if __name__=='__main__':
    main()
