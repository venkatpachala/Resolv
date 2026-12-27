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


AUTH_EMAIL_KINDS = frozenset({"signup_verification", "password_reset", "password_changed"})


def enqueue_auth_email(db, *, tenant_id: str, key: str, kind: str, to: str,
                       subject: str, text: str, expires_at: datetime) -> None:
    """Seal authentication mail and persist it in the caller's transaction."""
    from controlplane.mail import MailConfigurationError, auth_mail_settings, synthetic_mailbox
    from controlplane.provenance import current, provenance_scope
    from controlplane.vault import seal
    from identity.registration import REGISTRATION_SCOPE

    settings = auth_mail_settings()
    if current() == "TEST" or settings.mode == "disabled":
        raise MailConfigurationError("Authentication email is unavailable")
    if settings.mode in {"capture", "smtp_sink"} and not synthetic_mailbox(to):
        raise MailConfigurationError("Synthetic mail requires a .test recipient")
    if kind not in AUTH_EMAIL_KINDS or ((kind == "signup_verification") != (tenant_id == REGISTRATION_SCOPE)):
        raise MailConfigurationError("Authentication email scope is invalid")
    try:
        sealed = seal(text)
    except ValueError:
        raise MailConfigurationError("Authentication email encryption is unavailable") from None
    payload = {"to": to, "subject": subject, "sealed_text": sealed, "delivery_mode": settings.mode,
               "expires_at": expires_at.isoformat()}
    with provenance_scope("LIVE"):
        db.add(OutboxRow(id=uuid.uuid4().hex, tenant_id=tenant_id, dedup_key=key,
                         kind=kind, payload_json=payload))
        db.flush()


def _auth_email_eligible(db, kind, dedup_key, tenant_id, payload):
    from db.models import OwnerAccountRow, PasswordResetRow
    from identity.registration import REGISTRATION_SCOPE, verification_eligible
    from identity.security_sessions import credential, digest

    try:
        expired = datetime.fromisoformat(payload["expires_at"]) <= datetime.utcnow()
    except (KeyError, TypeError, ValueError):
        return False
    if expired:
        return False
    if kind == "signup_verification":
        return tenant_id == REGISTRATION_SCOPE and verification_eligible(db, dedup_key)
    if tenant_id == REGISTRATION_SCOPE:
        return False
    if kind == "password_reset":
        reset = db.get(PasswordResetRow, dedup_key.removeprefix("password-reset:"))
        account = db.get(OwnerAccountRow, reset.account_id) if reset else None
        return bool(reset and account and account.tenant_id == tenant_id and account.email == payload.get("to")
                    and not reset.used_at and reset.expires_at > datetime.utcnow()
                    and reset.credential_digest == digest(account.password_hash)
                    and credential("owner", account.id, db))
    account_id = dedup_key.split(":", 2)[1] if dedup_key.startswith("password-changed:") else ""
    account = db.get(OwnerAccountRow, account_id) if account_id else None
    return bool(account and account.tenant_id == tenant_id and account.email == payload.get("to"))


def _purge_expired_auth_email(db, tenant_id: str) -> None:
    from sqlalchemy import update

    query = select(OutboxRow.id).where(
        OutboxRow.tenant_id == tenant_id, OutboxRow.kind.in_(AUTH_EMAIL_KINDS),
        OutboxRow.status == "pending",
        OutboxRow.payload_json["expires_at"].as_string() <= datetime.utcnow().isoformat(),
    ).order_by(OutboxRow.created_at).limit(100)
    db.execute(update(OutboxRow).where(OutboxRow.id.in_(query), OutboxRow.status == "pending")
               .values(payload_json={}, status="dead", last_error="auth_message_expired"))


def _send_auth_job(job_id, tenant_id, settings, lease):
    from controlplane.mail import MailDeliveryError, send_auth_email
    from controlplane.provenance import provenance_scope
    from db.models import ExecutionLeaseRow

    with SessionLocal() as db:
        job = db.get(OutboxRow, job_id)
        if (job is None or job.status != "pending" or job.provenance != "LIVE"
                or job.tenant_id != tenant_id or job.available_at > datetime.utcnow()):
            return False
        kind, payload = job.kind, dict(job.payload_json)
        eligible = (payload.get("delivery_mode") == settings.mode
                    and _auth_email_eligible(db, kind, job.dedup_key, tenant_id, payload))

    failure = None
    accepted = None
    if eligible:
        try:
            with provenance_scope("LIVE"):
                accepted = send_auth_email(settings, to=payload["to"], subject=payload["subject"],
                                           sealed_text=payload["sealed_text"], job_id=job_id, kind=kind)
        except MailDeliveryError as exc:
            failure = exc
        except (KeyError, TypeError, ValueError):
            failure = MailDeliveryError("notification_invalid", retryable=False)
    else:
        failure = MailDeliveryError("auth_message_obsolete", retryable=False)

    with SessionLocal() as db:
        # Fence settlement in the same transaction. Consumption or resend can
        # retire a job while the transport is in flight. Preserve that state.
        db.info["execution_lease_internal"] = True
        current_lease = db.execute(select(ExecutionLeaseRow.id).where(
            ExecutionLeaseRow.id == lease.key, ExecutionLeaseRow.owner == lease.owner,
            ExecutionLeaseRow.expires_at > datetime.utcnow(),
        ).with_for_update()).scalar_one_or_none()
        if current_lease is None:
            return False
        row = db.execute(select(OutboxRow).where(OutboxRow.id == job_id,
                                                 OutboxRow.status == "pending").with_for_update()).scalar_one_or_none()
        if row is None:
            return False
        row.attempts += int(eligible)
        row.last_error = failure.code if failure else None
        if failure and failure.retryable and row.attempts < 6:
            delay = max(5 * 2 ** row.attempts, failure.retry_after or 0)
            row.available_at = datetime.utcnow() + timedelta(seconds=min(3600, delay))
        else:
            row.status = "dead" if failure else accepted
            row.payload_json = {}
        db.commit()
    return accepted is not None


def drain(tenant_id: str, limit: int = 20) -> int:
    from controlplane.provenance import current, provenance_scope
    if current() == "TEST":
        return 0
    from workflows.lease import ExecutionLease
    from controlplane.tenant_context import use_tenant
    from controlplane.mail import auth_mail_settings
    settings = auth_mail_settings()
    transport_active = settings.mode not in {"disabled", "capture"}
    completed = 0
    with use_tenant(tenant_id):
        with SessionLocal() as cleanup:
            _purge_expired_auth_email(cleanup, tenant_id)
            cleanup.commit()
        with SessionLocal() as db:
            query = select(OutboxRow.id, OutboxRow.kind).where(
                OutboxRow.tenant_id == tenant_id, OutboxRow.status == "pending",
                OutboxRow.provenance == "LIVE", OutboxRow.available_at <= datetime.utcnow(),
            )
            if not transport_active:
                query = query.where(OutboxRow.kind.not_in(AUTH_EMAIL_KINDS))
            jobs = db.execute(query.order_by(OutboxRow.created_at, OutboxRow.id).limit(limit)).all()
        for job_id, job_kind in jobs:
            with ExecutionLease("job:" + job_id, SessionLocal) as lease:
                if not lease.acquired:
                    continue
                if job_kind in AUTH_EMAIL_KINDS:
                    completed += _send_auth_job(job_id, tenant_id, settings, lease)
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
                        job.available_at = datetime.utcnow() + timedelta(seconds=min(3600, 2 ** job.attempts * 5))
                    else:
                        job.status = "delivered"
                        completed += 1
                    db.commit()
    return completed
