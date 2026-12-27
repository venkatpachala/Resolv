"""Turn admission, real persistence, late-result fencing and replay failures."""

import asyncio
import hashlib
import time
import uuid
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta
from threading import Event
from types import SimpleNamespace
import pytest
from sqlalchemy import select, func, update
from db.session import SessionLocal, init_db
from db.models import (
    CustomerSessionRow,
    CaseRow,
    MessageRow,
    ChatReceiptRow,
    ExecutionLeaseRow,
    OperatorCaseRow,
    TenantAccountRow,
    PlatformTenantRow,
)
from controlplane.keys import ensure_tenant
from controlplane.tenant_context import use_tenant
from identity.session import create_customer_session
from memory.service import MemoryService
from runtime.chat_command import ChatCommand
from runtime.chat_service import ChatService
from runtime.admission import AdmissionController, AdmissionRejected
from runtime.turn import current_turn, checkpoint


@pytest.fixture
def journey():
    init_db()
    tenant = "p4b_" + uuid.uuid4().hex[:14]
    with use_tenant(tenant):
        ensure_tenant(tenant)
        auth = create_customer_session(tenant, "synthetic_" + uuid.uuid4().hex)
        mem = MemoryService()
        session = mem.create_session(auth.customer_ref, tenant)
        case = mem.create_case(session.session_id, auth.customer_ref, tenant)
        session.active_case_id = case.case_id
    return tenant, auth, mem, session, case


def command(journey, **kw):
    return ChatCommand(
        body={"message": "Synthetic policy turn"},
        session_id=journey[1].id,
        idempotency_key="one",
        **kw,
    )


def handler_for(journey, started=None, release=None, fail=False):
    tenant, auth, mem, session, case = journey

    async def handler(cmd):
        turn = current_turn()
        turn.hydrate(session, case, {"synthetic": {"nested": [1]}}, [])
        turn.capture_authority()
        mem.append_message(session, "user", "Synthetic incoming")

        def model():
            if started:
                started.set()
            if release:
                assert release.wait(5), "test did not release blocking call"
            return "Synthetic accepted answer"

        answer = await turn.run_blocking(model)
        turn.begin_finalization()
        mem.append_message(session, "assistant", answer)
        mem.update_case_from_result(case, last_agent_action="responded")
        if fail:
            raise RuntimeError("Synthetic interruption before receipt")
        return {"response": answer, "case_id": case.case_id}

    return handler


def counts(journey):
    with use_tenant(journey[0]), SessionLocal() as db:
        return (
            db.scalar(
                select(func.count())
                .select_from(MessageRow)
                .where(
                    MessageRow.case_id == journey[4].case_id,
                    MessageRow.role == "assistant",
                )
            ),
            db.scalar(
                select(func.count())
                .select_from(ChatReceiptRow)
                .where(ChatReceiptRow.session_id == journey[1].id)
            ),
        )


async def wait_event(event):
    for _ in range(1000):
        if event.is_set():
            return
        await asyncio.sleep(0.005)
    raise AssertionError("test event not reached")


def test_replay_and_changed_input_conflict(journey):
    service = ChatService(handler_for(journey))
    first = asyncio.run(service.handle(command(journey)))
    assert asyncio.run(service.handle(command(journey))) == first
    changed = command(journey)
    changed.body = {"message": "Different payload"}
    assert asyncio.run(service.handle(changed)).status_code == 409
    assert counts(journey) == (1, 1)


def test_concurrent_duplicate_turn(journey):
    async def run():
        started, release = Event(), Event()
        service = ChatService(handler_for(journey, started, release))
        first = asyncio.create_task(service.handle(command(journey)))
        await wait_event(started)
        duplicate = await service.handle(command(journey))
        assert duplicate.status_code == 409
        release.set()
        result = await first
        assert isinstance(result, dict)

    asyncio.run(run())
    assert counts(journey) == (1, 1)


