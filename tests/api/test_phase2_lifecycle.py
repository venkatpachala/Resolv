import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from gateway.main import app
from db.session import SessionLocal, init_db
from db.models import KnowledgeDocumentRow, KnowledgeVersionRow, KnowledgeSnapshotRow, KnowledgeContentRow, InteractionRow
from controlplane.keys import ensure_tenant,issue_key
from controlplane.knowledge import store_text,store_pdf,delete_snapshot
from controlplane.knowledge_versions import restore,VersionConflict
from rag.managed import TenantRetriever
from tests.platform.test_launch_integration import pdf


@pytest.fixture
def brand():
    init_db()
    tenant='versions_'+uuid.uuid4().hex[:10]
    ensure_tenant(tenant)
    _,key=issue_key(tenant,role='supervisor',mode='test')
    return tenant,{'Authorization':'Bearer '+key}


def test_text_replace_restore_delete_and_conflict(brand):
    tenant,headers=brand
    first=store_text(tenant,'Returns','returns','1. Returns are accepted within thirty days in original packaging.')
    docid=first['document_id']
    with TestClient(app) as client:
        url=f'/v1/knowledge/{docid}'
        read=client.get(url+'/versions',headers=headers)
        assert read.status_code==200 and read.json()['revision']==1
        body={'title':'Refunds','category':'refunds','text':'1. Refunds are processed within seven business days after inspection.','expected_revision':1}
        replaced=client.put(url+'/text',headers=headers,json=body)
        assert replaced.status_code==200
        second=replaced.json()['active_version_id']
        assert second!=first['id'] and replaced.json()['revision']==2
        assert client.put(url+'/text',headers=headers,json=body).status_code==409
        docs=TenantRetriever().retrieve('refunds inspection',metadata_filter={'tenant_id':tenant})
        assert docs and all(d.metadata['knowledge_snapshot']==second for d in docs)
        restored=client.post(url+'/restore',headers=headers,json={'version_id':first['id'],'expected_revision':2})
        assert restored.status_code==200 and restored.json()['active_version_id']==first['id']
        assert client.delete('/v1/knowledge/'+first['id'],headers=headers).status_code==200
        assert not TenantRetriever().retrieve('returns original packaging',metadata_filter={'tenant_id':tenant})
        with SessionLocal() as db:
            assert db.get(KnowledgeContentRow,first['id']) is not None
            assert db.get(KnowledgeContentRow,second) is not None
            assert db.get(KnowledgeDocumentRow,docid).active_version_id is None


def test_pdf_failed_replacement_retains_active_and_history(brand):
    tenant,headers=brand
    first=store_pdf(tenant,'policy.pdf',pdf('1. Shipping is free for orders above one hundred dollars.'))
    with pytest.raises(RuntimeError):
        store_pdf(tenant,'broken.pdf',b'%PDF-broken',document_id=first['document_id'],expected_revision=1)
    with SessionLocal() as db:
        doc=db.get(KnowledgeDocumentRow,first['document_id'])
        assert doc.active_version_id==first['id'] and doc.revision==1
        versions=db.execute(select(KnowledgeVersionRow).where(KnowledgeVersionRow.document_id==doc.id)).scalars().all()
        assert len(versions)==2
        assert sum(db.get(KnowledgeSnapshotRow,v.id).status=='error' for v in versions)==1
    replacement=store_pdf(tenant,'updated.pdf',pdf('1. Shipping takes five business days after processing.'),document_id=first['document_id'],expected_revision=1)
    assert replacement['document_id']==first['document_id']
    assert TenantRetriever().retrieve('shipping processing',metadata_filter={'tenant_id':tenant})[0].metadata['knowledge_snapshot']==replacement['id']


def test_version_access_and_content_immutability(brand):
    tenant,headers=brand
    one=store_text(tenant,'Refunds','refunds','1. Refunds require inspection of returned products before approval.')
    other='other_'+uuid.uuid4().hex[:8]
    ensure_tenant(other)
    _,key=issue_key(other,role='supervisor',mode='test')
    foreign={'Authorization':'Bearer '+key}
    with TestClient(app) as c:
        assert c.get(f"/v1/knowledge/{one['document_id']}/versions").status_code==401
        assert c.get(f"/v1/knowledge/{one['document_id']}/versions",headers=foreign).status_code==404
        assert c.post(f"/v1/knowledge/{one['document_id']}/restore",headers=foreign,json={'version_id':one['id'],'expected_revision':1}).status_code==404
    with SessionLocal() as db:
        db.get(KnowledgeContentRow,one['id']).pdf=b'changed'
        with pytest.raises(ValueError,match='immutable'):
            db.commit()
        db.rollback()


def test_setup_acceptance_skip_and_knowledge_change_invalidates(brand):
    tenant,headers=brand
    with TestClient(app) as c:
        c.put('/v1/desk/settings',headers=headers,json={'brand_name':'Versioned Brand','website_url':'shop.example','support_email':'help@shop.example'})
        one=store_text(tenant,'Returns','returns','1. Returns require original packaging and a receipt within thirty days.')
        assert c.put('/v1/desk/setup',headers=headers,json={'accept_test':True}).status_code==409
        from controlplane.knowledge import knowledge_signature
        from controlplane.provenance import test_conversation
        with test_conversation(),SessionLocal() as db:
            db.add(InteractionRow(interaction_id=uuid.uuid4().hex,conversation_id=uuid.uuid4().hex,tenant_id=tenant,customer_id='test',response='Test answer',
                metadata_json={'merchant_test_knowledge_signature': knowledge_signature(db, tenant)}))
            db.commit()
        setup=c.put('/v1/desk/setup',headers=headers,json={'accept_test':True,'skip_installation':True})
        assert setup.status_code==200 and setup.json()['completed']
        assert setup.json()['installation_state']=='skipped'
        assert c.post('/v1/desk/activation',headers=headers,json={'enabled':True}).status_code==200
        assert c.get('/v1/desk/setup',headers=headers).json()['policy_active']
        store_text(tenant,'Refunds','refunds','1. Refunds are processed within fourteen business days after approval.')
        assert not c.get('/v1/desk/setup',headers=headers).json()['test_accepted']
        assert c.put('/v1/desk/setup',headers=headers,json={'accept_test':True}).status_code==409
        assert c.put('/v1/desk/setup',headers=headers,json={'installation_state':'verified'}).status_code==422
