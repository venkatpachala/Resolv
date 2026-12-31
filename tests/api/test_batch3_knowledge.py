"""V3 drafts, explicit publication, retrieval and merchant security boundaries."""
from uuid import uuid4
from itertools import count
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from controlplane import knowledge_review
from controlplane.knowledge import store_text, knowledge_signature
from controlplane.knowledge_versions import VersionConflict, restore
from controlplane.tenant_context import use_tenant
from db.models import KnowledgeDocumentRow, KnowledgeSnapshotRow
from db.session import init_db, SessionLocal
from gateway.main import app
from identity.accounts import signup
from rag.managed import TenantRetriever
from tests.platform.test_launch_integration import pdf

_CLIENTS = count(1)

TEXT = "Returns are accepted within thirty days in the original packaging. Shipping takes five business days."


def merchant():
    init_db()
    email = uuid4().hex + "@example.test"
    tenant = signup(email, "synthetic-password")["tenant_id"]
    address = next(_CLIENTS)
    client = TestClient(app, follow_redirects=False, client=(f"10.77.{address // 256}.{address % 256}", 50000))
    assert client.post('/login', json={'email': email, 'password': 'synthetic-password'}).status_code == 200
    return client, tenant


def post(client, path, **values):
    return client.post(path, data={'_csrf': client.cookies['d2c_csrf'], **values})


def draft(client, text=TEXT):
    response = post(client, '/app/knowledge/import', kind='paste', name='Returns', text=text)
    assert response.status_code == 303, response.text
    return response.headers['location'].rsplit('/', 1)[1]


def test_review_publication_cancel_idempotency_and_retrieval():
    client, tenant = merchant()
    identity = draft(client)
    assert draft(client) == identity
    with use_tenant(tenant):
        value = knowledge_review.review(tenant, identity)
        assert value['text'] == TEXT and value['status'] == 'draft'
        assert not TenantRetriever().retrieve('returns packaging', metadata_filter={'tenant_id': tenant})
        with SessionLocal() as db:
            assert knowledge_signature(db, tenant) is None
        with pytest.raises(ValueError):
            restore(tenant, value['document_id'], identity, 1)
    confirm = f'/app/knowledge/review/{identity}/confirm'
    assert post(client, confirm, expected_revision='1').status_code == 303
    assert post(client, confirm, expected_revision='1').status_code == 303
    assert draft(client) == identity  # Retried source submission does not duplicate a live document.
    with use_tenant(tenant):
        assert TenantRetriever().retrieve('returns packaging', metadata_filter={'tenant_id': tenant})
        current = knowledge_review.policy(tenant, value['document_id'])
        assert current['revision'] == 2 and len(current['versions']) == 1
    other = draft(client, 'Cancellation is available before dispatch. Contact support for help.')
    assert post(client, f'/app/knowledge/review/{other}/cancel').status_code == 303
    assert post(client, f'/app/knowledge/review/{other}/confirm', expected_revision='1').status_code == 409
    with use_tenant(tenant):
        assert knowledge_review.review(tenant, other)['status'] == 'cancelled'


def test_stale_edits_version_restore_delete_undo_and_failed_pdf():
    client, tenant = merchant()
    with use_tenant(tenant):
        original = store_text(tenant, 'Returns', 'returns', TEXT)
    path = '/app/knowledge/policy/' + original['document_id']
    response = post(client, path, expected_revision='1', body='Returns require a receipt and inspection before approval.')
    assert response.status_code == 303
    edit_id = response.headers['location'].rsplit('/', 1)[1]
    with use_tenant(tenant):
        assert knowledge_review.policy(tenant, original['document_id'])['active_version_id'] == original['id']
    assert post(client, f'/app/knowledge/review/{edit_id}/confirm', expected_revision='1').status_code == 303
    assert post(client, path, expected_revision='1', body=TEXT).status_code == 409
    failed = client.post('/app/knowledge/import', data={'_csrf': client.cookies['d2c_csrf'], 'kind':'pdf',
        'document_id':original['document_id'], 'expected_revision':'2'}, files={'file':('broken.pdf', b'%PDF-broken','application/pdf')})
    assert failed.status_code == 422
    with use_tenant(tenant):
        assert knowledge_review.policy(tenant, original['document_id'])['active_version_id'] == edit_id
    assert post(client, path+'/delete', expected_revision='2').status_code == 303
    with use_tenant(tenant):
        assert not TenantRetriever().retrieve('returns receipt', metadata_filter={'tenant_id':tenant})
    deleted_versions = client.get('/v1/knowledge/'+original['document_id']+'/versions').json()['versions']
    assert [v['version_id'] for v in deleted_versions if v['state'] == 'Deleted'] == [edit_id]
    assert post(client, path+'/restore/'+original['id'], expected_revision='2').status_code == 409
    assert post(client, path+'/restore/'+original['id'], expected_revision='3').status_code == 303
    assert post(client, f'/app/knowledge/review/{edit_id}/confirm', expected_revision='1').status_code == 409
    with use_tenant(tenant):
        docs = TenantRetriever().retrieve('returns packaging', metadata_filter={'tenant_id':tenant})
        assert docs and all(d.metadata['knowledge_snapshot'] == original['id'] for d in docs)
        assert all(d.metadata.get('citation') and d.metadata['tenant_id'] == tenant for d in docs)


