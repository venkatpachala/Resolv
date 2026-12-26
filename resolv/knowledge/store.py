"""Imports waiting for the owner, and the policies the bot uses, with every version kept.

Publishing writes the text into the legacy knowledge tables (knowledge_snapshots / knowledge_contents),
which is what the bot already searches (rag/managed.py). The old copy goes in the same transaction,
so the bot sees the old version or the new one, never both.
"""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import datetime, timedelta
from threading import Thread
from typing import Dict, List, Optional

from sqlalchemy import delete, select, update

from controlplane import knowledge_versions
from controlplane.tenant_context import use_tenant
from db.models import KnowledgeContentRow, KnowledgeDocumentRow, KnowledgeSnapshotRow, KnowledgeVersionRow
from db.session import SessionLocal
from observability.logging import get_logger
from resolv.knowledge import check, clean, collect, extract, sheet
from resolv.models import PolicyImportRow, PolicyRow, PolicyVersionRow

logger = get_logger("resolv.knowledge")
CHUNK_CHARS = 900
BODY_MAX = 200_000
STUCK_AFTER = timedelta(minutes=5)
NO_MODEL = "We read your pages but couldn't pick out the rules just now. Try again in a minute."


# ---- importing --------------------------------------------------------------------------------

def start_import(tenant_id: str, *, link: str = "", sources: Optional[List[Dict[str, str]]] = None) -> str:
    """Begin reading in the background. The review page waits for it."""
    import_id = "imp_" + uuid.uuid4().hex[:16]
    with use_tenant(tenant_id), SessionLocal() as db:
        db.add(PolicyImportRow(id=import_id, tenant_id=tenant_id, sources=json.dumps(sources or [])))
        db.commit()
    run_in_background(tenant_id, import_id, link)
    return import_id


def run_in_background(tenant_id: str, import_id: str, link: str) -> None:
    Thread(target=run_import, args=(tenant_id, import_id, link), daemon=True, name="policy-import").start()


def run_import(tenant_id: str, import_id: str, link: str = "") -> None:
    try:
        with use_tenant(tenant_id), SessionLocal() as db:
            sources = json.loads(db.get(PolicyImportRow, import_id).sources)
        if link:
            sources = collect.from_link(link)
        try:
            found = extract.rules(sources)
        except Exception as exc:
            logger.error("policy extraction failed: %s", type(exc).__name__)
            raise ValueError(NO_MODEL) from None
        rules = check.sheet(found, known=live_answers(tenant_id), brand=_brand_answers(tenant_id))
        values = {"status": "ready", "sources": json.dumps(sources), "rules": json.dumps(rules)}
    except ValueError as exc:
        values = {"status": "failed", "detail": str(exc)[:500]}
    except Exception as exc:
        logger.error("policy import failed: %s", type(exc).__name__)
        values = {"status": "failed", "detail": "Something went wrong while reading. Try again, or paste the text."}
    with use_tenant(tenant_id), SessionLocal() as db:
        db.execute(update(PolicyImportRow).where(PolicyImportRow.id == import_id)
                   .where(PolicyImportRow.tenant_id == tenant_id).values(**values))
        db.commit()


def _brand_answers(tenant_id: str) -> Dict[str, str]:
    from resolv.brand import profile

    brand = profile.load(tenant_id)
    return {"contact.email": brand["support_email"], "contact.hours": brand["support_hours"]}


def load_import(tenant_id: str, import_id: str) -> Optional[dict]:
    with use_tenant(tenant_id), SessionLocal() as db:
        row = db.get(PolicyImportRow, import_id)
        if row is None or row.tenant_id != tenant_id:
            return None
        status, detail = row.status, row.detail
        if status == "reading" and row.created_at < datetime.utcnow() - STUCK_AFTER:  # the server restarted mid-way
            status, detail = "failed", "Reading took too long. Try again, or paste the text."
        return {"id": row.id, "status": status, "detail": detail, "sources": json.loads(row.sources),
                "rules": json.loads(row.rules)}


