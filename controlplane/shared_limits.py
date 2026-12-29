"""Atomic fixed-window limits shared by multiple API processes."""
import hashlib
import time
from datetime import datetime, timedelta

from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from db.models import RateLimitBucketRow
from db.session import SessionLocal


def allow(key: str, limit: int, window: int = 60) -> bool:
    if limit <= 0:
        return False
    now = int(time.time())
    identity = hashlib.sha256(f"{key}:{now // window}".encode()).hexdigest()
    with SessionLocal() as db:
        insert = postgres_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
        bucket = RateLimitBucketRow.__table__
        claim = insert(bucket).values(
            id=identity, requests=1, expires_at=datetime.utcnow() + timedelta(seconds=window * 2),
        ).on_conflict_do_update(
            index_elements=[bucket.c.id],
            set_={"requests": bucket.c.requests + 1},
            where=bucket.c.requests < limit,
        )
        accepted = db.execute(claim).rowcount == 1
        db.commit()
        return accepted
