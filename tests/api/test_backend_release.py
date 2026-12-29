import uuid
from datetime import datetime, timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, create_engine, text
from db.session import init_db, SessionLocal
from db.models import CaseRow, InteractionRow, DailyUsageRow, OutboxRow, ChatReceiptRow, KnowledgeContentRow
from gateway.main import app
from controlplane.keys import ensure_tenant, issue_key
from identity.session import create_customer_session
from memory.service import MemoryService


@pytest.fixture
def brand():
    init_db()
    tenant = 'release_' + uuid.uuid4().hex[:10]
    ensure_tenant(tenant, 'Release Brand')
    _, secret = issue_key(tenant, role='supervisor', mode='test')
    return tenant, {'Authorization': 'Bearer ' + secret}


def case_for(tenant):
    auth = create_customer_session(tenant, uuid.uuid4().hex)
    memory = MemoryService()
    session = memory.create_session(customer_id=auth.customer_ref, tenant_id=tenant)
    case = memory.create_case(session_id=session.session_id, customer_id=auth.customer_ref, tenant_id=tenant)
    return auth, case


def test_profile_setup_and_safe_config(brand):
    tenant, headers = brand
    with TestClient(app) as c:
        assert c.get('/v1/desk/setup').status_code == 401
        assert c.put('/v1/desk/settings', headers=headers, json={'brand_name': '   '}).status_code == 422
        assert c.put('/v1/desk/settings', headers=headers, json={'brand_name': 'Shop', 'timezone': 'Invalid/Zone'}).status_code == 422
        assert c.put('/v1/desk/settings', headers=headers, json={'brand_name': 'Shop', 'website_url': 'https://shop.example', 'widget_greeting': 'Welcome!', 'support_email': 'help@shop.example'}).status_code == 200
        state = c.get('/v1/desk/setup', headers=headers).json()
        assert state['current_step'] == 'policies'
        public = c.get(f'/w/{tenant}/config').json()
        assert public['greeting'] == 'Welcome!'
        assert public['answer_delivery'] == 'buffered'
        assert not {'api_key', 'tenant_contract', 'password', 'auto_refund_max'} & public.keys()
        assert c.get('/v1/desk/settings', headers=headers).json()['website_url'] == 'https://shop.example'
        assert c.get('/w/missing/config').status_code == 404


def test_handoff_reply_resolution_and_duplicate_safety(brand):
    tenant, headers = brand
    auth, case = case_for(tenant)
    with TestClient(app) as c:
        c.cookies.set('d2c_session', auth.id)
        path = f'/v1/customer/cases/{case.case_id}/handoff'
        assert c.post(path, json={'email': 'bad'}).status_code == 422
        one = c.post(path, json={'email': 'shopper@example.com', 'order_number': '12345'})
        assert one.status_code == 200
        assert one.json()['notification_status'] == 'unavailable'
        assert c.post(path, json={'email': 'shopper@example.com', 'order_number': '12345'}).json() == one.json()
        assert c.post(path, json={'email': 'other@example.com'}).status_code == 409
        with SessionLocal() as db:
            row = db.get(CaseRow, case.case_id)
            assert row.auth_level == 'anonymous' and row.order_id is None
            assert row.tool_results_summary['handoff']['order_number'] == '12345'
        items = c.get('/v1/desk/cases?filter=needs_you', headers=headers).json()['items']
        assert case.case_id in [x['id'] for x in items]
        reply_path = f'/v1/desk/cases/{case.case_id}/reply'
        assert c.post(reply_path, headers=headers, json={'body': '   '}).status_code == 422
        reply_headers = {**headers, 'Idempotency-Key': 'reply-1'}
        sent = c.post(reply_path, headers=reply_headers, json={'body': 'We can help.'})
        assert sent.status_code == 200
        assert c.post(reply_path, headers=reply_headers, json={'body': 'We can help.'}).json() == sent.json()
        assert c.post(reply_path, headers=reply_headers, json={'body': 'different'}).status_code == 409
        messages = c.get(f'/v1/customer/cases/{case.case_id}/messages').json()['items']
        assert sum(m['text'] == 'We can help.' for m in messages) == 1
        action_path = f'/v1/desk/cases/{case.case_id}/action'
        assert c.post(action_path, headers=headers, json={'action': 'resolve'}).status_code == 200
        assert c.post(reply_path, headers=headers, json={'body': 'Late'}).status_code == 409
        assert c.post(action_path, headers=headers, json={'action': 'reopen'}).status_code == 200