def test_tenant_security_and_draft_input_boundaries():
    client, tenant = merchant()
    other, _ = merchant()
    identity = draft(client)
    with use_tenant(tenant):
        doc = knowledge_review.review(tenant, identity)['document_id']
    assert other.get('/app/knowledge/review/'+identity).status_code == 404
    assert post(other, f'/app/knowledge/review/{identity}/confirm', expected_revision='1').status_code == 404
    assert other.get('/app/knowledge/policy/'+doc).status_code == 404
    assert TestClient(app, follow_redirects=False).get('/app/knowledge').status_code in {303, 401}
    assert client.post('/app/knowledge/import', data={'kind':'paste','text':TEXT}).status_code == 403
    assert client.post('/app/knowledge/import', data={'kind':'paste','text':TEXT,'_csrf':client.cookies['d2c_csrf']},
                       headers={'Origin':'https://foreign.example'}).status_code == 403
    assert post(client, '/app/knowledge/import', kind='paste', text=' ').status_code == 422
    assert post(client, '/app/knowledge/import', kind='paste', text='x'*100001).status_code == 422
    assert post(client, f'/app/knowledge/review/{identity}/confirm', expected_revision='0').status_code == 409
    assert 'not been evaluated' in client.get('/app/knowledge?view=coverage').text
    assert 'curation is unavailable' in client.get('/app/knowledge?view=unanswered').text


def test_pdf_review_and_synthetic_website_keep_source_provenance(monkeypatch):
    client, tenant = merchant()
    response = client.post('/app/knowledge/import', data={'_csrf':client.cookies['d2c_csrf'],'kind':'pdf'},
                           files={'file':('policy.pdf',pdf(TEXT),'application/pdf')})
    assert response.status_code == 303
    identity = response.headers['location'].rsplit('/',1)[1]
    assert client.get('/app/knowledge/import/'+identity).json()['status'] == 'draft'
    with use_tenant(tenant):
        result = knowledge_review.review(tenant, identity)
        assert result['source_type'] == 'pdf' and 'Returns' in result['text']
    from controlplane import knowledge_fetch
    monkeypatch.setattr(knowledge_fetch, 'fetch', lambda url: ('https://policy.example.test/returns',TEXT+' Website source.'))
    response = post(client, '/app/knowledge/import', kind='link', link='https://policy.example.test/returns')
    assert response.status_code == 303
    identity = response.headers['location'].rsplit('/',1)[1]
    with use_tenant(tenant):
        value = knowledge_review.review(tenant, identity)
        assert value['source_url'] == 'https://policy.example.test/returns'
    assert post(client, f'/app/knowledge/review/{identity}/confirm', expected_revision='1').status_code == 303
    with use_tenant(tenant):
        docs = TenantRetriever().retrieve('website returns', metadata_filter={'tenant_id':tenant})
        assert docs[0].metadata['source_url'] == value['source_url']


def test_two_prepared_edits_cannot_both_publish():
    client, tenant = merchant()
    with use_tenant(tenant):
        original = store_text(tenant, 'Returns', 'returns', TEXT)
        a = store_text(tenant,'Returns','returns','Returns require a receipt.',draft=True,document_id=original['document_id'],expected_revision=1)
        b = store_text(tenant,'Returns','returns','Returns require original packaging.',draft=True,document_id=original['document_id'],expected_revision=1)
        knowledge_review.confirm(tenant,a['id'],1)
        with pytest.raises(VersionConflict):
            knowledge_review.confirm(tenant,b['id'],1)
        assert knowledge_review.policy(tenant,original['document_id'])['active_version_id'] == a['id']