@pytest.mark.parametrize(
    "cause",
    [
        "takeover",
        "lease_loss",
        "expiry",
        "revoke",
        "pause",
        "assistant_pause",
        "verification",
        "case_revision",
        "cancel",
        "disconnect",
    ],
)
def test_late_response_cannot_commit_after_authority_changes(journey, cause):
    async def run():
        tenant, auth, mem, session, case = journey
        started, release = Event(), Event()
        cmd = command(journey)
        if cause == "disconnect":

            async def disconnected():
                return started.is_set()

            cmd.disconnect_probe = disconnected
        service = ChatService(handler_for(journey, started, release))
        task = asyncio.create_task(service.handle(cmd))
        await wait_event(started)
        with use_tenant(tenant), SessionLocal() as db:
            if cause == "takeover":
                db.add(
                    OperatorCaseRow(id=case.case_id, tenant_id=tenant, human_owned=True)
                )
            elif cause == "lease_loss":
                db.get(ExecutionLeaseRow, "chat:" + auth.id).owner = "new-owner"
            elif cause == "expiry":
                db.get(CustomerSessionRow, auth.id).expires_at = (
                    datetime.utcnow() - timedelta(seconds=1)
                )
            elif cause == "revoke":
                db.delete(db.get(CustomerSessionRow, auth.id))
            elif cause == "pause":
                db.get(TenantAccountRow, tenant).killed_at = datetime.utcnow()
            elif cause == "assistant_pause":
                row = db.get(PlatformTenantRow, tenant)
                if row is None:
                    db.add(
                        PlatformTenantRow(
                            tenant_id=tenant,
                            config_json={"policy_assistant_active": False},
                        )
                    )
                else:
                    row.config_json = {"policy_assistant_active": False}
            elif cause == "verification":
                db.get(CaseRow, case.case_id).auth_level = "verified"
            elif cause == "case_revision":
                db.get(CaseRow, case.case_id).updated_at = datetime.utcnow()
            db.commit()
        if cause == "cancel":
            cmd.cancellation.set()
        if cause == "disconnect":
            await asyncio.sleep(0.07)
        release.set()
        result = await task
        assert result.status_code in (401, 403, 409, 504)

    asyncio.run(run())
    assert counts(journey) == (0, 0)


def test_deadline_does_not_release_blocking_worker_capacity_early(journey, monkeypatch):
    import runtime.turn as turn_module

    clock = [time.monotonic()]
    monkeypatch.setattr(turn_module, "time", SimpleNamespace(monotonic=lambda: clock[0]))

    async def run():
        from runtime.admission import admission

        started, release = Event(), Event()
        cmd = command(journey, deadline=clock[0] + 1)
        task = asyncio.create_task(
            ChatService(handler_for(journey, started, release)).handle(cmd)
        )
        await wait_event(started)
        clock[0] = cmd.deadline + 1
        await asyncio.sleep(0.1)
        assert not task.done() and admission.snapshot()["active"] == 1
        release.set()
        result = await task
        assert result.status_code == 504
        assert admission.snapshot() == {"active": 0, "waiting": 0}

    asyncio.run(run())
    assert counts(journey) == (0, 0)


def test_task_cancel_drains_blocking_provider(journey):
    async def run():
        from runtime.admission import admission

        started, release = Event(), Event()
        task = asyncio.create_task(
            ChatService(handler_for(journey, started, release)).handle(command(journey))
        )
        await wait_event(started)
        task.cancel()
        await asyncio.sleep(0.03)
        assert not task.done() and admission.snapshot()["active"] == 1
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert admission.snapshot() == {"active": 0, "waiting": 0}

    asyncio.run(run())
    assert counts(journey) == (0, 0)


