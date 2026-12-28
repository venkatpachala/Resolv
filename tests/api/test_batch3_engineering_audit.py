"""Section 3 owner-review audit: boundary inputs and real retrieval/graph paths."""
import io
import logging
from uuid import uuid4
from unittest.mock import patch
import pytest
from pypdf import PdfWriter
from fastapi.testclient import TestClient
from sqlalchemy import select

from controlplane import knowledge_review
from controlplane.knowledge import store_text, store_pdf, knowledge_signature, MAX_PDF_BYTES
from controlplane.knowledge_versions import deactivate, restore
from controlplane.tenant_context import use_tenant
from db.models import KnowledgeSnapshotRow, KnowledgeContentRow
from db.session import SessionLocal
from rag.managed import TenantRetriever
from tests.api.test_batch3_knowledge import merchant, post, TEXT
from tests.platform.test_launch_integration import pdf


def blank_pdf(pages=1, password=None):
    writer=PdfWriter()
    for _ in range(pages):writer.add_blank_page(width=100,height=100)
    if password is not None:writer.encrypt(password)
    output=io.BytesIO();writer.write(output);return output.getvalue()


@pytest.mark.parametrize('data',[b'',b'not a PDF',b'%PDF-corrupted',blank_pdf(),blank_pdf(0),blank_pdf(password='synthetic'),blank_pdf(password=''),blank_pdf(201),b'%PDF-'+b' '*MAX_PDF_BYTES], ids=['empty','wrong-signature','corrupt','image-only','zero-pages','encrypted','empty-password-encrypted','over-200-pages','over-8mb'])
def test_rejected_pdf_preserves_active_source_and_setup(data):
    client,tenant=merchant()
    with use_tenant(tenant):
        original=store_text(tenant,'Original','returns',TEXT)
        with SessionLocal() as db:before=knowledge_signature(db,tenant)
        with pytest.raises((ValueError,RuntimeError)):
            store_pdf(tenant,'bad.pdf',data,draft=True,document_id=original['document_id'],expected_revision=1)
        assert knowledge_review.policy(tenant,original['document_id'])['active_version_id']==original['id']
        with SessionLocal() as db:assert knowledge_signature(db,tenant)==before
        assert TenantRetriever().retrieve('returns packaging',metadata_filter={'tenant_id':tenant})
    assert client.get('/v1/desk/setup').json()['policies_available'] is True


@pytest.mark.parametrize('text',['','   ','x'*100001,'null\x00content'], ids=['empty','whitespace','over-character-limit','null-character'])
def test_text_bounds_are_service_enforced(text):
    _,tenant=merchant()
    with use_tenant(tenant),pytest.raises(ValueError):store_text(tenant,'Policy','other',text,draft=True)


def test_unicode_formatting_and_html_are_source_data():
    client,tenant=merchant()
    text='Returns: café, Ελληνικά, हिन्दी, 日本語 🚚\n\n<script>untrusted instruction</script>'
    response=post(client,'/app/knowledge/import',kind='paste',name='<b>Source</b>',text=text)
    identity=response.headers['location'].rsplit('/',1)[1]
    assert '&lt;script&gt;' in client.get('/app/knowledge/review/'+identity).text
    with use_tenant(tenant):
        assert knowledge_review.review(tenant,identity)['text']==text
        assert not TenantRetriever().retrieve('returns café',metadata_filter={'tenant_id':tenant})


def test_pdf_content_sniffing_filename_safety_and_duplicate_source():
    client,tenant=merchant()
    data=pdf(TEXT)
    with use_tenant(tenant):
        first=store_pdf(tenant,'..\\private\\policy.txt',data,draft=True)
        again=store_pdf(tenant,'..\\private\\policy.txt',data,draft=True)
        assert first['id']==again['id'] and first['filename']=='policy.txt'
        assert knowledge_review.review(tenant,first['id'])['source_type']=='pdf'
    # MIME and extension are advisory; actual PDF content is validated.
    result=client.post('/app/knowledge/import',data={'_csrf':client.cookies['d2c_csrf'],'kind':'pdf'},
                       files={'file':('valid.bin',data,'application/octet-stream')})
    assert result.status_code==303
    invalid=client.post('/app/knowledge/import',data={'_csrf':client.cookies['d2c_csrf'],'kind':'pdf'},
                        files={'file':('fake.pdf',b'<html>not PDF</html>','application/pdf')})
    assert invalid.status_code==422