def test_category_inventory_counts_only_published_tenant_sources():
    client, tenant = merchant()
    other, _ = merchant()
    response = post(client, '/app/knowledge/import', kind='paste', name='Shipping', category='shipping', text=TEXT)
    identity = response.headers['location'].rsplit('/',1)[1]
    route = '/v1/desk/knowledge/coverage'
    assert client.get(route).json()['published_sources'] == 0
    assert post(client, f'/app/knowledge/review/{identity}/confirm', expected_revision='1').status_code == 303
    value = client.get(route).json()
    assert value['topics']['shipping'] == 1 and value['semantic_status'] == 'not_evaluated'
    assert other.get(route).json()['published_sources'] == 0
    with use_tenant(tenant):
        doc = knowledge_review.review(tenant, identity)['document_id']
    assert post(client, '/app/knowledge/policy/'+doc+'/delete', expected_revision='2').status_code == 303
    assert client.get(route).json()['published_sources'] == 0


def test_website_provenance_survives_distinct_source_dedup_and_json_contract():
    client, tenant = merchant()
    with use_tenant(tenant):
        one = store_text(tenant,'Source','returns',TEXT,draft=True,source_url='https://one.example.test/returns')
        two = store_text(tenant,'Source','returns',TEXT,draft=True,source_url='https://two.example.test/returns')
        assert one['id'] != two['id']
        assert store_text(tenant,'Source','returns',TEXT,draft=True,source_url='https://one.example.test/returns')['id'] == one['id']
        knowledge_review.confirm(tenant,one['id'],1)
    response = client.get('/v1/knowledge/'+one['document_id']+'/versions')
    assert response.status_code == 200
    assert response.json()['versions'][0]['source_type'] == 'website'


def test_new_knowledge_reads_deny_expired_owner_and_shopper_credentials():
    from datetime import datetime, timedelta
    from db.models import SecuritySessionRow
    from identity.security_sessions import digest
    from controlplane.keys import issue_key
    client, tenant = merchant()
    identity = draft(client)
    with use_tenant(tenant):
        doc = knowledge_review.review(tenant,identity)['document_id']
        _, widget = issue_key(tenant,role='widget',mode='test')
    assert TestClient(app).get('/v1/desk/knowledge/coverage',headers={'Authorization':'Bearer '+widget}).status_code == 403
    with SessionLocal() as db:
        db.get(SecuritySessionRow,digest(client.cookies['d2c_owner'])).expires_at = datetime.utcnow()-timedelta(seconds=1)
        db.commit()
    for path in ['/app/knowledge','/app/knowledge/review/'+identity,'/app/knowledge/import/'+identity,
                 '/app/knowledge/policy/'+doc,'/v1/desk/knowledge/coverage']:
        assert client.get(path).status_code in {303,401}


def test_delete_marker_tracks_last_active_across_multiple_restore_cycles():
    from controlplane.knowledge_versions import deactivate
    client, tenant = merchant()
    with use_tenant(tenant):
        one = store_text(tenant,'Returns','returns',TEXT)
        two = store_text(tenant,'Returns','returns','Returns require receipts.',document_id=one['document_id'],expected_revision=1)
        deactivate(tenant,one['document_id'],2)
        restore(tenant,one['document_id'],one['id'],3)
        value = deactivate(tenant,one['document_id'],4)
        assert [v['version_id'] for v in value['versions'] if v['state']=='Deleted'] == [one['id']]
        restore(tenant,one['document_id'],one['id'],5)
        assert knowledge_review.policy(tenant,one['document_id'])['active_version_id']==one['id']


def test_policy_edit_preserves_published_source_category():
    client,tenant=merchant()
    with use_tenant(tenant):
        first=store_text(tenant,'Shipping','shipping','Shipping requires five days after dispatch.')
    path='/app/knowledge/policy/'+first['document_id']
    response=post(client,path,expected_revision='1',body='Shipping requires six days after dispatch.')
    assert response.status_code==303
    identity=response.headers['location'].rsplit('/',1)[1]
    assert client.get('/v1/desk/knowledge/coverage').json()['topics']['shipping']==1
    with use_tenant(tenant):assert knowledge_review.review(tenant,identity)['status']=='draft'
    assert post(client,'/app/knowledge/review/'+identity+'/confirm',expected_revision='1').status_code==303
    counts=client.get('/v1/desk/knowledge/coverage').json()['topics']
    assert counts['shipping']==1 and counts['other']==0