def confirm(tenant_id: str, import_id: str, answers: Dict[str, str]) -> bool:
    """The owner said these are their rules: publish them. False if this import was already confirmed."""
    found = load_import(tenant_id, import_id)
    if found is None or found["status"] != "ready":
        return False
    answers = {key: " ".join((value or "").split())[:400] for key, value in answers.items() if key in sheet.BY_KEY}
    # A sentence the owner overruled must not stay in the page text, or the bot could still quote it.
    overruled = [quote for line in found["rules"] for option in line["options"]
                 if option["value"] != answers.get(line["key"], "") for quote in _quotes(option)]
    with use_tenant(tenant_id), SessionLocal() as db:
        taken = db.execute(update(PolicyImportRow).where(PolicyImportRow.id == import_id)
                           .where(PolicyImportRow.tenant_id == tenant_id).where(PolicyImportRow.status == "ready")
                           .values(status="done"))
        if taken.rowcount != 1:
            return False
        for topic, title in sheet.TOPICS.items():
            row = _find(db, tenant_id, f"topic:{topic}")
            extra = sheet.read_body(_body(db, row))[1] if row is not None and row.snapshot_id else ""
            body = sheet.topic_body(answers, topic, extra)
            if body:
                _save(db, tenant_id, f"topic:{topic}", title, "Your confirmed rules", body, "Confirmed by you")
            elif row is not None and row.snapshot_id:
                _unpublish(db, row)
        for source in found["sources"]:
            body = without(source["text"], overruled)
            if body:
                _save(db, tenant_id, f"page:{source['label']}"[:255], source["label"][:255],
                      source.get("url") or "Added by you", body, "Read from " + (source.get("url") or "your text")[:230])
        db.commit()
    return True


def _quotes(option: dict) -> List[str]:
    return [quote for quote in [option["quote"], *option.get("also", [])] if quote]


def without(text: str, quotes: List[str]) -> str:
    """The text with every line that carries one of these sentences left out."""
    gone = [extract.norm(q).strip(" .") for q in quotes if q]
    kept = []
    for line in text.split("\n"):
        plain = extract.norm(line).strip(" .")
        if plain and any(q in plain or (len(plain) > 15 and plain in q) for q in gone):
            continue
        kept.append(line)
    return clean.tidy("\n".join(kept))


# ---- policies and versions --------------------------------------------------------------------

def _find(db, tenant_id: str, key: str) -> Optional[PolicyRow]:
    return db.execute(select(PolicyRow).where(PolicyRow.tenant_id == tenant_id)
                      .where(PolicyRow.key == key)).scalar_one_or_none()


def _version(db, row: PolicyRow, number: int) -> Optional[PolicyVersionRow]:
    return db.execute(select(PolicyVersionRow).where(PolicyVersionRow.tenant_id == row.tenant_id)
                      .where(PolicyVersionRow.policy_id == row.id)
                      .where(PolicyVersionRow.number == number)).scalar_one_or_none()


def _body(db, row: PolicyRow) -> str:
    version = _version(db, row, row.version)
    return version.body if version else ""


def _chunks(row: PolicyRow, body: str, snapshot_id: str) -> List[dict]:
    """Pieces the bot searches. Each starts with its heading, so a match also says what it is about."""
    pieces, heading, current = [], "", ""
    for line in body.split("\n"):
        starts = line.startswith("# ")
        if current and (starts or len(current) + len(line) > CHUNK_CHARS):
            pieces.append((heading, current.strip()))
            current = ""
        if starts:
            heading = line[2:].strip()
            continue
        for part in (line[i:i + CHUNK_CHARS] for i in range(0, max(len(line), 1), CHUNK_CHARS)):
            if len(current) + len(part) > CHUNK_CHARS and current:
                pieces.append((heading, current.strip()))
                current = ""
            current += part + "\n"
    pieces.append((heading, current.strip()))
    chunks = []
    for heading, text in pieces:
        if not text:
            continue
        head = row.title + (f" - {heading}" if heading and heading.lower() != row.title.lower() else "")
        n = len(chunks)
        chunks.append({"page_content": f"{head}\n{text}", "metadata": {
            "tenant_id": row.tenant_id, "source_id": row.id, "source": row.title, "page": 1,
            "clause": heading[:80] or f"version {row.version}", "section": heading[:80],
            "chunk_id": f"{snapshot_id}:c{n}", "knowledge_snapshot": snapshot_id, "chunk_index": n}})
    if chunks and os.getenv("KNOWLEDGE_EMBEDDINGS", "none") == "openai":  # same model as controlplane.knowledge
        from langchain_openai import OpenAIEmbeddings

        vectors = OpenAIEmbeddings(model="text-embedding-3-small", request_timeout=30, max_retries=1).embed_documents(
            [c["page_content"] for c in chunks])
        for chunk, vector in zip(chunks, vectors):
            chunk["embedding"] = vector
    return chunks


def _document(db, row: PolicyRow) -> Optional[KnowledgeDocumentRow]:
    """The versioned record behind this policy's live copy. The bot only searches a document's active version."""
    version = db.get(KnowledgeVersionRow, row.snapshot_id) if row.snapshot_id else None
    return db.get(KnowledgeDocumentRow, version.document_id) if version else None


