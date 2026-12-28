"""Immutable version identities with transactional compare-and-swap activation."""
import uuid
from sqlalchemy import select, update
from db.models import KnowledgeDocumentRow, KnowledgeVersionRow, KnowledgeSnapshotRow, KnowledgeContentRow
from db.session import SessionLocal


class VersionConflict(ValueError):
    pass


def document(db, tenant, identity):
    row = db.get(KnowledgeDocumentRow, identity)
    if row is None or row.tenant_id != tenant:
        raise LookupError('document not found')
    return row


def register(db, snapshot, content, document_id=None, expected_revision=None, source_type=None):
    if document_id is None:
        doc = KnowledgeDocumentRow(id=snapshot.id, tenant_id=snapshot.tenant_id,
            title=snapshot.filename, revision=1, deleted=False)
        db.add(doc)
    else:
        doc = document(db, snapshot.tenant_id, document_id)
        if expected_revision is None or doc.revision != expected_revision:
            raise VersionConflict('document changed; refresh before replacing')
    db.add(KnowledgeVersionRow(id=snapshot.id, tenant_id=snapshot.tenant_id,
        document_id=doc.id, source_type=source_type or ('pdf' if content is not None and content.pdf else 'text' if content is not None else 'unknown'),
        content_digest=content.sha256 if content else None))
    db.flush()
    if snapshot.status == 'ingested' and content is not None:
        if document_id is None:
            doc.active_version_id = snapshot.id
        else:
            activate(db, snapshot.tenant_id, doc.id, snapshot.id, expected_revision)
    return doc


def activate(db, tenant, identity, version_id, expected_revision):
    doc = document(db, tenant, identity)
    version = db.get(KnowledgeVersionRow, version_id)
    content = db.get(KnowledgeContentRow, version_id)
    snapshot = db.get(KnowledgeSnapshotRow, version_id)
    if version is None or version.tenant_id != tenant or version.document_id != identity or content is None or content.tenant_id != tenant or snapshot.status not in {'ingested', 'superseded', 'deleted', 'draft'}:
        raise ValueError('version has no restorable valid content')
    previous = doc.active_version_id
    changed = db.execute(update(KnowledgeDocumentRow).where(KnowledgeDocumentRow.id == identity,
        KnowledgeDocumentRow.tenant_id == tenant, KnowledgeDocumentRow.revision == expected_revision)
        .values(active_version_id=version_id, revision=expected_revision+1, deleted=False)
        .execution_options(synchronize_session=False)).rowcount
    if changed != 1:
        raise VersionConflict('document changed; refresh before activating')
    if previous and previous != version_id:
        old = db.get(KnowledgeSnapshotRow, previous)
        old.status = 'superseded'
    snapshot.status = 'ingested'
    db.expire(doc)
    return doc


def view(db, doc):
    versions = db.execute(select(KnowledgeVersionRow).where(KnowledgeVersionRow.tenant_id == doc.tenant_id,
        KnowledgeVersionRow.document_id == doc.id).order_by(KnowledgeVersionRow.created_at.desc(), KnowledgeVersionRow.id)).scalars().all()
    return {'document_id': doc.id, 'title': doc.title, 'revision': doc.revision,
        'active_version_id': doc.active_version_id, 'deleted': doc.deleted,
        'versions': [{'version_id': v.id, 'source_type': v.source_type, 'content_digest': v.content_digest,
            'created_at': v.created_at.isoformat() + 'Z',
            'state': 'Active' if v.id == doc.active_version_id else 'Failed' if db.get(KnowledgeSnapshotRow,v.id).status == 'error' else 'Draft' if db.get(KnowledgeSnapshotRow,v.id).status == 'draft' else 'Cancelled' if db.get(KnowledgeSnapshotRow,v.id).status == 'cancelled' else 'Deleted' if db.get(KnowledgeSnapshotRow,v.id).status == 'deleted' else 'Superseded',
            'failure_reason': 'Policy ingestion failed' if db.get(KnowledgeSnapshotRow,v.id).error else None} for v in versions]}


def restore(tenant, identity, version_id, expected_revision):
    with SessionLocal() as db:
        document(db, tenant, identity)
        snapshot = db.get(KnowledgeSnapshotRow, version_id)
        if snapshot is None or snapshot.tenant_id != tenant or snapshot.status in {'draft', 'cancelled'}:
            raise ValueError('Only previously published versions can be restored')
        doc = activate(db, tenant, identity, version_id, expected_revision)
        db.commit()
        return view(db, doc)


def deactivate(tenant, identity, expected_revision=None, session_factory=SessionLocal):
    with session_factory() as db:
        doc = document(db, tenant, identity)
        if doc.deleted:
            return view(db, doc)
        revision = doc.revision if expected_revision is None else expected_revision
        active = doc.active_version_id
        changed = db.execute(update(KnowledgeDocumentRow).where(KnowledgeDocumentRow.id == identity,
            KnowledgeDocumentRow.tenant_id == tenant, KnowledgeDocumentRow.revision == revision)
            .values(active_version_id=None, deleted=True, revision=revision+1).execution_options(synchronize_session=False)).rowcount
        if changed != 1:
            raise VersionConflict('document changed; refresh before deleting')
        # Keep one current deactivation marker so undo restores the exact last
        # active version, including after restoration of an older version.
        versions = db.scalars(select(KnowledgeVersionRow).where(
            KnowledgeVersionRow.tenant_id == tenant,
            KnowledgeVersionRow.document_id == identity)).all()
        for version in versions:
            prior = db.get(KnowledgeSnapshotRow, version.id)
            if prior and prior.status == 'deleted':
                prior.status = 'superseded'
        if active:
            db.get(KnowledgeSnapshotRow, active).status = 'deleted'
        db.commit()
        db.expire(doc)
        return view(db, doc)
