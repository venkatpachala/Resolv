"""Server-side owner sessions (Part 1).

The cookie holds a random token; the database holds only its SHA-256, the owner and the brand.
Logging out, resetting or changing the password revokes the row, so a copied cookie stops working.
Expiry is computed from ``created_at`` and ``TTL_SECONDS`` when the session is read.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select, update

from db.session import SessionLocal
from resolv.auth.tokens import digest, new_token
from resolv.models import OwnerSessionRow

TTL_SECONDS = 12 * 60 * 60


@dataclass(frozen=True)
class Owner:
    owner_id: str
    tenant_id: str
    session_id: str


def start(owner_id: str, tenant_id: str) -> str:
    token = new_token()
    with SessionLocal() as db:
        db.add(OwnerSessionRow(id=digest(token), owner_id=owner_id, tenant_id=tenant_id))
        db.commit()
    return token


def read(token: Optional[str]) -> Optional[Owner]:
    if not token:
        return None
    with SessionLocal() as db:
        row = db.get(OwnerSessionRow, digest(token))
        if row is None or row.revoked_at is not None:
            return None
        if row.created_at + timedelta(seconds=TTL_SECONDS) <= datetime.utcnow():
            return None
        return Owner(row.owner_id, row.tenant_id, row.id)


def end(token: Optional[str]) -> None:
    if not token:
        return
    with SessionLocal() as db:
        db.execute(update(OwnerSessionRow).where(OwnerSessionRow.id == digest(token))
                   .where(OwnerSessionRow.revoked_at.is_(None)).values(revoked_at=datetime.utcnow()))
        db.commit()


def end_all(owner_id: str, *, keep_session_id: str = "") -> int:
    with SessionLocal() as db:
        result = db.execute(update(OwnerSessionRow).where(OwnerSessionRow.owner_id == owner_id)
                            .where(OwnerSessionRow.id != keep_session_id)
                            .where(OwnerSessionRow.revoked_at.is_(None)).values(revoked_at=datetime.utcnow()))
        db.commit()
        return result.rowcount or 0


def active_count(owner_id: str) -> int:
    with SessionLocal() as db:
        rows = db.execute(select(OwnerSessionRow).where(OwnerSessionRow.owner_id == owner_id)
                          .where(OwnerSessionRow.revoked_at.is_(None))).scalars().all()
        cutoff = datetime.utcnow() - timedelta(seconds=TTL_SECONDS)
        return sum(1 for row in rows if row.created_at > cutoff)
