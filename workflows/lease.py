"""Database execution leases shared across API processes and recovery workers."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from threading import Event, Thread

from sqlalchemy import delete, update, select
from sqlalchemy.exc import IntegrityError
from db.models import ExecutionLeaseRow


class ExecutionLease:
    def __init__(self, key: str, session_factory, ttl: int = 120):
        self.key, self.session_factory, self.ttl = key, session_factory, ttl
        self.owner = uuid.uuid4().hex
        self.acquired = False
        self.stop = Event()
        self.thread = None

    def __enter__(self):
        now = datetime.utcnow()
        with self.session_factory() as db:
            db.info['execution_lease_internal'] = True
            changed = db.execute(update(ExecutionLeaseRow).where(
                ExecutionLeaseRow.id == self.key, ExecutionLeaseRow.expires_at < now)
                .values(owner=self.owner, expires_at=now + timedelta(seconds=self.ttl))).rowcount
            if not changed:
                db.add(ExecutionLeaseRow(id=self.key, owner=self.owner, expires_at=now + timedelta(seconds=self.ttl)))
            try:
                db.commit()
                self.acquired = True
            except IntegrityError:
                db.rollback()
        if self.acquired:
            self.thread = Thread(target=self._heartbeat, daemon=True)
            self.thread.start()
        return self

    def _heartbeat(self):
        while not self.stop.wait(self.ttl / 3):
            try:
                with self.session_factory() as db:
                    db.info['execution_lease_internal'] = True
                    changed = db.execute(update(ExecutionLeaseRow).where(
                        ExecutionLeaseRow.id == self.key, ExecutionLeaseRow.owner == self.owner,
                        ExecutionLeaseRow.expires_at > datetime.utcnow())
                        .values(expires_at=datetime.utcnow() + timedelta(seconds=self.ttl))).rowcount
                    db.commit()
                    if not changed:
                        return
            except Exception:
                return  # assert_owned prevents subsequent commits by a stale runner.

    def assert_owned(self):
        with self.session_factory() as db:
            owner = db.execute(select(ExecutionLeaseRow.owner).where(
                ExecutionLeaseRow.id == self.key, ExecutionLeaseRow.expires_at > datetime.utcnow())).scalar_one_or_none()
        if owner != self.owner:
            raise RuntimeError("execution lease lost; recovery required")

    def __exit__(self, *args):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=2)
        if self.acquired:
            with self.session_factory() as db:
                db.info['execution_lease_internal'] = True
                db.execute(delete(ExecutionLeaseRow).where(ExecutionLeaseRow.id == self.key, ExecutionLeaseRow.owner == self.owner))
                db.commit()


# Independent resumed workflows have no HTTP turn context. Their writes still
# require a lease and fresh persisted owner inside the protected transaction.
from contextvars import ContextVar
from contextlib import contextmanager
_workflow_fence = ContextVar('workflow_execution_fence', default=None)


def current_workflow_fence():
    return _workflow_fence.get()


class WorkflowFence:
    def __init__(self, lease, ctx, run_id, factory):
        self.lease,self.ctx,self.run_id,self.factory=lease,ctx,run_id,factory
        self.case_revision=None;self.verification=None;self.own_resolved=False
        self.stopped=False

    def fence(self, db):
        from db.models import TenantAccountRow,CaseRow,OperatorCaseRow,WorkflowRunRow
        def deny():
            self.stopped=True
            raise RuntimeError('workflow execution authority changed; recovery required')
        if self.stopped:deny()
        tenant=db.execute(select(TenantAccountRow.killed_at).where(TenantAccountRow.id==self.ctx.tenant_id).with_for_update()).first()
        if tenant and tenant.killed_at is not None:deny()
        lease=db.execute(select(ExecutionLeaseRow.owner,ExecutionLeaseRow.expires_at).where(ExecutionLeaseRow.id==self.lease.key).with_for_update()).first()
        if not lease or lease.owner!=self.lease.owner or lease.expires_at<=datetime.utcnow():deny()
        case=db.execute(select(CaseRow.tenant_id,CaseRow.customer_id,CaseRow.updated_at,CaseRow.auth_level,CaseRow.order_id,CaseRow.status).where(CaseRow.case_id==self.ctx.case_id).with_for_update()).first()
        if not case or case.tenant_id!=self.ctx.tenant_id or case.customer_id!=self.ctx.customer_id:deny()
        owner=db.execute(select(OperatorCaseRow.human_owned,OperatorCaseRow.resolved).where(OperatorCaseRow.id==self.ctx.case_id)).first()
        if owner and (owner.human_owned or owner.resolved):deny()
        if case.status=='resolved' and not self.own_resolved:deny()
        if self.case_revision is None:
            self.case_revision=case.updated_at
            self.verification=(case.auth_level,case.order_id)
        elif case.updated_at!=self.case_revision or (case.auth_level,case.order_id)!=self.verification:deny()
        run=db.execute(select(WorkflowRunRow.status,WorkflowRunRow.tenant_id,WorkflowRunRow.case_id).where(WorkflowRunRow.id==self.run_id).with_for_update()).first()
        if not run or run.status=='cancelled' or run.tenant_id!=self.ctx.tenant_id or run.case_id!=self.ctx.case_id:deny()

    def check(self):
        with self.factory() as db:self.fence(db)


@contextmanager
def workflow_execution_fence(lease, ctx, run_id, factory):
    value=WorkflowFence(lease,ctx,run_id,factory)
    value.check()
    token=_workflow_fence.set(value)
    try:yield value
    finally:_workflow_fence.reset(token)