@pytest.mark.parametrize('text',['返'*60000,'🚚'*100000],ids=['japanese-60000','four-byte-100000'])
def test_multipart_unicode_character_limit_with_native_csrf(text):
    client,tenant=merchant()
    response=client.post('/app/knowledge/import',files={
        '_csrf':(None,client.cookies['d2c_csrf']), 'kind':(None,'paste'),
        'name':(None,'Unicode policy'), 'text':(None,text)},headers={'Origin':'http://testserver'})
    assert response.status_code==303,response.text[:200]
    identity=response.headers['location'].rsplit('/',1)[1]
    with use_tenant(tenant):assert knowledge_review.review(tenant,identity)['text']==text
    assert not client.get('/v1/desk/setup').json()['policies_available']


def test_urlencoded_unicode_edit_limit_with_native_csrf():
    client,tenant=merchant()
    with use_tenant(tenant):first=store_text(tenant,'Returns','returns',TEXT)
    body='🚚'*100000
    response=post(client,'/app/knowledge/policy/'+first['document_id'],expected_revision='1',body=body)
    assert response.status_code==303,response.text[:200]
    identity=response.headers['location'].rsplit('/',1)[1]
    with use_tenant(tenant):assert knowledge_review.review(tenant,identity)['text']==body
    too_long=client.post('/app/knowledge/import',files={'_csrf':(None,client.cookies['d2c_csrf']),
        'kind':(None,'paste'),'text':(None,'返'*100001)})
    assert too_long.status_code==422


def test_login_after_an_expired_form_post_returns_to_a_real_page():
    from datetime import datetime, timedelta
    from urllib.parse import parse_qs, urlsplit
    from db.models import SecuritySessionRow
    from identity.security_sessions import digest
    client, tenant = merchant()
    with use_tenant(tenant):
        doc = store_text(tenant, 'Returns', 'returns', TEXT)['document_id']
    identity = draft(client, TEXT + ' more')
    missing = client.get('/app/knowledge/policy/snap_missing')
    assert missing.status_code == 404 and missing.headers['content-type'].startswith('text/html')
    assert 'Back to Knowledge' in missing.text
    with SessionLocal() as db:
        row = db.get(SecuritySessionRow, digest(client.cookies['d2c_owner']))
        live, row.expires_at = row.expires_at, datetime.utcnow() - timedelta(seconds=1)
        db.commit()
    page, review = '/app/knowledge/policy/' + doc, '/app/knowledge/review/' + identity
    targets = []
    for path, expected in [('/app/knowledge/import', '/app/knowledge/add'), (page + '/delete', page),
                           (page + '/restore/' + doc, page), (review + '/confirm', review), (review + '/cancel', review)]:
        response = post(client, path, expected_revision='1')
        assert response.status_code == 303
        targets.append((parse_qs(urlsplit(response.headers['location']).query)['next'][0], expected))
    with SessionLocal() as db:
        db.get(SecuritySessionRow, digest(client.cookies['d2c_owner'])).expires_at = live
        db.commit()
    for target, expected in targets:
        response = client.get(target)
        assert response.status_code == 303 and response.headers['location'] == expected, target


def test_failed_import_keeps_typed_input_and_failed_replacement_stays_on_the_policy():
    client, tenant = merchant()
    response = post(client, '/app/knowledge/import', kind='paste', name='My shipping rules', category='shipping', text='x' * 100001)
    assert response.status_code == 422
    assert 'value="My shipping rules"' in response.text and 'value="shipping" selected' in response.text and 'x' * 200 in response.text
    with use_tenant(tenant):
        doc = store_text(tenant, 'Returns', 'returns', TEXT)['document_id']
    failed = client.post('/app/knowledge/import', data={'_csrf': client.cookies['d2c_csrf'], 'kind': 'pdf',
        'document_id': doc, 'expected_revision': '1'}, files={'file': ('broken.pdf', b'%PDF-broken', 'application/pdf')})
    assert failed.status_code == 422
    assert f'name="document_id" value="{doc}"' in failed.text and 'Add your policies' not in failed.text
    blank = post(client, '/app/knowledge/policy/' + doc, expected_revision='1', body='   ')
    assert blank.status_code == 422 and blank.headers['content-type'].startswith('text/html')


def test_import_rate_limit_is_a_page_that_keeps_the_text(monkeypatch):
    from gateway.routers import knowledge_ui
    client, _ = merchant()
    monkeypatch.setattr(knowledge_ui, 'allow', lambda *args: False)
    response = post(client, '/app/knowledge/import', kind='paste', name='Returns', text=TEXT)
    assert response.status_code == 429 and TEXT in response.text and 'Import limit reached' in response.text