def _unpublish(db, row: PolicyRow) -> None:
    doc = _document(db, row)
    if doc is not None:  # versions are kept, never deleted: retire the document so the bot stops seeing it
        doc.active_version_id, doc.deleted, doc.revision = None, True, doc.revision + 1
        db.get(KnowledgeSnapshotRow, row.snapshot_id).status = "deleted"
    elif row.snapshot_id:  # published before versions existed
        db.execute(delete(KnowledgeContentRow).where(KnowledgeContentRow.id == row.snapshot_id)
                   .where(KnowledgeContentRow.tenant_id == row.tenant_id))
        db.execute(delete(KnowledgeSnapshotRow).where(KnowledgeSnapshotRow.id == row.snapshot_id)
                   .where(KnowledgeSnapshotRow.tenant_id == row.tenant_id))
    row.snapshot_id = ""


def _publish(db, row: PolicyRow, body: str) -> None:
    doc = _document(db, row)
    if doc is None:
        _unpublish(db, row)
    snapshot_id = "snap_" + uuid.uuid4().hex[:12]
    data = body.encode("utf-8")
    snapshot = KnowledgeSnapshotRow(id=snapshot_id, tenant_id=row.tenant_id, filename=row.title, page_count=1,
                                    status="ingested")
    content = KnowledgeContentRow(id=snapshot_id, tenant_id=row.tenant_id, pdf=data,
                                  chunks_json=_chunks(row, body, snapshot_id), sha256=hashlib.sha256(data).hexdigest())
    db.add(snapshot)
    db.add(content)
    db.flush()
    knowledge_versions.register(db, snapshot, content, doc.id if doc else None,
                                doc.revision if doc else None, source_type="text")
    row.snapshot_id, row.updated_at = snapshot_id, datetime.utcnow()


def _save(db, tenant_id: str, key: str, title: str, source: str, body: str, note: str) -> PolicyRow:
    row = _find(db, tenant_id, key)
    if row is None:
        row = PolicyRow(id="pol_" + uuid.uuid4().hex[:16], tenant_id=tenant_id, key=key, title=title, version=0, snapshot_id="")
        db.add(row)
    row.source = source[:255]
    if row.snapshot_id and _body(db, row) == body:
        return row  # nothing changed: no new version
    row.version += 1
    db.add(PolicyVersionRow(tenant_id=tenant_id, policy_id=row.id, number=row.version, body=body, note=note[:255]))
    _publish(db, row, body)
    db.flush()
    return row


def _view(row: PolicyRow) -> dict:
    return {"id": row.id, "title": row.title, "source": row.source, "version": row.version, "live": bool(row.snapshot_id),
            "kind": row.key.split(":", 1)[0], "updated": row.updated_at.strftime("%d %b").lstrip("0")}


def policies(tenant_id: str) -> List[dict]:
    order = {f"topic:{topic}": n for n, topic in enumerate(sheet.TOPICS)}
    with use_tenant(tenant_id), SessionLocal() as db:
        rows = db.execute(select(PolicyRow).where(PolicyRow.tenant_id == tenant_id)
                          .where(PolicyRow.snapshot_id != "")).scalars().all()
        return [_view(r) for r in sorted(rows, key=lambda r: (order.get(r.key, 99), r.title.lower()))]


def older_uploads(tenant_id: str) -> List[dict]:
    """PDFs added on the old page. The bot still uses them, so the owner must still see them."""
    with use_tenant(tenant_id), SessionLocal() as db:
        ours = select(PolicyRow.snapshot_id).where(PolicyRow.tenant_id == tenant_id)
        rows = db.execute(select(KnowledgeSnapshotRow).where(KnowledgeSnapshotRow.tenant_id == tenant_id)
                          .where(KnowledgeSnapshotRow.status == "ingested")
                          .where(KnowledgeSnapshotRow.id.not_in(ours))).scalars().all()
        return [{"id": r.id, "title": r.filename, "updated": r.created_at.strftime("%d %b").lstrip("0")} for r in rows]


def live_answers(tenant_id: str) -> Dict[str, str]:
    answers: Dict[str, str] = {}
    with use_tenant(tenant_id), SessionLocal() as db:
        for row in db.execute(select(PolicyRow).where(PolicyRow.tenant_id == tenant_id)
                              .where(PolicyRow.snapshot_id != "").where(PolicyRow.key.like("topic:%"))).scalars():
            answers.update(sheet.read_body(_body(db, row))[0])
    return answers


def policy(tenant_id: str, policy_id: str) -> Optional[dict]:
    with use_tenant(tenant_id), SessionLocal() as db:
        row = db.get(PolicyRow, policy_id)
        if row is None or row.tenant_id != tenant_id:
            return None
        versions = db.execute(select(PolicyVersionRow).where(PolicyVersionRow.tenant_id == tenant_id)
                              .where(PolicyVersionRow.policy_id == policy_id)
                              .order_by(PolicyVersionRow.number.desc())).scalars().all()
        return {**_view(row), "body": _body(db, row), "versions": [
            {"number": v.number, "note": v.note, "body": v.body, "when": v.created_at.strftime("%d %b %Y, %H:%M UTC")}
            for v in versions]}


