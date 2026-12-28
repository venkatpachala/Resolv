"""Persistent review drafts over canonical knowledge versions; no parallel store."""
from sqlalchemy import select
from db.models import KnowledgeContentRow, KnowledgeSnapshotRow, KnowledgeVersionRow, KnowledgeDocumentRow
from db.session import SessionLocal
from controlplane.knowledge_versions import document, activate, view, VersionConflict
from controlplane.profile import lock_config


def source_text(content):
    if not content or not content.chunks_json:
        return ""
    return content.chunks_json[0].get("source_text") or "\n\n".join(c["page_content"] for c in content.chunks_json)


def _rows(db, tenant, identity):
    snapshot = db.get(KnowledgeSnapshotRow, identity)
    version = db.get(KnowledgeVersionRow, identity)
    content = db.get(KnowledgeContentRow, identity)
    if not snapshot or not version or not content or any(row.tenant_id != tenant for row in (snapshot, version, content)):
        raise LookupError("Import not found")
    return snapshot, version, content, document(db, tenant, version.document_id)


def review(tenant, identity):
    with SessionLocal() as db:
        snapshot, version, content, doc = _rows(db, tenant, identity)
        return {"id": identity, "title": snapshot.filename, "status": snapshot.status,
                "document_id": doc.id, "revision": content.chunks_json[0].get("publication_revision") or 1,
                "text": source_text(content), "sha256": content.sha256,
                "source_url": content.chunks_json[0].get("metadata", {}).get("source_url", ""),
                "source_type": version.source_type, "chunks": len(content.chunks_json)}


def confirm(tenant, identity, expected_revision):
    with SessionLocal() as db:
        lock_config(db, tenant)
        snapshot, version, content, doc = _rows(db, tenant, identity)
        if snapshot.status == "ingested" and doc.active_version_id == identity:
            return view(db, doc)  # A retry of successful confirmation has no new effects.
        bound = content.chunks_json[0].get("publication_revision") or 1
        if snapshot.status != "draft" or expected_revision != bound or doc.revision != bound:
            raise VersionConflict("Import changed or is no longer publishable; reload the policy")
        doc = activate(db, tenant, doc.id, identity, bound)
        db.commit()
        return view(db, doc)


def cancel(tenant, identity):
    with SessionLocal() as db:
        lock_config(db, tenant)
        snapshot, _, _, _ = _rows(db, tenant, identity)
        if snapshot.status == "cancelled":
            return
        if snapshot.status != "draft":
            raise VersionConflict("Published imports cannot be cancelled; deactivate the policy instead")
        snapshot.status = "cancelled"
        db.commit()


def policy(tenant, identity):
    with SessionLocal() as db:
        doc = document(db, tenant, identity)
        result = view(db, doc)
        for version in result["versions"]:
            content = db.get(KnowledgeContentRow, version["version_id"])
            version["body"] = source_text(content) if content and content.tenant_id == tenant else ""
            version["category"] = (content.chunks_json[0].get("metadata", {}).get("category") or "other") if content and content.tenant_id == tenant and content.chunks_json else "other"
        active = next((v for v in result["versions"] if v["version_id"] == doc.active_version_id), None)
        result["body"] = active["body"] if active else ""
        result["category"] = active["category"] if active else "other"
        return result


def inventory(tenant):
    with SessionLocal() as db:
        docs = db.scalars(select(KnowledgeDocumentRow).where(KnowledgeDocumentRow.tenant_id == tenant)
                          .order_by(KnowledgeDocumentRow.created_at.desc())).all()
        return [view(db, doc) for doc in docs]


def coverage(tenant):
    """Owner-selected source tags, not a semantic answer-coverage score."""
    topics = {key: 0 for key in ('returns', 'refunds', 'shipping', 'cancellation', 'exchange', 'other')}
    with SessionLocal() as db:
        contents = db.scalars(select(KnowledgeContentRow).join(KnowledgeDocumentRow,
            KnowledgeDocumentRow.active_version_id == KnowledgeContentRow.id).join(KnowledgeSnapshotRow,
            KnowledgeSnapshotRow.id == KnowledgeContentRow.id).where(
            KnowledgeContentRow.tenant_id == tenant, KnowledgeDocumentRow.tenant_id == tenant,
            KnowledgeDocumentRow.deleted.is_(False), KnowledgeSnapshotRow.tenant_id == tenant,
            KnowledgeSnapshotRow.status == 'ingested')).all()
        for content in contents:
            category = content.chunks_json[0].get('metadata', {}).get('category', 'other') if content.chunks_json else 'other'
            topics[category if category in topics else 'other'] += 1
    return {'basis': 'owner_selected_source_tags', 'semantic_status': 'not_evaluated',
            'published_sources': sum(topics.values()), 'topics': topics}
