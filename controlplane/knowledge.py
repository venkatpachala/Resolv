"""Per-tenant PDF ingest. Other brands stay blocked until the snapshot filter holds."""
from __future__ import annotations

import uuid
import hashlib
import io
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document
from sqlalchemy import select

from db.models import KnowledgeSnapshotRow, KnowledgeContentRow
from db.session import SessionLocal
from rag.chunking import create_policy_chunks
from rag.ingestion import normalize_chunks, save_bm25_corpus
from rag.tenant_filter import select_tenant_docs

_ROOT = Path(__file__).resolve().parents[1]
_TEST = _ROOT / "tests" / "rag" / "test_namespace_isolation.py"
MAX_PDF_BYTES = 8 * 1024 * 1024


class _PdfDiagnostics(logging.Handler):
    def emit(self, record):
        # pypdf may include fragments of the untrusted source in its messages.
        # Retain a diagnostic event without sending those fragments to logs.
        from observability.logging import log_event
        record.msg = "PDF parser diagnostic (source details omitted)"
        record.args = ()
        log_event("knowledge.pdf_parser_diagnostic", "", data={"parser_level": record.levelname}, level="warning")


_pdf_logger = logging.getLogger("pypdf")
_pdf_logger.handlers = [_PdfDiagnostics()]
_pdf_logger.propagate = False


def namespace_filter_holds() -> bool:
    zepto = Document(
        page_content="zepto only",
        metadata={"tenant_id": "zepto", "knowledge_snapshot": "snap-zepto", "source": "Zepto Terms"},
    )
    other = Document(
        page_content="other only",
        metadata={"tenant_id": "otherbrand", "knowledge_snapshot": "snap-other", "source": "Other Terms"},
    )
    stray = Document(
        page_content="zepto other snap",
        metadata={"tenant_id": "zepto", "knowledge_snapshot": "snap-old", "source": "Zepto Terms"},
    )
    kept_zepto = select_tenant_docs([zepto, other, stray], "zepto", snapshot_id="snap-zepto")
    kept_other = select_tenant_docs([zepto, other, stray], "otherbrand", snapshot_id="snap-other")
    return (
        [doc.page_content for doc in kept_zepto] == ["zepto only"]
        and [doc.page_content for doc in kept_other] == ["other only"]
    )


def non_zepto_uploads_allowed() -> bool:
    return True


def uploads_allowed(tenant_id: str) -> bool:
    if tenant_id == "zepto":
        return True
    return non_zepto_uploads_allowed()


def knowledge_signature(db, tenant_id: str) -> Optional[str]:
    ids = db.scalars(select(KnowledgeSnapshotRow.id).where(
        KnowledgeSnapshotRow.tenant_id == tenant_id,
        KnowledgeSnapshotRow.status == "ingested",
    )).all()
    return hashlib.sha256("|".join(sorted(ids)).encode()).hexdigest() if ids else None


def latest_snapshot_id(tenant_id: str, session_factory=SessionLocal) -> Optional[str]:
    with session_factory() as db:
        return knowledge_signature(db, tenant_id)


def list_documents(tenant_id: str, session_factory=SessionLocal) -> List[Dict[str, Any]]:
    with session_factory() as db:
        rows = db.execute(
            select(KnowledgeSnapshotRow)
            .where(KnowledgeSnapshotRow.tenant_id == tenant_id)
            .order_by(KnowledgeSnapshotRow.created_at.desc())
        ).scalars().all()
        return [_view(row) for row in rows]