def test_interrupted_finalization_rolls_back_and_can_retry(journey):
    with pytest.raises(RuntimeError, match="Synthetic interruption"):
        asyncio.run(
            ChatService(handler_for(journey, fail=True)).handle(command(journey))
        )
    assert counts(journey) == (0, 0)
    assert isinstance(
        asyncio.run(ChatService(handler_for(journey)).handle(command(journey))), dict
    )
    assert counts(journey) == (1, 1)


def test_expired_lease_successor_wins_and_old_runner_is_fenced(journey):
    async def run():
        started, release = Event(), Event()
        old = asyncio.create_task(
            ChatService(handler_for(journey, started, release)).handle(command(journey))
        )
        await wait_event(started)
        with use_tenant(journey[0]), SessionLocal() as db:
            db.get(ExecutionLeaseRow, "chat:" + journey[1].id).expires_at = (
                datetime.utcnow() - timedelta(seconds=1)
            )
            db.commit()
        successor = await ChatService(handler_for(journey)).handle(command(journey))
        assert isinstance(successor, dict)
        release.set()
        late = await old
        assert late.status_code == 409

    asyncio.run(run())
    assert counts(journey) == (1, 1)


def test_turn_snapshot_immutable_and_not_globally_retained(journey):
    async def inspect(cmd):
        turn = current_turn()
        turn.hydrate(journey[3], journey[4], {"nested": {"a": [1]}}, [])
        with pytest.raises(TypeError):
            turn.context.tenant_configuration["nested"]["a"][0] = 2
        with pytest.raises(FrozenInstanceError):
            turn.context.tenant_id = "other"
        return {"response": "synthetic"}

    asyncio.run(ChatService(inspect).handle(command(journey)))
    assert current_turn() is None


def test_bounded_admission_fairness_timeout_and_cancel_cleanup():
    async def run():
        controller = AdmissionController(
            concurrent=1, waiting=2, per_tenant=1, tenant_waiting=1, queue_seconds=0.15
        )
        deadline = time.monotonic() + 2
        cancel = Event()
        await controller.acquire("one", deadline, cancel)
        two = asyncio.create_task(controller.acquire("two", deadline, cancel))
        await asyncio.sleep(0.02)
        with pytest.raises(AdmissionRejected):
            await controller.acquire("two", deadline, cancel)
        three = asyncio.create_task(controller.acquire("three", deadline, cancel))
        await asyncio.sleep(0.02)
        with pytest.raises(AdmissionRejected):
            await controller.acquire("four", deadline, cancel)
        controller.release("one")
        await two
        controller.release("two")
        await three
        controller.release("three")
        await controller.acquire("one", deadline, cancel)
        with pytest.raises(AdmissionRejected, match="deadline"):
            await controller.acquire("two", deadline, cancel)
        pending = asyncio.create_task(controller.acquire("three", deadline, cancel))
        await asyncio.sleep(0.01)
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
        controller.release("one")
        assert controller.snapshot() == {"active": 0, "waiting": 0}

    asyncio.run(run())


