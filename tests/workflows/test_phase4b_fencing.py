"""Independent worker lease/authority checks use actual workflow persistence."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Event
import pytest
from sqlalchemy import select
from db.models import (
    CaseRow,
    OperatorCaseRow,
    ExecutionLeaseRow,
    WorkflowRunRow,
    WorkflowStepRow,
    TenantAccountRow,
)
from db.session import SessionLocal


@pytest.mark.parametrize(
    "change",
    ["takeover", "lease_loss", "cancelled", "verification", "case_revision", "pause"],
)
def test_worker_late_provider_response_cannot_save_stale_step(
    world, refund_ctx, change
):
    started, release = Event(), Event()
    original = world["tools"].get_order

    def slow(params):
        started.set()
        assert release.wait(5)
        return original(params)

    world["tools"].get_order = slow
    with ThreadPoolExecutor(max_workers=1) as pool:
        from common.concurrency import submit_with_context

        future = submit_with_context(
            pool, world["engine"].start, "refund", refund_ctx()
        )
        assert started.wait(5)
        with SessionLocal() as db:
            run = db.scalar(
                select(WorkflowRunRow).where(
                    WorkflowRunRow.case_id == world["case"].case_id
                )
            )
            run_id = run.id
            if change == "takeover":
                db.add(
                    OperatorCaseRow(
                        id=world["case"].case_id,
                        tenant_id=world["tenant_id"],
                        human_owned=True,
                    )
                )
            elif change == "lease_loss":
                db.get(ExecutionLeaseRow, run_id).owner = "synthetic_new_owner"
            elif change == "cancelled":
                run.status = "cancelled"
            elif change == "verification":
                db.get(CaseRow, world["case"].case_id).auth_level = "verified"
            elif change == "case_revision":
                db.get(CaseRow, world["case"].case_id).updated_at = datetime.utcnow()
            elif change == "pause":
                tenant = db.get(TenantAccountRow, world["tenant_id"])
                if tenant:
                    tenant.killed_at = datetime.utcnow()
                else:
                    db.add(
                        TenantAccountRow(
                            id=world["tenant_id"], killed_at=datetime.utcnow()
                        )
                    )
            db.commit()
        release.set()
        with pytest.raises(RuntimeError):
            future.result(timeout=5)
    assert world["tools"].stripe_calls == 0
    with SessionLocal() as db:
        step = db.scalar(
            select(WorkflowStepRow).where(
                WorkflowStepRow.run_id == run_id,
                WorkflowStepRow.step_name == "fetch_order",
            )
        )
        assert step is None or step.status != "success"
        if change == "cancelled":
            assert db.get(WorkflowRunRow, run_id).status == "cancelled"


def test_worker_interruption_before_step_save_can_resume(
    world, refund_ctx, monkeypatch
):
    engine = world["engine"]
    original = engine._save_step
    stopped = []

    def interrupt(run, index, name, attempt, result):
        if name == "fetch_order" and not stopped:
            stopped.append(True)
            raise RuntimeError("Synthetic process interruption before step commit")
        return original(run, index, name, attempt, result)

    monkeypatch.setattr(engine, "_save_step", interrupt)
    with pytest.raises(RuntimeError, match="Synthetic process interruption"):
        engine.start("refund", refund_ctx(amount=2500))
    with SessionLocal() as db:
        run_id = db.scalar(
            select(WorkflowRunRow.id).where(
                WorkflowRunRow.case_id == world["case"].case_id
            )
        )
    result = engine.resume(run_id)
    assert result.status == "waiting_approval"
    assert world["tools"].stripe_calls == 0
    with SessionLocal() as db:
        rows = db.scalars(
            select(WorkflowStepRow).where(
                WorkflowStepRow.run_id == run_id,
                WorkflowStepRow.step_name == "fetch_order",
            )
        ).all()
        assert len(rows) == 1 and rows[0].status == "success"