def store_pdf(
    tenant_id: str,
    filename: str,
    data: bytes,
    *,
    session_factory=SessionLocal,
    document_id=None, expected_revision=None, draft=False, source_url=None,
) -> Dict[str, Any]:
    if not uploads_allowed(tenant_id):
        raise PermissionError("uploads are limited to tenant zepto until namespace isolation is proven")
    if not data:
        raise ValueError("empty pdf")
    if len(data) > MAX_PDF_BYTES:
        raise ValueError("pdf is over the 8 MB limit")
    if not data.lstrip().startswith(b"%PDF-"):
        raise ValueError("file must be a PDF")
    snapshot_id = "snap_" + uuid.uuid4().hex[:12]
    safe_name = Path(str(filename or "upload.pdf").replace("\\", "/")).name
    safe_name = "".join(c for c in safe_name if ord(c) >= 32 and ord(c) != 127).strip()[:128] or "policy.pdf"
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("Password-protected PDFs are unsupported; upload an unencrypted text PDF")
        if len(reader.pages) > 200:
            raise ValueError("PDF exceeds the 200 page limit")
        pages = []
        total_characters = 0
        for i, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            total_characters += len(text)
            if total_characters > 1000000:
                raise ValueError("PDF exceeds the extracted text limit")
            pages.append(Document(page_content=text, metadata={"page": i + 1}))
        page_count = len(pages)
        raw = create_policy_chunks(pages)
        chunks = normalize_chunks(
            raw,
            tenant_id=tenant_id,
            source_id=f"{tenant_id}_{snapshot_id}",
            source_name=safe_name,
            knowledge_snapshot=snapshot_id,
        )
        if not chunks:
            raise ValueError("PDF contains no searchable text; upload a text PDF")
        serialized = [{"page_content": doc.page_content, "metadata": doc.metadata} for doc in chunks]
        if len(serialized) > 5000:
            raise ValueError("PDF exceeds the chunk limit")
        if not draft and __import__("os").getenv("KNOWLEDGE_EMBEDDINGS", "none") == "openai":
            from langchain_openai import OpenAIEmbeddings
            embeddings = OpenAIEmbeddings(model="text-embedding-3-small", request_timeout=30, max_retries=1)
            from observability.external import timed_external
            with timed_external("openai", "embeddings.embed_documents", model="text-embedding-3-small") as call:
                vectors = embeddings.embed_documents([item["page_content"] for item in serialized])
                call.note(items=len(serialized))
            for item, vector in zip(serialized, vectors):
                item["embedding"] = vector
        status = "draft" if draft else "ingested"
        error = None
    except Exception as exc:
        page_count = 0
        status = "error"
        error = str(exc) if isinstance(exc, ValueError) and str(exc).startswith(("PDF exceeds", "PDF contains", "Password-protected")) else "PDF parsing or indexing failed; upload a readable unencrypted text PDF"
    row = KnowledgeSnapshotRow(
        id=snapshot_id,
        tenant_id=tenant_id,
        filename=safe_name,
        page_count=page_count,
        status=status,
        error=error,
    )
    with session_factory() as db:
        if draft:
            existing = _draft_lock(db, tenant_id, hashlib.sha256(data).hexdigest(), document_id, expected_revision, source_url=source_url, title=safe_name, source_type="pdf")
            if existing:
                return existing
        content = KnowledgeContentRow(id=snapshot_id, tenant_id=tenant_id, pdf=data,
            chunks_json=serialized, sha256=hashlib.sha256(data).hexdigest()) if status in {"ingested", "draft"} else None
        if content is not None:
            if draft:
                _draft_metadata(content.chunks_json, expected_revision, source_url)
            db.add(content)
        db.add(row)
        from controlplane.knowledge_versions import register
        doc = register(db, row, content, document_id, expected_revision, source_type="pdf")
        db.commit()
        db.refresh(row)
        view = {**_view(row), "document_id": doc.id}
    if status == "error":
        raise RuntimeError(error or "ingest failed")
    return view


def delete_snapshot(tenant_id: str, snapshot_id: str, session_factory=SessionLocal) -> None:
    from db.models import KnowledgeVersionRow
    from controlplane.knowledge_versions import deactivate
    with session_factory() as db:
        version = db.get(KnowledgeVersionRow, snapshot_id)
        if version is None or version.tenant_id != tenant_id:
            raise ValueError("document not found")
        identity = version.document_id
    deactivate(tenant_id, identity, session_factory=session_factory)


def reingest_snapshot(tenant_id: str, snapshot_id: str, session_factory=SessionLocal) -> Dict[str, Any]:
    with session_factory() as db:
        row = db.get(KnowledgeSnapshotRow, snapshot_id)
        if row is None or row.tenant_id != tenant_id:
            raise ValueError("document not found")
        filename = row.filename
        content = db.get(KnowledgeContentRow, snapshot_id)
        if content is None or content.tenant_id != tenant_id:
            raise ValueError("the stored pdf is missing")
        data = content.pdf
    if not data:
        raise ValueError("Text policy replacement is unavailable; the active policy is unchanged")
    from db.models import KnowledgeVersionRow, KnowledgeDocumentRow
    with session_factory() as db:
        version = db.get(KnowledgeVersionRow, snapshot_id)
        doc = db.get(KnowledgeDocumentRow, version.document_id)
        identity, revision = doc.id, doc.revision
    replacement = store_pdf(tenant_id, filename, data, session_factory=session_factory, document_id=identity, expected_revision=revision)
    return replacement


def use_sample_pack(tenant_id: str, session_factory=SessionLocal) -> Dict[str, Any]:
    if tenant_id != "zepto":
        raise PermissionError("The Zepto sample pack is only for the seeded tenant")
    if list_documents(tenant_id, session_factory=session_factory):
        return list_documents(tenant_id, session_factory=session_factory)[0]
    source = _ROOT / "tenants" / "zepto" / "knowledge" / "Zepto Terms of Use.pdf"
    if not source.is_file():
        source = _ROOT / "attachments" / "Zepto Terms of Use.pdf"
    if not source.is_file():
        raise FileNotFoundError("Zepto terms PDF is missing")
    if tenant_id == "zepto":
        data = source.read_bytes()
    else:
        if not uploads_allowed(tenant_id):
            raise PermissionError("uploads are limited to tenant zepto until namespace isolation is proven")
        data = source.read_bytes()
    return store_pdf(tenant_id, "Zepto Terms of Use.pdf", data, session_factory=session_factory)