def test_list_shows_source_and_state_and_hides_cancelled_imports():
    client, tenant = merchant()
    with use_tenant(tenant):
        live = store_text(tenant, 'Live shipping', 'shipping', TEXT)
        store_text(tenant, 'Waiting draft', 'refunds', TEXT + ' draft', draft=True)
    cancelled = draft(client, TEXT + ' cancelled')
    assert post(client, f'/app/knowledge/review/{cancelled}/cancel').status_code == 303
    client.post('/app/knowledge/import', data={'_csrf': client.cookies['d2c_csrf'], 'kind': 'pdf'},
                files={'file': ('broken.pdf', b'%PDF-broken', 'application/pdf')})
    page = client.get('/app/knowledge').text
    for expected in ['Live shipping', 'Text', 'Published', 'Waiting draft', 'Draft to review', 'broken.pdf', 'Failed']:
        assert expected in page, expected
    with use_tenant(tenant):
        ghost = knowledge_review.review(tenant, cancelled)['document_id']
    assert ghost not in page and live['document_id'] in page
    other, _ = merchant()
    assert 'Live shipping' not in other.get('/app/knowledge').text


def test_deleted_policy_offers_undo_on_the_page():
    from controlplane.knowledge_versions import deactivate
    client, tenant = merchant()
    with use_tenant(tenant):
        one = store_text(tenant, 'Returns', 'returns', TEXT)
        deactivate(tenant, one['document_id'], 1)
    page = client.get('/app/knowledge/policy/' + one['document_id']).text
    assert 'This policy is deleted' in page
    assert post(client, f"/app/knowledge/policy/{one['document_id']}/restore/{one['id']}", expected_revision='2').status_code == 303
    assert 'This policy is deleted' not in client.get('/app/knowledge/policy/' + one['document_id']).text

def _row(client, document_id):
    """The list row for one policy."""
    page = client.get('/app/knowledge').text
    return next(row for row in page.split('<tr>') if '/app/knowledge/policy/' + document_id in row)


def test_list_keeps_revision_and_dates_the_newest_version_not_a_restore():
    from datetime import datetime
    from sqlalchemy import text
    client, tenant = merchant()
    with use_tenant(tenant):
        one = store_text(tenant, 'Returns', 'returns', TEXT)
        doc = one['document_id']
        two = store_text(tenant, 'Returns', 'returns', 'Returns require receipts.', document_id=doc, expected_revision=1)
    # Version rows are immutable through the ORM; plain SQL gives this disposable data distinct dates.
    with SessionLocal() as db:
        for version, day in ((one, '2020-01-02'), (two, '2021-03-04')):
            db.execute(text('update knowledge_versions set created_at = :day where id = :id'),
                       {'day': day + ' 10:00:00.000000', 'id': version['id']})
        db.commit()
    with use_tenant(tenant):
        restore(tenant, doc, one['id'], 2)
    assert 'Latest version added' in client.get('/app/knowledge').text
    row = _row(client, doc)
    assert '<td>3</td>' in row and '2021-03-04' in row and '2020-01-02' not in row and 'Published' in row


def test_list_keeps_every_pending_draft_reachable():
    client, tenant = merchant()
    with use_tenant(tenant):
        doc = store_text(tenant, 'Returns', 'returns', TEXT)['document_id']
        drafts = [store_text(tenant, 'Returns', 'returns', text, draft=True, document_id=doc, expected_revision=1)['id']
                  for text in ('Returns require a receipt.', 'Returns require the original box.')]
    row = _row(client, doc)
    assert '2 drafts' in row
    for identity in drafts:
        assert f'href="/app/knowledge/review/{identity}"' in row


def test_list_reads_metadata_only(monkeypatch):
    from sqlalchemy import event
    from db.session import engine
    client, tenant = merchant()
    with use_tenant(tenant):
        for name in ('One', 'Two'):
            doc = store_text(tenant, name, 'returns', TEXT + name)['document_id']
            store_text(tenant, name, 'returns', TEXT + name + ' again', document_id=doc, expected_revision=1)

    def forbidden(*args):
        raise AssertionError('the list must not load policy bodies')
    monkeypatch.setattr(knowledge_review, 'policy', forbidden)
    statements = []

    def record(connection, cursor, statement, *args):
        statements.append(statement)
    event.listen(engine, 'before_cursor_execute', record)
    try:
        assert client.get('/app/knowledge').status_code == 200
    finally:
        event.remove(engine, 'before_cursor_execute', record)
    assert statements and not [s for s in statements if 'knowledge_contents' in s]