@pytest.mark.parametrize(
    "change",
    ["owner_revoke", "owner_password", "owner_disable", "api_revoke", "api_role"],
)
def test_actor_authority_is_fresh_at_commit(journey, change):
    from db.models import OwnerAccountRow, SecuritySessionRow, AuthLockRow, ApiKeyRow
    from identity.security_sessions import issue, digest
    from identity.accounts import hash_password
    from identity.request_auth import AuthenticatedPrincipal
    from controlplane.keys import issue_key

    tenant = journey[0]
    with use_tenant(tenant), SessionLocal() as db:
        actor = uuid.uuid4().hex
        db.add(
            OwnerAccountRow(
                id=actor,
                tenant_id=tenant,
                email=actor + "@example.invalid",
                password_hash=hash_password("synthetic-password"),
            )
        )
        db.commit()
    if change.startswith("owner"):
        token = issue("owner", actor, tenant)
        authority = AuthenticatedPrincipal(
            actor, tenant, "owner", digest(token), "owner", ("chat:execute",)
        )
    else:
        with use_tenant(tenant):
            key, _ = issue_key(tenant, role="supervisor", mode="test")
        authority = AuthenticatedPrincipal(
            key.id,
            tenant,
            "api_key",
            key.id,
            "supervisor",
            ("chat:execute", "key_mode:test"),
        )

    async def run():
        started, release = Event(), Event()
        cmd = command(journey, authority=authority)
        task = asyncio.create_task(
            ChatService(handler_for(journey, started, release)).handle(cmd)
        )
        await wait_event(started)
        with use_tenant(tenant), SessionLocal() as db:
            if change == "owner_revoke":
                db.get(
                    SecuritySessionRow, authority.session_identity
                ).revoked_at = datetime.utcnow()
            elif change == "owner_password":
                db.get(OwnerAccountRow, actor).password_hash = hash_password(
                    "replacement-synthetic-password"
                )
            elif change == "owner_disable":
                db.add(AuthLockRow(id=digest("disabled:owner:" + actor), disabled=True))
            elif change == "api_revoke":
                db.get(
                    ApiKeyRow, authority.session_identity
                ).revoked_at = datetime.utcnow()
            elif change == "api_role":
                db.get(ApiKeyRow, authority.session_identity).role = "widget"
            db.commit()
        release.set()
        result = await task
        assert result.status_code == 401

    asyncio.run(run())
    assert counts(journey) == (0, 0)


def test_two_capabilities_cannot_execute_same_case_concurrently(journey):
    tenant, auth, mem, session, case = journey
    with use_tenant(tenant):
        second = create_customer_session(tenant, auth.customer_ref)

    async def run():
        started, release = Event(), Event()

        async def handler(cmd):
            turn = current_turn()
            turn.attach_case(session, case)
            return await handler_for(journey, started, release)(cmd)

        first = asyncio.create_task(ChatService(handler).handle(command(journey)))
        await wait_event(started)
        other = ChatCommand(
            body={"message": "Second capability"},
            session_id=second.id,
            idempotency_key="second",
        )
        result = await ChatService(handler).handle(other)
        assert result.status_code == 409
        release.set()
        assert isinstance(await first, dict)

    asyncio.run(run())
    assert counts(journey) == (1, 1)


def test_cancellation_before_execution_does_not_invoke_handler(journey):
    invoked = []

    async def handler(cmd):
        invoked.append(True)

    cmd = command(journey)
    cmd.cancellation.set()
    assert asyncio.run(ChatService(handler).handle(cmd)).status_code == 409
    assert not invoked and counts(journey) == (0, 0)


def test_cancelled_turn_releases_both_owned_leases(journey):
    async def handler(cmd):
        turn = current_turn()
        turn.attach_case(journey[3], journey[4])
        turn.cancel("synthetic cancellation")
        turn.checkpoint()

    assert asyncio.run(ChatService(handler).handle(command(journey))).status_code == 409
    with SessionLocal() as db:
        assert db.get(ExecutionLeaseRow, "chat:" + journey[1].id) is None
        assert db.get(ExecutionLeaseRow, "chat-case:" + journey[4].case_id) is None


def test_repeated_task_cancellation_still_drains_worker(journey):
    async def run():
        started, release = Event(), Event()
        task = asyncio.create_task(
            ChatService(handler_for(journey, started, release)).handle(command(journey))
        )
        await wait_event(started)
        task.cancel()
        await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.sleep(0.01)
        assert not task.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())
    assert counts(journey) == (0, 0)