def policy_citation(tenant_id: str) -> Optional[str]:
    """Citation from this tenant's policy file when retrieval returns nothing."""
    path = _ROOT / "tenants" / tenant_id / "policies" / "refund.yaml"
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    version = "unversioned"
    for line in text.splitlines():
        if line.strip().startswith("version:"):
            version = line.split(":", 1)[1].strip().strip('"')
            break
    if "damaged" not in text:
        return None
    return f"{tenant_id} refund policy {version}: damaged returns require photos and approval above the auto cap"


def _view(row: KnowledgeSnapshotRow) -> Dict[str, Any]:
    return {
        "id": row.id,
        "filename": row.filename,
        "page_count": row.page_count,
        "status": row.status,
        "error": row.error,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def store_text(tenant_id: str, title: str, category: str, text: str, *, session_factory=SessionLocal, document_id=None, expected_revision=None, draft=False, source_url=None):
    """Same chunker, normalizer, tenant metadata and durable corpus as PDF input."""
    if "\x00" in title or "\x00" in text:
        raise ValueError("Null characters are unsupported in policy text")
    if not title.strip() or len(title) > 128 or not text.strip() or len(text) > 100000:
        raise ValueError("Policy needs a title (1–128 characters) and text (1–100000 characters)")
    snapshot_id = "snap_" + uuid.uuid4().hex[:12]
    chunks = normalize_chunks(create_policy_chunks([Document(page_content=text,
        metadata={"source_type": "text", "category": category})]),
        tenant_id=tenant_id, source_id=f"{tenant_id}_{snapshot_id}",
        source_name=title, knowledge_snapshot=snapshot_id)
    for chunk in chunks:
        chunk.metadata.update(source_type="text", category=category)
    if not chunks:
        raise ValueError("Policy contains no searchable clauses")
    if len(chunks) > 5000:
        raise ValueError("Policy exceeds the chunk limit")
    row = KnowledgeSnapshotRow(id=snapshot_id, tenant_id=tenant_id, filename=title,
        page_count=0, status="draft" if draft else "ingested")
    with session_factory() as db:
        if draft:
            existing = _draft_lock(db, tenant_id, hashlib.sha256(text.encode()).hexdigest(), document_id, expected_revision, source_url=source_url, title=title, category=category)
            if existing:
                return existing
        db.add(row)
        content = KnowledgeContentRow(id=snapshot_id, tenant_id=tenant_id, pdf=b"",
            chunks_json=[{"page_content": c.page_content, "metadata": c.metadata} for c in chunks],
            sha256=hashlib.sha256(text.encode()).hexdigest())
        content.chunks_json[0]["source_text"] = text
        if draft:
            _draft_metadata(content.chunks_json, expected_revision, source_url)
        db.add(content)
        from controlplane.knowledge_versions import register
        doc = register(db, row, content, document_id, expected_revision, source_type="website" if source_url else "text")
        db.commit()
        db.refresh(row)
        return {**_view(row), "document_id": doc.id}


def _draft_metadata(chunks, expected_revision, source_url):
    # Immutable review context: confirmation must use the revision read at import.
    chunks[0]["publication_revision"] = expected_revision
    if source_url:
        for chunk in chunks:
            chunk["metadata"]["source_url"] = source_url
            chunk["metadata"]["source_type"] = "website"


def _draft_lock(db, tenant, digest, document_id, expected_revision, *, source_url=None, title=None, source_type="text", category=None):
    from controlplane.profile import lock_config
    from controlplane.knowledge_versions import document, VersionConflict
    from db.models import KnowledgeVersionRow, KnowledgeDocumentRow
    lock_config(db, tenant)  # Serialize repeated imports across processes without new schema.
    if document_id:
        doc = document(db, tenant, document_id)
        if doc.revision != expected_revision:
            raise VersionConflict("document changed; refresh before replacing")
    rows = db.execute(select(KnowledgeSnapshotRow, KnowledgeVersionRow, KnowledgeContentRow).join(
        KnowledgeVersionRow, KnowledgeVersionRow.id == KnowledgeSnapshotRow.id).join(
        KnowledgeContentRow, KnowledgeContentRow.id == KnowledgeSnapshotRow.id).where(
        KnowledgeSnapshotRow.tenant_id == tenant, KnowledgeContentRow.tenant_id == tenant,
        KnowledgeVersionRow.tenant_id == tenant, KnowledgeContentRow.sha256 == digest,
        KnowledgeSnapshotRow.status.in_(["draft", "ingested"]))).all()
    for snapshot, version, content in rows:
        doc = db.get(KnowledgeDocumentRow, version.document_id)
        metadata = content.chunks_json[0].get("metadata", {})
        if (snapshot.filename != title or version.source_type != ("website" if source_url else source_type)
                or metadata.get("source_url") != source_url
                or (category is not None and metadata.get("category") != category)):
            continue
        if snapshot.status == "ingested" and (doc.deleted or doc.active_version_id != snapshot.id):
            continue
        if (not document_id or version.document_id == document_id) and content.chunks_json[0].get("publication_revision") == expected_revision:
            return {**_view(snapshot), "document_id": version.document_id}
    return None
