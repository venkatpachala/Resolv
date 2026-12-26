"""Durable jobs. Creation can share the business transaction; retries cannot redo it."""
from __future__ import annotations
import uuid
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from db.models import OutboxRow
from db.session import SessionLocal


def enqueue(db, *, tenant_id: str, key: str, kind: str, payload: dict) -> None:
    from controlplane.provenance import current
    payload = dict(payload)
    from db.models import WorkflowRunRow, CaseRow
    parent = db.get(WorkflowRunRow, payload.get("run_id")) if payload.get("run_id") else db.get(CaseRow, payload.get("case_id")) if payload.get("case_id") else None
    value = parent.provenance if parent is not None else current()
    if value == "TEST":
        return
    payload["provenance"] = value
    if db.execute(select(OutboxRow.id).where(OutboxRow.dedup_key == key)).scalar_one_or_none():
        return
    # A nested transaction contains a simultaneous unique-key race.
    try:
        with db.begin_nested():
            db.add(OutboxRow(id=uuid.uuid4().hex, tenant_id=tenant_id, dedup_key=key,
                             kind=kind, payload_json=payload))
            db.flush()
    except IntegrityError:
        pass


def drain(tenant_id: str, limit: int = 20) -> int:
    from controlplane.provenance import current, provenance_scope
    if current() == "TEST":
        return 0
    from workflows.lease import ExecutionLease
    from controlplane.tenant_context import use_tenant
    completed = 0
    with use_tenant(tenant_id):
        with SessionLocal() as cleanup:
            expired=cleanup.execute(select(OutboxRow).where(OutboxRow.tenant_id==tenant_id,
                OutboxRow.kind=='password_reset',OutboxRow.payload_json['expires_at'].as_string()<=datetime.utcnow().isoformat()).limit(100)).scalars().all()
            for row in expired:
                row.payload_json={};row.status='dead';row.last_error='reset_expired'
            cleanup.commit()
        with SessionLocal() as db:
            ids = list(db.execute(select(OutboxRow.id).where(OutboxRow.tenant_id == tenant_id,
                OutboxRow.status == "pending", OutboxRow.provenance == "LIVE", OutboxRow.available_at <= datetime.utcnow())
                .order_by(OutboxRow.created_at).limit(limit)).scalars())
        for job_id in ids:
            with ExecutionLease("job:" + job_id, SessionLocal) as lease:
                if not lease.acquired:
                    continue
                with SessionLocal() as db:
                    job = db.get(OutboxRow, job_id)
                    if job is None or job.status != "pending":
                        continue
                    kind, payload = job.kind, dict(job.payload_json)
                    from db.models import WorkflowRunRow, CaseRow
                    parent_key = payload.get("run_id") or payload.get("case_id")
                    parent = db.get(WorkflowRunRow, payload["run_id"]) if payload.get("run_id") else db.get(CaseRow, payload["case_id"]) if payload.get("case_id") else None
                    if parent_key and (parent is None or parent.tenant_id != job.tenant_id or parent.provenance != "LIVE"):
                        job.status = "held"
                        job.last_error = "parent_provenance_unqualified"
                        db.commit()
                        continue
                    payload.pop("provenance", None)
                failure = None
                try:
                    if kind == "workflow.resume":
                        from workflows.engine import WorkflowEngine
                        result = WorkflowEngine().resume(payload["run_id"])
                        if result.status in {"running", "retrying", "pending"}:
                            raise RuntimeError("workflow remains in flight")
                    elif kind == "webhook":
                        from controlplane.webhooks import send_delivery
                        send_delivery(payload, tenant_id=tenant_id, event_id=job_id)
                    elif kind == "workflow.cancel":
                        from workflows.approvals import _cancel_run
                        _cancel_run(SessionLocal, payload["run_id"], payload["case_id"])
                    elif kind == "password_reset":
                        from db.models import PasswordResetRow, OwnerAccountRow
                        from identity.security_sessions import digest
                        from controlplane.mail import send_email
                        with SessionLocal() as reset_db:
                            reset=reset_db.get(PasswordResetRow,job.dedup_key.removeprefix('password-reset:'))
                            account=reset_db.get(OwnerAccountRow,reset.account_id) if reset else None
                            eligible=bool(reset and account and not reset.used_at and reset.expires_at>datetime.utcnow() and reset.credential_digest==digest(account.password_hash))
                        if eligible:
                            with provenance_scope('LIVE'):
                                send_email(to=payload['to'],subject=payload['subject'],sealed_text=payload['sealed_text'])
                        else:
                            with SessionLocal() as expired_db:
                                expired=expired_db.get(OutboxRow,job_id);expired.payload_json={};expired.status='dead';expired.last_error='reset_expired';expired_db.commit()
                            continue
                    elif kind == "email":
                        from controlplane.mail import send_email
                        payload.pop("case_id", None)
                        with provenance_scope("LIVE"):
                            send_email(**payload)
                    else:
                        raise ValueError("unknown job kind")
                except Exception as exc:
                    failure = type(exc).__name__  # no provider response/secrets in job errors
                lease.assert_owned()
                with SessionLocal() as db:
                    job = db.get(OutboxRow, job_id)
                    job.attempts += 1
                    job.last_error = failure
                    if failure:
                        job.status = "dead" if job.attempts >= 6 else "pending"
                        if kind == "password_reset" and job.status=="dead": job.payload_json={}
                        job.available_at = datetime.utcnow() + timedelta(seconds=min(3600, 2 ** job.attempts * 5))
                    else:
                        job.status = "delivered"
                        if kind == "password_reset": job.payload_json={}
                        completed += 1
                    db.commit()
    return completed
