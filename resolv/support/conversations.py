"""The owner's view of shopper conversations, read from the legacy case tables. Test chats are left out."""
from __future__ import annotations

import json
from datetime import datetime
from typing import List, Optional

from sqlalchemy import select

from controlplane.tenant_context import use_tenant
from db.models import CaseRow, InteractionRow, MessageRow
from db.session import SessionLocal

TEST_CUSTOMER = "sandbox"


def _ago(when: datetime) -> str:
    minutes = max(0, int((datetime.utcnow() - when).total_seconds() // 60))
    if minutes < 60:
        return f"{minutes}m"
    if minutes < 1440:
        return f"{minutes // 60}h"
    return when.strftime("%d %b").lstrip("0")


def _bucket(case: CaseRow) -> str:
    if case.status == "resolved":
        return "resolved"
    return "needs" if case.escalated else "bot"


def cases(tenant_id: str, limit: int = 100) -> List[dict]:
    with use_tenant(tenant_id), SessionLocal() as db:
        rows = db.execute(select(CaseRow).where(CaseRow.tenant_id == tenant_id)
                          .where(CaseRow.customer_id != TEST_CUSTOMER)
                          .order_by(CaseRow.updated_at.desc()).limit(limit)).scalars().all()
        out = []
        for case in rows:
            first = db.execute(select(MessageRow).where(MessageRow.case_id == case.case_id)
                               .where(MessageRow.role == "user").order_by(MessageRow.id).limit(1)).scalar_one_or_none()
            out.append({"id": case.case_id, "who": case.customer_id, "initial": (case.customer_id[:1] or "?").upper(),
                        "title": (first.content if first else case.issue_type or "Conversation")[:90],
                        "when": _ago(case.updated_at), "bucket": _bucket(case), "order": case.order_id or "",
                        "why": case.escalation_reason or "", "today": case.created_at.date() == datetime.utcnow().date(),
                        "escalated": case.escalated})
        return out


def messages(tenant_id: str, case_id: str) -> List[dict]:
    with use_tenant(tenant_id), SessionLocal() as db:
        case = db.get(CaseRow, case_id)
        if case is None or case.tenant_id != tenant_id:
            return []
        rows = db.execute(select(MessageRow).where(MessageRow.case_id == case_id).order_by(MessageRow.id)).scalars()
        return [{"role": r.role, "text": r.content, "time": r.created_at.strftime("%H:%M")} for r in rows]


def set_resolved(tenant_id: str, case_id: str, resolved: bool) -> bool:
    with use_tenant(tenant_id), SessionLocal() as db:
        case = db.get(CaseRow, case_id)
        if case is None or case.tenant_id != tenant_id:
            return False
        case.status = "resolved" if resolved else "open"
        db.commit()
        return True


def unanswered(tenant_id: str, dismissed: str = "[]") -> List[dict]:
    """Questions the bot had to hand to a person, most asked first."""
    skip = set(json.loads(dismissed))
    with use_tenant(tenant_id), SessionLocal() as db:
        rows = db.execute(select(InteractionRow).where(InteractionRow.tenant_id == tenant_id)
                          .where(InteractionRow.customer_id != TEST_CUSTOMER).where(InteractionRow.escalated.is_(True))
                          .order_by(InteractionRow.created_at.desc()).limit(500)).scalars().all()
    found: dict = {}
    for row in rows:
        text = " ".join((row.message or "").split())[:200]
        if not text or text.lower() in skip:
            continue
        item = found.setdefault(text.lower(), {"question": text, "times": 0, "last": _ago(row.created_at)})
        item["times"] += 1
    return sorted(found.values(), key=lambda i: -i["times"])


def case_exists(tenant_id: str, case_id: str) -> Optional[dict]:
    return next((c for c in cases(tenant_id) if c["id"] == case_id), None)