def test_tenant_and_role_boundaries(brand):
    tenant, headers = brand
    other = 'foreign_' + uuid.uuid4().hex[:8]
    ensure_tenant(other)
    auth, case = case_for(other)
    _, widget = issue_key(tenant, role='widget', mode='test')
    with TestClient(app) as c:
        assert c.get(f'/v1/desk/cases/{case.case_id}', headers=headers).status_code == 404
        assert c.post(f'/v1/desk/cases/{case.case_id}/reply', headers=headers, json={'body': 'hello'}).status_code == 404
        assert c.get('/v1/desk/setup', headers={'Authorization': 'Bearer ' + widget}).status_code == 403
        local_auth, _ = case_for(tenant)
        c.cookies.set('d2c_session', local_auth.id)
        assert c.post(f'/v1/customer/cases/{case.case_id}/handoff', json={'email': 'x@y.test'}).status_code == 404
        c.cookies.clear()
        assert c.get('/v1/customer/session').status_code == 401
        assert 'error' in c.get('/v1/desk/setup').json()


def test_stable_pagination_and_cursor_scope(brand):
    tenant, headers = brand
    for _ in range(3):
        case_for(tenant)
    with TestClient(app) as c:
        one = c.get('/v1/desk/cases?limit=2', headers=headers).json()
        case_for(tenant)  # New arrival must not duplicate prior page.
        two = c.get('/v1/desk/cases', params={'limit': 2, 'cursor': one['next_cursor']}, headers=headers).json()
        assert not {r['id'] for r in one['items']} & {r['id'] for r in two['items']}
        assert c.get('/v1/desk/cases?cursor=broken', headers=headers).status_code == 422
        assert c.get('/v1/desk/cases', params={'cursor': one['next_cursor'], 'filter': 'resolved'}, headers=headers).status_code == 422


def test_test_provenance_isolation_reset_and_no_delivery(brand, monkeypatch):
    tenant, headers = brand
    from controlplane import turns
    from controlplane.mode import current_tools_mode
    from controlplane.outbox import enqueue
    async def fake(command):
        assert current_tools_mode() == 'mock'
        memory = MemoryService()
        session = memory.create_session(customer_id=command.body['customer_id'], tenant_id=tenant)
        case = memory.create_case(session_id=session.session_id, customer_id=session.customer_id, tenant_id=tenant)
        memory.append_message(session, role='user', content=command.body['message'])
        with SessionLocal() as db:
            db.add(InteractionRow(interaction_id=uuid.uuid4().hex, conversation_id=session.session_id,
                case_id=case.case_id, tenant_id=tenant, customer_id=session.customer_id, citations=['historical source']))
            enqueue(db, tenant_id=tenant, key=uuid.uuid4().hex, kind='email', payload={'to': 'never@example.com'})
            db.commit()
        return {'response': 'Test answer', 'case_id': case.case_id}
    monkeypatch.setattr(turns, '_chat_handler', fake)
    with TestClient(app) as c:
        started = c.post('/v1/desk/test/sessions', headers=headers).json()
        sid = started['session_id']
        path = f'/v1/desk/test/sessions/{sid}/messages'
        for bad in ['', '   ', 'x'*1001]:
            assert c.post(path, headers=headers, json={'message': bad}).status_code == 422
        answer = c.post(path, headers=headers, json={'message': 'x'*1000})
        assert answer.status_code == 200
        cid = answer.json()['case_id']
        assert cid not in [r['id'] for r in c.get('/v1/desk/cases', headers=headers).json()['items']]
        assert c.get('/v1/desk/dashboard', headers=headers).json()['total_live_conversations'] == 0
        evidence = c.get(f'/v1/desk/test/sessions/{sid}/evidence', headers=headers).json()['items']
        assert evidence[0]['projection_status'] == 'historical_unstructured'
        assert c.post(f'/v1/desk/test/sessions/{sid}/reset', headers=headers).status_code == 200
        assert c.post(path, headers=headers, json={'message': 'again'}).status_code == 404
        with SessionLocal() as db:
            assert db.get(CaseRow, cid).provenance == 'TEST'
            assert not db.execute(select(OutboxRow).where(OutboxRow.tenant_id == tenant)).scalars().all()
        live_auth, _ = case_for(tenant)
        c.cookies.set('d2c_session', live_auth.id)
        assert c.get(f'/v1/customer/cases/{cid}/messages').status_code == 404


