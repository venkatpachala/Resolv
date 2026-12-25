"""The background worker as threads inside the web process, for hosts with no separate worker (Render
free). Same jobs as controlplane.worker, without loading the whole app a second time."""
from __future__ import annotations

import uuid
from datetime import datetime
from threading import Event, Thread

from sqlalchemy import delete, select

from controlplane.outbox import drain
from db.models import RateLimitBucketRow, TenantAccountRow, WorkerHeartbeatRow
from db.session import SessionLocal
from observability.logging import get_logger

logger = get_logger("resolv.worker")
_threads: list[Thread] = []
_stop = Event()


def _beat(instance: str) -> None:
    with SessionLocal() as db:
        row = db.get(WorkerHeartbeatRow, instance)
        if row is None:
            db.add(WorkerHeartbeatRow(id=instance))
        else:
            row.updated_at = datetime.utcnow()
        db.commit()


def _work() -> None:
    with SessionLocal() as db:
        db.execute(delete(RateLimitBucketRow).where(RateLimitBucketRow.expires_at < datetime.utcnow()))
        db.commit()
        tenants = list(db.execute(select(TenantAccountRow.id)).scalars())
    for tenant in tenants:
        drain(tenant)


def _every(seconds: float, job, *args) -> None:
    while not _stop.is_set():
        try:
            job(*args)
        except Exception as exc:  # one bad round must not end the worker
            logger.error("worker %s failed: %s", job.__name__, type(exc).__name__)
        _stop.wait(seconds)


def start() -> None:
    if running():
        return
    _stop.clear()
    _threads[:] = [Thread(target=_every, args=(10, _beat, uuid.uuid4().hex), daemon=True, name="worker-beat"),
                   Thread(target=_every, args=(5, _work), daemon=True, name="worker-jobs")]
    for thread in _threads:
        thread.start()


def stop() -> None:
    _stop.set()
    for thread in _threads:
        thread.join(timeout=10)


def running() -> bool:
    return any(thread.is_alive() for thread in _threads)
