"""One log line for every call that leaves the process and is not a tool call.

Tools (Shopify, Stripe, Gmail) already log through tools/base/tool.py. This covers the rest:
model calls and embedding calls. The line carries the provider, what was called, the outcome
and the time, tied to the request through request_id. It never carries prompt or answer text,
and a failure records only the error's type, because the message can quote the customer.
"""
from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Any, Optional

from observability.logging import log_event


def log_external_call(provider: str, call: str, status: str, latency_ms: float,
                      error: Optional[BaseException] = None, **fields: Any) -> None:
    """Never raises: a logging problem must not break a customer's reply."""
    try:
        from controlplane.tenant_context import current_scope

        data = {"provider": provider, "call": call, "status": status, "latency_ms": int(latency_ms), **fields}
        if error is not None:
            data["error_type"] = type(error).__name__
        log_event("external_call", current_scope().request_id, node="external", data=data,
                  level="info" if status == "ok" else "warning")
    except Exception:
        pass


class _Call:
    def __init__(self) -> None:
        self.fields: dict[str, Any] = {}

    def note(self, **fields: Any) -> None:
        self.fields.update(fields)


@contextmanager
def timed_external(provider: str, call: str, **fields: Any):
    """Time the block, log one line when it ends, and let any error carry on."""
    started, noted = time.monotonic(), _Call()
    try:
        yield noted
    except BaseException as exc:
        log_external_call(provider, call, "error", (time.monotonic() - started) * 1000, error=exc,
                          **fields, **noted.fields)
        raise
    log_external_call(provider, call, "ok", (time.monotonic() - started) * 1000, **fields, **noted.fields)