def test_text_activation_usage_and_order_intake(brand):
    tenant, headers = brand
    with TestClient(app) as c:
        assert c.post('/v1/desk/activation', headers=headers, json={'enabled': True}).status_code == 409
        c.put('/v1/desk/settings', headers=headers, json={'brand_name': 'Shop', 'website_url': 'shop.example', 'support_email': 'help@shop.example'})
        policy = {'title': 'Returns', 'category': 'returns', 'text': '1. Returns are accepted within thirty days when unused and in the original packaging.'}
        assert c.post('/v1/knowledge/text', headers=headers, json={**policy, 'text': ' '}).status_code == 422
        created = c.post('/v1/knowledge/text', headers=headers, json=policy)
        assert created.status_code == 200
        from rag.managed import TenantRetriever
        assert TenantRetriever().retrieve('returns unused packaging', metadata_filter={'tenant_id': tenant})
        assert c.post('/v1/desk/activation', headers=headers, json={'enabled': True}).status_code == 409
        from controlplane.knowledge import knowledge_signature
        from controlplane.provenance import test_conversation
        with test_conversation(), SessionLocal() as db:
            db.add(InteractionRow(interaction_id=uuid.uuid4().hex, conversation_id=uuid.uuid4().hex,
                tenant_id=tenant, customer_id='test-setup', response='deterministic Test answer',
                metadata_json={'merchant_test_knowledge_signature': knowledge_signature(db, tenant)}))
            db.commit()
        assert c.put('/v1/desk/setup', headers=headers, json={'accept_test': True, 'skip_installation': True}).json()['completed']
        assert c.post('/v1/desk/activation', headers=headers, json={'enabled': True}).json()['financial_actions_enabled'] is False
        one = c.post('/v1/desk/order-check-requests', headers=headers).json()
        assert one['enabled'] is False
        assert c.post('/v1/desk/order-check-requests', headers=headers).json()['id'] == one['id']
        from controlplane.quota import _day, daily_request_cap
        with SessionLocal() as db:
            db.add(DailyUsageRow(tenant_id=tenant, day=_day(), requests=daily_request_cap()))
            db.commit()
        dashboard = c.get('/v1/desk/dashboard', headers=headers).json()
        assert dashboard['warning_state'] == 'limit_reached' and dashboard['remaining'] == 0


def test_provenance_migration_upgrade_is_replay_safe():
    from db.migrations_v2 import migrate_provenance
    engine = create_engine('sqlite:///:memory:')
    tables = ('customer_sessions','sessions','cases','messages','interactions','workflow_runs','delivery_outbox')
    with engine.begin() as conn:
        for table in tables:
            conn.execute(text(f'CREATE TABLE {table} (id VARCHAR(64) PRIMARY KEY)'))
            conn.execute(text(f"INSERT INTO {table} (id) VALUES ('existing')"))
        migrate_provenance(conn)
        migrate_provenance(conn)
        for table in tables:
            assert conn.execute(text(f'SELECT provenance FROM {table}')).scalar_one() == 'LEGACY'
    engine.dispose()


@pytest.mark.parametrize('method,path,payload', [
    ('get', '/v1/desk/dashboard', None),
    ('get', '/v1/desk/setup', None),
    ('post', '/v1/desk/test/sessions', None),
    ('get', '/v1/desk/test/sessions/missing/evidence', None),
    ('post', '/v1/desk/test/sessions/missing/reset', None),
    ('post', '/v1/desk/test/sessions/missing/messages', {'message': 'hello'}),
    ('post', '/v1/knowledge/text', {'title': 'Returns', 'category': 'returns', 'text': 'A policy sentence.'}),
    ('get', '/v1/knowledge/capabilities', None),
    ('post', '/v1/desk/activation', {'enabled': True}),
    ('post', '/v1/desk/order-check-requests', None),
    ('get', '/v1/desk/order-check-requests', None),
])
def test_new_merchant_routes_require_staff(brand, method, path, payload):
    tenant, _ = brand
    _, widget = issue_key(tenant, role='widget', mode='test')
    with TestClient(app) as c:
        kwargs = {'json': payload} if payload is not None else {}
        assert c.request(method, path, **kwargs).status_code == 401
        assert c.request(method, path, headers={'Authorization': 'Bearer '+widget}, **kwargs).status_code == 403


