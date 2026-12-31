"""Knowledge ingestion and document lifecycle: what a brand owner can upload, and what happens to bad files.

A bad or incomplete upload must end in a clear status for the owner and must never leave junk
evidence in retrieval. Real parser, real SQL; no model.
"""
import uuid

import pytest
from sqlalchemy import select

from controlplane.knowledge import delete_snapshot, list_documents, reingest_snapshot, store_pdf
from db.models import KnowledgeContentRow
from db.session import SessionLocal, init_db
from evaluation.knowledge.fixtures import blank_pdf, brand_pdf_path, text_pdf
from rag.managed import TenantRetriever

GOOD = text_pdf("1. Damaged items must be reported within 2 days of delivery with photographs.")


def tenant():
    init_db()
    return "ing" + uuid.uuid4().hex[:10]


def retrieve(t, query):
    return TenantRetriever().retrieve(query, k=8, final_k=4, metadata_filter={"tenant_id": t})


def test_empty_file_is_rejected_with_a_clear_message():
    with pytest.raises(ValueError, match="empty"):
        store_pdf(tenant(), "empty.pdf", b"")


def test_file_that_is_not_a_pdf_is_rejected():
    with pytest.raises(ValueError, match="PDF"):
        store_pdf(tenant(), "notes.pdf", b"Returns are 7 days. Not a pdf.")


def test_file_over_8mb_is_rejected():
    with pytest.raises(ValueError, match="8 MB"):
        store_pdf(tenant(), "huge.pdf", b"%PDF-" + b"0" * (8 * 1024 * 1024))


def test_scanned_pdf_without_text_fails_visibly_and_adds_no_evidence():
    t = tenant()
    with pytest.raises(RuntimeError, match="no searchable text"):
        store_pdf(t, "scan.pdf", blank_pdf(1))
    docs = list_documents(t)
    assert [d["status"] for d in docs] == ["error"]
    assert "searchable text" in docs[0]["error"]
    assert retrieve(t, "damaged items photographs") == []


def test_pdf_over_200_pages_fails_visibly():
    t = tenant()
    with pytest.raises(RuntimeError, match="200 page"):
        store_pdf(t, "book.pdf", blank_pdf(201))
    assert [d["status"] for d in list_documents(t)] == ["error"]


def test_a_failed_upload_does_not_disturb_an_earlier_good_document():
    t = tenant()
    store_pdf(t, "policy.pdf", GOOD)
    with pytest.raises(RuntimeError):
        store_pdf(t, "scan.pdf", blank_pdf(1))
    assert retrieve(t, "damaged items photographs")
    statuses = sorted(d["status"] for d in list_documents(t))
    assert statuses == ["error", "ingested"]


def test_filename_cannot_escape_its_folder():
    t = tenant()
    view = store_pdf(t, "../../etc/evil.pdf", GOOD)
    assert view["filename"] == "evil.pdf"


def test_stored_chunks_carry_tenant_page_snapshot_and_unique_ids():
    t = tenant()
    view = store_pdf(t, brand_pdf_path("mamaearth").name, brand_pdf_path("mamaearth").read_bytes())
    with SessionLocal() as db:
        chunks = db.execute(select(KnowledgeContentRow).where(KnowledgeContentRow.id == view["id"])).scalar_one().chunks_json
    assert chunks
    ids = [c["metadata"]["chunk_id"] for c in chunks]
    assert len(ids) == len(set(ids))
    for chunk in chunks:
        meta = chunk["metadata"]
        assert meta["tenant_id"] == t
        assert meta["knowledge_snapshot"] == view["id"]
        assert isinstance(meta["page"], int)
        assert meta["source"] == "mamaearth-refund-policy.pdf"


def test_reingest_replaces_the_document_and_keeps_it_searchable():
    t = tenant()
    first = store_pdf(t, "policy.pdf", GOOD)
    second = reingest_snapshot(t, first["id"])
    assert second["id"] != first["id"]
    by_status = {d["id"]: d["status"] for d in list_documents(t)}
    assert by_status[first["id"]] == "superseded"  # kept, so the owner can restore it
    assert by_status[second["id"]] == "ingested"
    assert retrieve(t, "damaged items photographs")


def test_deleted_document_is_not_retrievable_and_other_tenants_are_untouched():
    a, b = tenant(), tenant()
    one = store_pdf(a, "policy.pdf", GOOD)
    store_pdf(b, "policy.pdf", GOOD)
    delete_snapshot(a, one["id"])
    assert retrieve(a, "damaged items photographs") == []
    assert retrieve(b, "damaged items photographs")


def test_one_brand_cannot_delete_or_reingest_anothers_document():
    a, b = tenant(), tenant()
    doc = store_pdf(a, "policy.pdf", GOOD)
    with pytest.raises(ValueError):
        delete_snapshot(b, doc["id"])
    with pytest.raises(ValueError):
        reingest_snapshot(b, doc["id"])
    assert retrieve(a, "damaged items photographs")


@pytest.mark.xfail(strict=True, reason="uploading the same file twice returns the same evidence twice (no de-duplication)")
def test_uploading_the_same_policy_twice_does_not_duplicate_evidence():
    t = tenant()
    store_pdf(t, "policy.pdf", GOOD)
    store_pdf(t, "policy-copy.pdf", GOOD)
    texts = [d.page_content for d in retrieve(t, "damaged items photographs")]
    assert len(texts) == len(set(texts)), texts