@pytest.mark.parametrize("change", ["expire", "delete"])
def test_live_verification_proof_must_survive_provider_wait(journey, change):
    from db.models import VerificationChallengeRow

    tenant, auth, mem, session, case = journey
    proof = uuid.uuid4().hex
    with use_tenant(tenant), SessionLocal() as db:
        db.add(
            VerificationChallengeRow(
                id=proof,
                tenant_id=tenant,
                session_id=session.session_id,
                case_id=case.case_id,
                order_id="12345",
                code_hash="synthetic",
                verified_at=datetime.utcnow(),
                expires_at=datetime.utcnow() + timedelta(minutes=5),
            )
        )
        db.commit()

    async def run():
        started, release = Event(), Event()

        async def handler(cmd):
            current_turn().required_verified_orders = ("12345",)
            return await handler_for(journey, started, release)(cmd)

        task = asyncio.create_task(ChatService(handler).handle(command(journey)))
        await wait_event(started)
        with use_tenant(tenant), SessionLocal() as db:
            row = db.get(VerificationChallengeRow, proof)
            if change == "delete":
                db.delete(row)
            else:
                row.expires_at = datetime.utcnow() - timedelta(seconds=1)
            db.commit()
        release.set()
        assert (await task).status_code == 403

    asyncio.run(run())
    assert counts(journey) == (0, 0)


def test_receipt_replay_rechecks_revocation_after_admission(journey, monkeypatch):
    from runtime.admission import admission

    service = ChatService(handler_for(journey))
    assert isinstance(asyncio.run(service.handle(command(journey))), dict)
    original = admission.acquire

    async def acquire(*args, **kwargs):
        value = await original(*args, **kwargs)
        with use_tenant(journey[0]), SessionLocal() as db:
            db.get(CustomerSessionRow, journey[1].id).expires_at = (
                datetime.utcnow() - timedelta(seconds=1)
            )
            db.commit()
        return value

    monkeypatch.setattr(admission, "acquire", acquire)
    assert asyncio.run(service.handle(command(journey))).status_code == 401
    assert counts(journey) == (1, 1)


def test_gateway_logging_failure_rolls_back_accepted_outcome(journey, monkeypatch):
    from fastapi.testclient import TestClient
    from langchain_core.messages import AIMessage
    from gateway.main import app, support_runtime, interaction_service

    def graph(inputs):
        return {
            **inputs,
            "messages": [AIMessage(content="Synthetic supported answer")],
            "intent": "policy_query",
            "needs_escalation": False,
        }

    def fail(**kwargs):
        raise RuntimeError("synthetic serialization failure before interaction UOW")

    monkeypatch.setattr(support_runtime, "graph_invoker", graph)
    monkeypatch.setattr(interaction_service, "log_chat_turn", fail)
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat",
            headers={
                "Authorization": "Session " + journey[1].id,
                "Idempotency-Key": "atomic",
            },
            json={"message": "What is the return policy?"},
        )
    assert response.status_code == 503, response.text
    assert counts(journey) == (0, 0)
    with use_tenant(journey[0]), SessionLocal() as db:
        assert db.get(CaseRow, journey[4].case_id).last_agent_action != "responded"


def test_disconnect_probe_swallowing_cancel_cannot_hang_cleanup(journey):
    async def run():
        probing = asyncio.Event()
        calls = []

        async def probe():
            calls.append(True)
            if len(calls) == 1:
                return False  # initial pre-admission probe
            probing.set()
            try:
                await asyncio.sleep(10)
            except asyncio.CancelledError:
                if len(calls) > 2:
                    raise
                return False  # mirrors one swallowed nested ASGI cancellation

        async def handler(cmd):
            await probing.wait()
            return {"response": "synthetic committed result"}

        task = asyncio.create_task(
            ChatService(handler).handle(command(journey, disconnect_probe=probe))
        )
        done, _ = await asyncio.wait({task}, timeout=0.5)
        if not done:
            task.cancel()  # preserve a bounded failing regression on the old implementation
            try:
                await asyncio.wait_for(task, 0.1)
            except (asyncio.CancelledError, TimeoutError):
                pass
        assert done, "Disconnect watcher swallowed cancellation and hung final cleanup"
        assert isinstance(task.result(), dict)

    asyncio.run(run())