def test_customer_input_limit_and_expiry(brand):
    tenant, _ = brand
    auth, _ = case_for(tenant)
    with TestClient(app) as c:
        c.cookies.set('d2c_session', auth.id)
        assert c.get('/v1/customer/session').status_code == 200
        for value in ['', ' ', 'x'*1001]:
            assert c.post('/v1/chat', json={'message': value}).status_code == 422
        with SessionLocal() as db:
            from db.models import CustomerSessionRow
            db.get(CustomerSessionRow, auth.id).expires_at = datetime.utcnow() - timedelta(seconds=1)
            db.commit()
        assert c.get('/v1/customer/session').status_code == 401


def test_queued_reply_is_not_reported_delivered(brand):
    tenant, headers = brand
    auth, case = case_for(tenant)
    with TestClient(app) as c:
        c.put('/v1/desk/settings', headers=headers, json={'brand_name': 'Shop', 'support_email': 'merchant@example.com'})
        c.cookies.set('d2c_session', auth.id)
        handoff = c.post(f'/v1/customer/cases/{case.case_id}/handoff', json={'email': 'customer@example.com'})
        assert handoff.json()['notification_status'] == 'queued'
        reply = c.post(f'/v1/desk/cases/{case.case_id}/reply', headers={**headers, 'Idempotency-Key': 'email1'}, json={'body': 'Hello'})
        assert reply.json()['email_status'] == 'queued'
        detail = c.get(f'/v1/desk/cases/{case.case_id}', headers=headers).json()
        assert len(detail['deliveries']) == 2
        assert all(d['status'] == 'queued' for d in detail['deliveries'])
        with SessionLocal() as db:
            jobs = db.execute(select(OutboxRow).where(OutboxRow.tenant_id == tenant)).scalars().all()
            assert len(jobs) == 2 and all(j.status == 'pending' for j in jobs)


def test_structured_evidence_never_crosses_tenant(brand):
    tenant, headers = brand
    _, case = case_for(tenant)
    from controlplane.knowledge import store_text
    document = store_text(tenant, 'Refunds', 'refunds', '1. Refunds are processed within seven business days after approval.')
    with SessionLocal() as db:
        chunk = db.get(KnowledgeContentRow, document['id']).chunks_json[0]
        db.add(InteractionRow(interaction_id=uuid.uuid4().hex, conversation_id=case.session_id,
            case_id=case.case_id, tenant_id=tenant, customer_id=case.customer_id,
            metadata_json={'retrieval_evidence': [chunk]}, citations=['Refunds']))
        db.commit()
    with TestClient(app) as c:
        detail = c.get(f'/v1/desk/cases/{case.case_id}', headers=headers).json()
        assert detail['evidence'][0]['chunks'][0]['snapshot_id'] == document['id']
        assert detail['evidence'][0]['chunks'][0]['excerpt'].startswith('1.')


def test_test_workflow_and_message_provenance_survives_new_session(brand):
    tenant, _ = brand
    from controlplane.provenance import test_conversation
    from db.models import WorkflowRunRow, MessageRow, SessionRow
    with test_conversation():
        auth, case = case_for(tenant)
        with SessionLocal() as db:
            db.add(WorkflowRunRow(id='test-'+uuid.uuid4().hex, tenant_id=tenant, case_id=case.case_id, workflow_name='refund'))
            db.add(MessageRow(session_id=case.session_id, case_id=case.case_id, role='user', content='test'))
            db.commit()
    with SessionLocal() as db:
        assert db.get(SessionRow, case.session_id).provenance == 'TEST'
        assert db.get(CaseRow, case.case_id).provenance == 'TEST'
        assert db.execute(select(WorkflowRunRow).where(WorkflowRunRow.case_id == case.case_id)).scalar_one().provenance == 'TEST'
        assert db.execute(select(MessageRow).where(MessageRow.case_id == case.case_id)).scalar_one().provenance == 'TEST'
