"""Tenant-scoped inbox read models and reply receipts."""
import base64
import hashlib
import json
from datetime import datetime
from fastapi import HTTPException
from sqlalchemy import select, or_, and_
from sqlalchemy.exc import IntegrityError
from db.models import CaseRow, OperatorCaseRow, InteractionRow, ChatReceiptRow, KnowledgeContentRow


def list_cases(db, tenant, limit, filter, cursor, view, *, prepare=None):
    if not 1 <= limit <= 500:
        raise HTTPException(422, "limit must be between 1 and 500")
    query = select(CaseRow).outerjoin(OperatorCaseRow, OperatorCaseRow.id == CaseRow.case_id).where(CaseRow.tenant_id == tenant, CaseRow.provenance != "TEST")
    resolved = or_(CaseRow.status == "resolved", OperatorCaseRow.resolved.is_(True))
    needs = or_(CaseRow.escalated.is_(True), OperatorCaseRow.human_owned.is_(True))
    if filter == "resolved":
        query = query.where(resolved)
    elif filter == "needs_you":
        query = query.where(CaseRow.status != "resolved", or_(OperatorCaseRow.resolved.is_(None), OperatorCaseRow.resolved.is_(False)), needs)
    elif filter == "bot_handled":
        query = query.where(CaseRow.escalated.is_(False), or_(OperatorCaseRow.human_owned.is_(None), OperatorCaseRow.human_owned.is_(False)), CaseRow.status != "resolved")
    if cursor:
        try:
            if len(cursor) > 512:
                raise ValueError()
            data = json.loads(base64.urlsafe_b64decode(cursor))
            if data["tenant"] != tenant or data["filter"] != filter:
                raise ValueError()
            created, identity = datetime.fromisoformat(data["created"]), data["id"]
            query = query.where(or_(CaseRow.created_at < created, and_(CaseRow.created_at == created, CaseRow.case_id < identity)))
        except (ValueError, KeyError, TypeError):
            raise HTTPException(422, "invalid inbox cursor")
    rows = db.execute(query.order_by(CaseRow.created_at.desc(), CaseRow.case_id.desc()).limit(limit + 1)).scalars().all()
    page = rows[:limit]
    next_cursor = None
    if len(rows) > limit:
        last = page[-1]
        next_cursor = base64.urlsafe_b64encode(json.dumps({"tenant": tenant, "filter": filter, "created": last.created_at.isoformat(), "id": last.case_id}).encode()).decode()
    if prepare is not None:
        related = prepare(db, tenant, page)
        items = [view(db, case, related=related) for case in page]
    else:
        items = [view(db, case) for case in page]
    return {"items": items, "next_cursor": next_cursor,
            "sort": "created_at_desc_id_desc"}


def reply_receipt(db, principal, case_id, body, key):
    if key is None:
        return None, None  # Legacy clients retain non-idempotent behavior.
    if not 1 <= len(key) <= 128:
        raise HTTPException(422, "invalid Idempotency-Key")
    identity = hashlib.sha256(f"reply:{principal.tenant_id}:{case_id}:{principal.key_id}:{key}".encode()).hexdigest()
    digest = hashlib.sha256(body.encode()).hexdigest()
    row = db.get(ChatReceiptRow, identity)
    if row is None:
        try:
            with db.begin_nested():
                row = ChatReceiptRow(id=identity, tenant_id=principal.tenant_id, session_id=case_id, body_hash=digest, response_json={})
                db.add(row)
                db.flush()
        except IntegrityError:
            row = db.get(ChatReceiptRow, identity)
        else:
            return row, None
    if row is None or row.body_hash != digest:
        raise HTTPException(409, "idempotency key reused for a different reply")
    if not row.response_json:
        raise HTTPException(409, "reply in progress")
    return row, dict(row.response_json)


def evidence_for_case(db, case):
    interactions = db.execute(select(InteractionRow).where(InteractionRow.tenant_id == case.tenant_id, InteractionRow.case_id == case.case_id)).scalars().all()
    result = []
    for row in interactions:
        chunks = []
        for item in (row.metadata_json or {}).get("retrieval_evidence", []):
            if not isinstance(item, dict):
                continue
            metadata = item.get("metadata") or {}
            if metadata.get("tenant_id") != case.tenant_id:
                continue
            snapshot = metadata.get("knowledge_snapshot")
            content = db.get(KnowledgeContentRow, snapshot) if snapshot else None
            if content is None or content.tenant_id != case.tenant_id:
                continue
            actual = next((c for c in content.chunks_json if c.get("metadata", {}).get("chunk_id") == metadata.get("chunk_id")), None)
            if actual is None:
                continue
            chunks.append({"document_id": metadata.get("source_id"), "snapshot_id": snapshot,
                "chunk_id": metadata.get("chunk_id"), "page": metadata.get("page") or None,
                "clause": metadata.get("clause") or None,
                "excerpt": actual["page_content"][:2000], "interaction_id": row.interaction_id})
        if row.citations or chunks:
            result.append({"interaction_id": row.interaction_id, "citations": row.citations or [],
                "projection_status": "available" if chunks else "historical_unstructured", "chunks": chunks})
    return result


def delivery_status(db, case):
    from db.models import OutboxRow, MessageRow
    message_ids = db.execute(select(MessageRow.id).where(MessageRow.case_id == case.case_id)).scalars().all()
    keys = ["operator-reply:" + str(i) for i in message_ids]
    handoff = (case.tool_results_summary or {}).get("handoff")
    if handoff:
        keys.append("handoff:" + handoff["id"])
    rows = db.execute(select(OutboxRow).where(OutboxRow.tenant_id == case.tenant_id, OutboxRow.dedup_key.in_(keys))).scalars().all() if keys else []
    return [{"id": r.id, "status": "delivered" if r.status == "delivered" else "failed" if r.status == "dead" else "queued", "attempts": r.attempts} for r in rows]
