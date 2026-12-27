"""Serialize session mutations and replay completed idempotent chat requests."""

import hashlib
import json
import asyncio
from runtime.admission import admission, AdmissionRejected
from runtime.turn import TurnContext, TurnExecution, TurnStopped, CapabilitySnapshot
from controlplane.tenant_context import use_tenant
from fastapi.responses import JSONResponse
from db.models import ChatReceiptRow
from db.session import SessionLocal
from identity.session import load_customer_session
from workflows.lease import ExecutionLease
from runtime.chat_command import ChatCommand


class ChatService:
    def __init__(self, handler):
        self.handler = handler

    async def handle(self, command: ChatCommand):
        from controlplane.provenance import current, provenance_scope
        from controlplane.mode import force_tools_mode, reset_tools_mode

        session = load_customer_session(command.session_id)
        if session is None:
            return JSONResponse(status_code=401, content={"detail": "session required"})
        if session.provenance == "TEST" and current() != "TEST":
            return JSONResponse(
                status_code=403,
                content={"detail": "test session requires merchant Test entry point"},
            )
        from controlplane.keys import tenant_record

        brand = tenant_record(session.tenant_id)
        if brand and brand.killed_at is not None:
            return JSONResponse(status_code=403, content={"detail": "Brand is paused"})
        value = "TEST" if current() == "TEST" else session.provenance
        token = force_tools_mode("mock") if value != "LIVE" else None
        try:
            with provenance_scope(value):
                return await self._admit(command, session)
        finally:
            if token is not None:
                reset_tools_mode(token)

    async def _admit(self, command, session):
        try:
            if command.disconnect_probe and await command.disconnect_probe():
                command.cancellation.set()
            if command.cancellation.is_set():
                raise TurnStopped("request cancelled")
            wait = await admission.acquire(
                session.tenant_id,
                command.deadline,
                command.cancellation,
                command.disconnect_probe,
            )
        except TurnStopped as exc:
            return JSONResponse(status_code=exc.status, content={"detail": str(exc)})
        except AdmissionRejected as exc:
            return JSONResponse(
                status_code=503,
                content={"detail": str(exc)},
                headers={"Retry-After": "2"},
            )
        try:
            return await self._handle_authorized(command, session, wait)
        except TurnStopped as exc:
            return JSONResponse(status_code=exc.status, content={"detail": str(exc)})
        finally:
            admission.release(session.tenant_id)

    async def _handle_authorized(self, command: ChatCommand, session, queue_wait):
        if len(command.idempotency_key) > 128:
            return JSONResponse(
                status_code=400, content={"detail": "idempotency key is too long"}
            )
        receipt_id = hashlib.sha256(
            f"{session.id}:{command.idempotency_key}".encode()
        ).hexdigest()
        digest = hashlib.sha256(
            json.dumps(command.body, sort_keys=True).encode()
        ).hexdigest()
        with (
            use_tenant(session.tenant_id),
            ExecutionLease("chat:" + session.id, SessionLocal) as lease,
        ):
            if not lease.acquired:
                return JSONResponse(
                    status_code=409,
                    content={"detail": "a message is already processing"},
                    headers={"Retry-After": "2"},
                )
            context = TurnContext(
                turn_id=__import__("uuid").uuid4().hex,
                request_id=command.request_id,
                tenant_id=session.tenant_id,
                customer_id=session.customer_ref,
                capability_id=session.id,
                provenance=session.provenance,
                deadline=command.deadline,
                lease_key=lease.key,
                lease_owner=lease.owner,
                authority=command.authority,
            )
            turn = TurnExecution(context, command.cancellation)
            turn.trusted_session = CapabilitySnapshot(
                session.id,
                session.tenant_id,
                session.customer_ref,
                session.provenance,
                session.expires_at,
            )
            turn.stages["queue_wait_seconds"] = queue_wait
            stop_watching = asyncio.Event()

            async def watch_disconnect():
                while not stop_watching.is_set():
                    await asyncio.sleep(0.05)
                    if stop_watching.is_set():
                        return
                    if command.disconnect_probe and await command.disconnect_probe():
                        turn.cancel("request disconnected")
                        return

            watcher = (
                asyncio.create_task(watch_disconnect())
                if command.disconnect_probe
                else None
            )
            with turn.activate():
                try:
                    turn.checkpoint("authentication")
                    if command.idempotency_key:
                        with SessionLocal() as db:
                            receipt = db.get(ChatReceiptRow, receipt_id)
                            if receipt:
                                turn.fence(db)
                                if receipt.body_hash != digest:
                                    return JSONResponse(
                                        status_code=409,
                                        content={
                                            "detail": "idempotency key reused with different input"
                                        },
                                    )
                                return dict(receipt.response_json)
                    result = await self.handler(command)
                    turn.checkpoint("result")
                    if isinstance(result, dict) and result.get("error"):
                        return JSONResponse(status_code=503, content=result)
                    receipt = None
                    if command.idempotency_key and isinstance(result, dict):
                        # This joins response/case/interaction persistence after the
                        # model wait. No receipt is accepted before those writes.
                        turn.begin_finalization(
                            allow_human=bool(result.get("status") == "human_owned")
                        )
                        receipt = ChatReceiptRow(
                            id=receipt_id,
                            tenant_id=session.tenant_id,
                            session_id=session.id,
                            body_hash=digest,
                            response_json=result,
                        )
                    turn.finish(receipt)
                    return result
                except asyncio.CancelledError:
                    turn.cancel("request disconnected")
                    raise
                finally:
                    if watcher:
                        # ASGI receive probes can swallow task cancellation in
                        # their own cancel scope. The explicit stop state makes
                        # cleanup terminate when such a probe returns.
                        stop_watching.set()
                        watcher.cancel()
                        try:
                            await watcher
                        except asyncio.CancelledError:
                            pass
                    turn.close()
