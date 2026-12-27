"""Trusted per-turn snapshots, cooperative cancellation, and short fenced writes."""

from __future__ import annotations
import asyncio
import os
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from threading import Event, Lock
from types import MappingProxyType
from typing import Mapping, Any

_current = ContextVar("chat_turn_execution", default=None)


def immutable(value):
    if isinstance(value, dict):
        return MappingProxyType({k: immutable(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(immutable(v) for v in value)
    return value


@dataclass(frozen=True)
class CapabilitySnapshot:
    id: str
    tenant_id: str
    customer_ref: str
    provenance: str
    expires_at: datetime


@dataclass(frozen=True)
class TurnContext:
    turn_id: str
    request_id: str
    tenant_id: str
    customer_id: str
    capability_id: str
    provenance: str
    deadline: float
    lease_key: str
    lease_owner: str
    authority: Any = None
    memory_session_id: str | None = None
    case_id: str | None = None
    case_lease_key: str | None = None
    case_lease_owner: str | None = None
    tenant_configuration: Mapping[str, Any] | None = None
    history: tuple = ()
    knowledge_versions: tuple = ()


class TurnStopped(Exception):
    def __init__(self, reason="execution cancelled", status=409):
        super().__init__(reason)
        self.status = status


def execution_deadline():
    seconds = float(os.getenv("CHAT_EXECUTION_TIMEOUT_SECONDS", "60"))
    if not 0.1 <= seconds <= 300:
        raise ValueError("CHAT_EXECUTION_TIMEOUT_SECONDS must be between .1 and 300")
    return time.monotonic() + seconds


def current_turn():
    return _current.get()


def checkpoint(stage="runtime"):
    turn = current_turn()
    if turn:
        turn.checkpoint(stage)


class TurnExecution:
    def __init__(self, context, cancellation=None):
        self.context = context
        self.cancelled = cancellation or Event()
        self.reason = "execution cancelled"
        self.reason_lock = Lock()
        self.status = 409
        self.db = None
        self.case_lease = None
        self.case_revision = None
        self.verification = None
        self.required_verified_orders = ()
        self.allow_human = False
        self.own_resolved = False
        self.committed = False
        self.stages = {}

    def cancel(self, reason="execution cancelled", status=409):
        # First observed cause is retained; cancellation is irreversible.
        with self.reason_lock:
            if not self.cancelled.is_set():
                self.reason, self.status = reason, status
            self.cancelled.set()

    def checkpoint(self, stage="runtime"):
        if time.monotonic() >= self.context.deadline:
            self.cancel("execution deadline exceeded", 504)
        if self.cancelled.is_set():
            raise TurnStopped(self.reason, self.status)

    @contextmanager
    def activate(self):
        token = _current.set(self)
        try:
            yield self
        finally:
            _current.reset(token)

    def attach_case(self, session, case):
        self.checkpoint("case admission")
        from workflows.lease import ExecutionLease
        from db.session import SessionLocal

        lease = ExecutionLease("chat-case:" + case.case_id, SessionLocal)
        lease.__enter__()
        if not lease.acquired:
            lease.__exit__(None, None, None)
            self.cancel("a message is already processing for this conversation")
            self.checkpoint("case admission")
        self.case_lease = lease
        self.context = replace(
            self.context,
            memory_session_id=session.session_id,
            case_id=case.case_id,
            case_lease_key=lease.key,
            case_lease_owner=lease.owner,
        )

    def hydrate(self, session, case, configuration, history):
        self.checkpoint("context")
        self.context = replace(
            self.context,
            memory_session_id=session.session_id,
            case_id=case.case_id,
            tenant_configuration=immutable(configuration),
            history=immutable(history[-6:]),
        )
        self.verification = (
            getattr(case, "auth_level", "anonymous"),
            case.order_id,
            tuple(
                sorted(
                    str(v)
                    for v in (case.tool_results_summary or {}).get(
                        "verified_order_ids", []
                    )
                )
            ),
            bool((case.tool_results_summary or {}).get("ownership_checked")),
        )

    def capture_authority(self):
        from db.session import SessionLocal
        from db.models import CaseRow
        from sqlalchemy import select

        with SessionLocal() as db:
            case = db.scalar(
                select(CaseRow).where(CaseRow.case_id == self.context.case_id)
            )
            if case is None:
                self.cancel("case unavailable")
            else:
                self.case_revision = case.updated_at
        self.checkpoint("graph")

    def fence(self, db):
        """Lock authority and lease in the SAME transaction as protected writes.

        PostgreSQL serializes takeover on CaseRow, pause on TenantAccountRow,
        and capability deletion/expiry changes on CustomerSessionRow. Locks
        never span a provider wait. SQLite is only development qualification.
        """
        from sqlalchemy import select
        from db.models import (
            TenantAccountRow,
            CustomerSessionRow,
            ExecutionLeaseRow,
            CaseRow,
            OperatorCaseRow,
            PlatformTenantRow,
        )

        self.checkpoint("persistence")
        c = self.context
        tenant = db.execute(
            select(TenantAccountRow.killed_at)
            .where(TenantAccountRow.id == c.tenant_id)
            .with_for_update()
        ).first()
        if tenant is not None and tenant.killed_at is not None:
            self.cancel("Brand is paused", 403)
        authority = c.authority
        if authority is not None:
            if authority.tenant_id != c.tenant_id:
                self.cancel("credential tenant changed", 403)
            if authority.credential_domain == "owner":
                from db.models import OwnerAccountRow, SecuritySessionRow, AuthLockRow
                from identity.security_sessions import digest

                account = db.execute(
                    select(OwnerAccountRow.tenant_id, OwnerAccountRow.password_hash)
                    .where(OwnerAccountRow.id == authority.actor_id)
                    .with_for_update()
                ).first()
                owner = db.execute(
                    select(
                        SecuritySessionRow.domain,
                        SecuritySessionRow.actor_id,
                        SecuritySessionRow.tenant_id,
                        SecuritySessionRow.credential_digest,
                        SecuritySessionRow.expires_at,
                        SecuritySessionRow.last_seen_at,
                        SecuritySessionRow.revoked_at,
                    )
                    .where(SecuritySessionRow.id == authority.session_identity)
                    .with_for_update()
                ).first()
                disabled = db.execute(
                    select(AuthLockRow.disabled)
                    .where(
                        AuthLockRow.id == digest("disabled:owner:" + authority.actor_id)
                    )
                    .with_for_update()
                ).scalar_one_or_none()
                if (
                    not account
                    or not owner
                    or account.tenant_id != c.tenant_id
                    or owner.tenant_id != c.tenant_id
                    or owner.actor_id != authority.actor_id
                    or owner.domain != "owner"
                    or owner.revoked_at
                    or owner.expires_at <= datetime.utcnow()
                    or owner.last_seen_at <= datetime.utcnow() - timedelta(minutes=30)
                    or disabled
                    or owner.credential_digest != digest(account.password_hash)
                ):
                    self.cancel("Owner session required", 401)
            elif authority.credential_domain == "api_key":
                from db.models import ApiKeyRow

                key = db.execute(
                    select(
                        ApiKeyRow.tenant_id,
                        ApiKeyRow.revoked_at,
                        ApiKeyRow.role,
                        ApiKeyRow.mode,
                    )
                    .where(ApiKeyRow.id == authority.session_identity)
                    .with_for_update()
                ).first()
                if (
                    not key
                    or key.revoked_at
                    or key.tenant_id != c.tenant_id
                    or key.role != authority.role
                    or "key_mode:" + key.mode not in authority.authorized_capabilities
                ):
                    self.cancel("API credential authority changed", 401)
            else:
                self.cancel("unsupported credential domain", 403)
        cap = db.execute(
            select(
                CustomerSessionRow.expires_at,
                CustomerSessionRow.tenant_id,
                CustomerSessionRow.customer_ref,
                CustomerSessionRow.provenance,
            )
            .where(CustomerSessionRow.id == c.capability_id)
            .with_for_update()
        ).first()
        if (
            cap is None
            or cap.expires_at <= datetime.utcnow()
            or cap.tenant_id != c.tenant_id
            or cap.customer_ref != c.customer_id
        ):
            self.cancel("session required", 401)
        elif cap.provenance != c.provenance:
            self.cancel("session provenance changed", 403)
        lease = db.execute(
            select(ExecutionLeaseRow.owner, ExecutionLeaseRow.expires_at)
            .where(ExecutionLeaseRow.id == c.lease_key)
            .with_for_update()
        ).first()
        if (
            lease is None
            or lease.owner != c.lease_owner
            or lease.expires_at <= datetime.utcnow()
        ):
            self.cancel("execution lease lost")
        if c.case_lease_key:
            case_lease = db.execute(
                select(ExecutionLeaseRow.owner, ExecutionLeaseRow.expires_at)
                .where(ExecutionLeaseRow.id == c.case_lease_key)
                .with_for_update()
            ).first()
            if (
                case_lease is None
                or case_lease.owner != c.case_lease_owner
                or case_lease.expires_at <= datetime.utcnow()
            ):
                self.cancel("conversation execution lease lost")
        if c.case_id:
            case = db.execute(
                select(
                    CaseRow.tenant_id,
                    CaseRow.customer_id,
                    CaseRow.status,
                    CaseRow.updated_at,
                    CaseRow.auth_level,
                    CaseRow.order_id,
                    CaseRow.tool_results_summary,
                )
                .where(CaseRow.case_id == c.case_id)
                .with_for_update()
            ).first()
            if (
                case is None
                or case.tenant_id != c.tenant_id
                or case.customer_id != c.customer_id
            ):
                self.cancel("case authority changed")
            else:
                owner = db.execute(
                    select(OperatorCaseRow.human_owned, OperatorCaseRow.resolved).where(
                        OperatorCaseRow.id == c.case_id
                    )
                ).first()
                if self.allow_human and (
                    not owner or not owner.human_owned or owner.resolved
                ):
                    self.cancel("conversation ownership changed")
                if not self.allow_human and (
                    case.status == "resolved"
                    and not self.own_resolved
                    or owner
                    and (owner.human_owned or owner.resolved)
                ):
                    self.cancel("conversation ownership changed")
                # Revision is used only between graph start and finalization;
                # finalization clears it after the first locked validation.
                if (
                    self.case_revision is not None
                    and case.updated_at != self.case_revision
                ):
                    self.cancel("case changed during execution")
                if (
                    self.verification is not None
                    and (
                        case.auth_level or "anonymous",
                        case.order_id,
                        tuple(
                            sorted(
                                str(v)
                                for v in (case.tool_results_summary or {}).get(
                                    "verified_order_ids", []
                                )
                            )
                        ),
                        bool(
                            (case.tool_results_summary or {}).get("ownership_checked")
                        ),
                    )
                    != self.verification
                ):
                    self.cancel("verification state changed")
        if self.required_verified_orders and c.case_id:
            from db.models import VerificationChallengeRow

            rows = (
                db.execute(
                    select(VerificationChallengeRow.order_id)
                    .where(
                        VerificationChallengeRow.case_id == c.case_id,
                        VerificationChallengeRow.tenant_id == c.tenant_id,
                        VerificationChallengeRow.order_id.in_(
                            self.required_verified_orders
                        ),
                        VerificationChallengeRow.verified_at.is_not(None),
                        VerificationChallengeRow.expires_at > datetime.utcnow(),
                    )
                    .with_for_update()
                )
                .scalars()
                .all()
            )
            if set(rows) != set(self.required_verified_orders):
                self.cancel("verification expired or revoked", 403)
        config = db.execute(
            select(PlatformTenantRow.config_json)
            .where(PlatformTenantRow.tenant_id == c.tenant_id)
            .with_for_update()
        ).first()
        if (
            config
            and (config.config_json or {}).get("policy_assistant_active") is False
            and c.provenance != "TEST"
        ):
            self.cancel("policy assistant is paused", 403)
        self.checkpoint("persistence")

    def begin_finalization(self, allow_human=False):
        if self.db is not None:
            return
        from db.session import SessionLocal

        self.allow_human = allow_human
        db = SessionLocal()
        try:
            self.fence(db)
        except BaseException:
            db.close()
            raise
        self.case_revision = None
        self.verification = None
        db.info["turn_fenced"] = self.context.turn_id
        self.db = db

    def finish(self, receipt=None):
        self.checkpoint("persistence")
        if self.db is not None:
            if receipt is not None:
                self.db.add(receipt)
            self.checkpoint("commit")
            self.db.commit()
            self.committed = True
            self.db.close()
            self.db = None

    def close(self):
        try:
            if self.db is not None:
                self.db.rollback()
                self.db.close()
                self.db = None
        finally:
            if self.case_lease is not None:
                self.case_lease.__exit__(None, None, None)
                self.case_lease = None

    async def run_blocking(self, function, *args):
        """Drain synchronous work before releasing capacity/lease, even on disconnect.

        A Python cancellation does not terminate the underlying provider call.
        Late responses are discarded and cannot pass subsequent fenced writes.
        """
        self.checkpoint("graph")
        task = asyncio.create_task(asyncio.to_thread(function, *args))
        try:
            while not task.done():
                await asyncio.wait(
                    {task},
                    timeout=min(
                        0.05, max(0.001, self.context.deadline - time.monotonic())
                    ),
                )
                if time.monotonic() >= self.context.deadline:
                    self.cancel("execution deadline exceeded", 504)
            result = task.result()
            self.checkpoint("graph")
            return result
        except asyncio.CancelledError:
            self.cancel("request disconnected")
            # Shielding retains resource ownership until the blocking call ends.
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    continue
                except Exception:
                    break
            raise


@contextmanager
def persistence_session():
    from db.session import SessionLocal

    turn = current_turn()
    if turn and turn.db is not None:

        class Borrowed:
            def __getattr__(self, name):
                return getattr(turn.db, name)

            def commit(self):
                turn.db.flush()

        try:
            yield Borrowed()
        except BaseException:
            turn.cancel("turn persistence failed", 503)
            raise
    else:
        with SessionLocal() as db:
            yield db


def command_authority(request):
    """Capture server-resolved actor metadata; JSON fields are never read here."""
    from identity.request_auth import principal, AuthenticatedPrincipal
    from controlplane.http import bearer_principal

    if request.headers.get("authorization", "").lower().startswith("bearer "):
        key = bearer_principal(request)
        if key:
            return AuthenticatedPrincipal(
                key.key_id,
                key.tenant_id,
                "api_key",
                key.key_id,
                key.role,
                ("chat:execute", "key_mode:" + key.mode),
            )
    owner = principal("owner")
    return (
        replace(owner, authorized_capabilities=("chat:execute", "merchant:read"))
        if owner
        else None
    )