def edit(tenant_id: str, policy_id: str, body: str, note: str = "Edited by you") -> None:
    body = clean.tidy(body)
    if not body:
        raise ValueError("The policy can't be empty. Delete it instead.")
    if len(body) > BODY_MAX:
        raise ValueError("That text is too long. Split it into smaller policies.")
    with use_tenant(tenant_id), SessionLocal() as db:
        row = db.get(PolicyRow, policy_id)
        if row is None or row.tenant_id != tenant_id:
            raise LookupError(policy_id)
        before = sheet.read_body(_body(db, row))[0]
        _save(db, tenant_id, row.key, row.title, row.source, body, note)
        if row.key.startswith("topic:"):
            after = sheet.read_body(body)[0]
            _drop_from_pages(db, tenant_id, {k for k, v in before.items() if after.get(k) != v})
        db.commit()


def _drop_from_pages(db, tenant_id: str, keys: set) -> None:
    """A rule changed: the store page it came from still has the old sentence, so take that out too."""
    if not keys:
        return
    quotes = [quote for row in db.execute(
        select(PolicyImportRow).where(PolicyImportRow.tenant_id == tenant_id)
        .where(PolicyImportRow.status == "done")).scalars()
        for line in json.loads(row.rules) if line["key"] in keys for option in line["options"]
        for quote in _quotes(option)]
    for page in db.execute(select(PolicyRow).where(PolicyRow.tenant_id == tenant_id)
                           .where(PolicyRow.snapshot_id != "").where(PolicyRow.key.like("page:%"))).scalars().all():
        old = _body(db, page)
        new = without(old, quotes)
        if new == old:
            continue
        if new:
            _save(db, tenant_id, page.key, page.title, page.source, new, "Old sentence removed after you changed a rule")
        else:
            _unpublish(db, page)


def restore(tenant_id: str, policy_id: str, number: int) -> None:
    """An older text becomes the newest version; also how a delete is undone."""
    with use_tenant(tenant_id), SessionLocal() as db:
        row = db.get(PolicyRow, policy_id)
        version = _version(db, row, number) if row is not None and row.tenant_id == tenant_id else None
        if version is None:
            raise LookupError(policy_id)
        body = version.body
    edit(tenant_id, policy_id, body, note=f"Version {number} restored")


def remove(tenant_id: str, policy_id: str) -> str:
    """Take it away from the bot at once. The versions stay, so it can be undone."""
    with use_tenant(tenant_id), SessionLocal() as db:
        row = db.get(PolicyRow, policy_id)
        if row is None or row.tenant_id != tenant_id:
            raise LookupError(policy_id)
        _unpublish(db, row)
        db.commit()
        return row.title



# ---- answers typed by the owner ---------------------------------------------------------------

def answer(tenant_id: str, answers: Dict[str, str]) -> int:
    """Rules the owner typed (a missing topic). Merged into what is already live."""
    typed = {k: " ".join(v.split())[:400] for k, v in answers.items() if k in sheet.BY_KEY and (v or "").strip()}
    with use_tenant(tenant_id), SessionLocal() as db:
        for topic in {sheet.topic_of(k) for k in typed}:
            row = _find(db, tenant_id, f"topic:{topic}")
            have, extra = sheet.read_body(_body(db, row)) if row is not None and row.snapshot_id else ({}, "")
            merged = {**have, **{k: v for k, v in typed.items() if sheet.topic_of(k) == topic}}
            _save(db, tenant_id, f"topic:{topic}", sheet.TOPICS[topic], "Typed by you",
                  sheet.topic_body(merged, topic, extra), "Answered by you")
        db.commit()
    return len(typed)


def add_note(tenant_id: str, topic: str, question: str, text: str) -> None:
    """An answer to a shopper's question, kept in the policy the owner picked."""
    text = " ".join((text or "").split())[:800]
    if not text or topic not in sheet.TOPICS:
        raise ValueError("Write an answer and pick a policy.")
    with use_tenant(tenant_id), SessionLocal() as db:
        row = _find(db, tenant_id, f"topic:{topic}")
        old = _body(db, row) if row is not None and row.snapshot_id else ""
        line = f"{' '.join(question.split())[:200]} {text}".strip()
        _save(db, tenant_id, f"topic:{topic}", sheet.TOPICS[topic], "Typed by you",
              (old + "\n" + line).strip(), "Answer added by you")
        db.commit()
