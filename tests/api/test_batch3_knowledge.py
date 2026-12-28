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