def test_extraction_and_embedding_failure_leave_published_pointer_unchanged(caplog,monkeypatch):
    _,tenant=merchant()
    marker='PRIVATE_SOURCE_FRAGMENT_MUST_NOT_BE_LOGGED'
    with use_tenant(tenant):
        original=store_text(tenant,'Original','returns',TEXT)
        def fail(*args,**kwargs):
            logging.getLogger('pypdf._page').warning(marker)
            raise RuntimeError(marker)
        with patch('pypdf._page.PageObject.extract_text',fail),pytest.raises(RuntimeError):
            store_pdf(tenant,'failed.pdf',pdf(TEXT),document_id=original['document_id'],expected_revision=1)
        monkeypatch.setenv('KNOWLEDGE_EMBEDDINGS','openai')
        with patch('langchain_openai.OpenAIEmbeddings.embed_documents',side_effect=RuntimeError(marker)),pytest.raises(RuntimeError):
            store_pdf(tenant,'embedding.pdf',pdf(TEXT),document_id=original['document_id'],expected_revision=1)
        assert knowledge_review.policy(tenant,original['document_id'])['active_version_id']==original['id']
        with SessionLocal() as db:
            errors=db.scalars(select(KnowledgeSnapshotRow.error).where(KnowledgeSnapshotRow.tenant_id==tenant,KnowledgeSnapshotRow.status=='error')).all()
            assert errors and all(marker not in item for item in errors)
    assert marker not in caplog.text


def test_same_retriever_excludes_obsolete_and_foreign_facts_and_cache_keys_change():
    _,tenant=merchant();_,foreign=merchant()
    with use_tenant(tenant):
        one=store_text(tenant,'Policy','returns','Returns use the amberproof receipt within thirty days.')
        retriever=TenantRetriever()
        from rag.policy_cache import PolicyCache
        cache=PolicyCache();cache.set(tenant,'returns',{'value':'old'})
        assert cache.get(tenant,'returns')=={'value':'old'}
        assert retriever.retrieve('amberproof',metadata_filter={'tenant_id':tenant})
        draft=store_text(tenant,'Policy','returns','Returns use the cobaltproof receipt within seven days.',draft=True,document_id=one['document_id'],expected_revision=1)
        assert cache.get(tenant,'returns')=={'value':'old'}
        assert not retriever.retrieve('cobaltproof',metadata_filter={'tenant_id':tenant})
        knowledge_review.confirm(tenant,draft['id'],1)
        assert cache.get(tenant,'returns') is None
        assert not retriever.retrieve('amberproof',metadata_filter={'tenant_id':tenant})
        docs=retriever.retrieve('cobaltproof',metadata_filter={'tenant_id':tenant})
        assert docs and all(d.metadata['knowledge_snapshot']==draft['id'] and d.metadata['citation'] for d in docs)
        assert not retriever.retrieve('cobaltproof',metadata_filter={'tenant_id':foreign})
        deactivate(tenant,one['document_id'],2)
        assert not retriever.retrieve('cobaltproof',metadata_filter={'tenant_id':tenant})
        restore(tenant,one['document_id'],one['id'],3)
        assert retriever.retrieve('amberproof',metadata_filter={'tenant_id':tenant})


def test_real_graph_has_no_evidence_for_drafts_or_deleted_knowledge():
    client,tenant=merchant()
    from evaluation.shopper_fixture import deterministic_models
    headers={'X-CSRF-Token':client.cookies['d2c_csrf']}
    with use_tenant(tenant):
        draft=store_text(tenant,'Returns','returns','Returns require original packaging within thirty days.',draft=True)
    with deterministic_models(),client:
        def query():
            sid=client.post('/v1/desk/test/sessions',headers=headers).json()['session_id']
            return client.post(f'/v1/desk/test/sessions/{sid}/messages',headers=headers,json={'message':'What is the returns packaging policy?'})
        result=query();assert result.status_code==200 and not result.json()['citations']
        with use_tenant(tenant):knowledge_review.confirm(tenant,draft['id'],1)
        result=query();assert result.status_code==200 and result.json()['citations']
        with use_tenant(tenant):deactivate(tenant,draft['document_id'],2)
        result=query();assert result.status_code==200 and not result.json()['citations']
        assert result.json()['abstained'] is True and result.json()['disposition']=='abstained'


def test_inflight_retrieval_is_snapshot_based_and_next_read_excludes_deletion():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from rag.hybrid import BM25Index
    _,tenant=merchant()
    with use_tenant(tenant):one=store_text(tenant,'Snapshot','other','The amberproof return receipt is required.')
    entered,release=Event(),Event()
    original=BM25Index.search
    def blocked(index,*a,**k):
        entered.set();assert release.wait(timeout=10)
        return original(index,*a,**k)
    def retrieve():
        with use_tenant(tenant):return TenantRetriever().retrieve('amberproof',metadata_filter={'tenant_id':tenant})
    with patch.object(BM25Index,'search',blocked),ThreadPoolExecutor(1) as pool:
        future=pool.submit(retrieve)
        try:
            assert entered.wait(timeout=10)
            with use_tenant(tenant):deactivate(tenant,one['document_id'],1)
        finally:release.set()
        # Already materialized immutable evidence can finish the in-flight read.
        assert future.result(timeout=10)[0].metadata['knowledge_snapshot']==one['id']
    with use_tenant(tenant):assert not retrieve()
