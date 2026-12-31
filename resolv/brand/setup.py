"""Setup progress, widget wording, and the six-topic coverage shown across the console."""
from __future__ import annotations

from datetime import datetime
from typing import List

from controlplane.tenant_context import use_tenant
from db.session import SessionLocal
from resolv.models import SetupRow

# The design's six topics. A damaged-item rule counts towards Returns.
SIX = [("Returns", ("returns", "damaged")), ("Refunds", ("refunds",)), ("Shipping", ("shipping",)),
       ("Cancellation", ("cancellation",)), ("Exchange", ("exchange",)), ("Contact", ("contact",))]


def load(tenant_id: str) -> dict:
    with use_tenant(tenant_id), SessionLocal() as db:
        row = db.get(SetupRow, tenant_id)
        return {"tested": bool(row and row.tested_at), "installed": bool(row and row.installed_at),
                "greeting": (row.greeting if row else "") or "Hi! Questions about your order?",
                "position": (row.position if row else "") or "right", "dismissed": (row.dismissed if row else "") or "[]"}


def save(tenant_id: str, *, tested: bool = False, installed: bool = False, **values) -> None:
    with use_tenant(tenant_id), SessionLocal() as db:
        row = db.get(SetupRow, tenant_id) or SetupRow(tenant_id=tenant_id)
        if tested:
            row.tested_at = datetime.utcnow()
        if installed:
            row.installed_at = datetime.utcnow()
        for key, value in values.items():
            setattr(row, key, value)
        db.merge(row)
        db.commit()


def coverage(tenant_id: str) -> List[dict]:
    from resolv.knowledge import store
    from resolv.knowledge.check import coverage as by_topic

    covered = by_topic(store.live_answers(tenant_id))
    return [{"title": title, "topic": topics[0], "ok": any(covered.get(t) for t in topics)} for title, topics in SIX]
