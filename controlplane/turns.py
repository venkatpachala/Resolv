"""Product chat turn. Calls the existing /chat handler, then holds an explicit refund."""
from __future__ import annotations

import re
from typing import Any, Dict, Optional

from starlette.requests import Request

from controlplane.mode import force_tools_mode, reset_tools_mode
from controlplane.reply import scrub_reply

_chat_handler = None


def set_chat_handler(fn) -> None:
    global _chat_handler
    _chat_handler = fn


def _amount(message: str) -> int:
    match = re.search(r"refund\D{0,20}(\d{3,6})", (message or "").lower())
    if not match:
        return 0
    return int(match.group(1))


async def run_product_chat(
    request: Request,
    *,
    tenant_id: str,
    customer_ref: str,
    message: str,
    session_cookie: str,
    force_mock: bool,
    test_mode: bool = False,
) -> Dict[str, Any]:
    if _chat_handler is None:
        raise RuntimeError("chat handler is not configured")
    body = {
        "message": message,
        "tenant_id": tenant_id,
        "customer_id": customer_ref,
    }
    from runtime.chat_command import ChatCommand
    from runtime.turn import command_authority
    command = ChatCommand(body=body, session_id=session_cookie,
                          request_id=getattr(request.state, "request_id", ""),
                          client_host=request.client.host if request.client else "unknown",
                          idempotency_key=request.headers.get("Idempotency-Key", ""), disconnect_probe=request.is_disconnected, deadline=request.state.execution_deadline, authority=command_authority(request))
    token = force_tools_mode("mock" if force_mock else "live")
    try:
        if test_mode:
            from controlplane.provenance import test_conversation
            with test_conversation():
                result = await _chat_handler(command)
        else:
            result = await _chat_handler(command)
    finally:
        reset_tools_mode(token)
    if hasattr(result, "body"):
        try:
            import json
            data = json.loads(result.body.decode("utf-8"))
        except Exception:
            data = {"error": "chat failed"}
        status = getattr(result, "status_code", 200)
        if status >= 400:
            from fastapi import HTTPException
            retry_after = result.headers.get("Retry-After")
            raise HTTPException(status_code=status, detail=data.get("detail") or "support request failed",
                                headers={"Retry-After": retry_after} if retry_after else None)
    else:
        data = dict(result or {})
    return finish_turn(data, message=message, tenant_id=tenant_id, customer_ref=customer_ref)


def finish_turn(
    data: Dict[str, Any],
    *,
    message: str,
    tenant_id: str,
    customer_ref: str,
) -> Dict[str, Any]:
    """Attach a tenant policy citation and hold an explicit refund the graph did not start."""
    payload = dict(data or {})
    # A response wrapper must never create evidence or initiate a second workflow.
    status = payload.get("workflow_status")
    citations = payload.get("citations") or []
    suffix = "\n\nSources: " + "; ".join(str(c) for c in citations if c and c != "N/A")
    if citations and str(payload.get("response", "")).endswith(suffix):
        payload["response"] = payload["response"][:-len(suffix)]
    payload["answer_delivery"] = "buffered"
    payload["disposition"] = "human_owned" if payload.get("status") == "human_owned" else "handoff" if payload.get("escalated") else "blocked" if payload.get("blocked") else "abstained" if payload.get("abstained") else "answered"
    payload["response"] = scrub_reply(payload.get("response") or payload.get("error") or "", status)
    if status == "waiting_approval":
        payload["response"] = (
            "This refund is waiting for approval. No refund has been paid."
        )
    return payload
