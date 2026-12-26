"""Sentry error reporting: off unless SENTRY_DSN is set, and it never sends customer text.

    SENTRY_DSN=...                    turn it on (blank or missing means nothing happens)
    APP_ENV=production                labels events; production samples 10% of traces, others 100%
    SENTRY_ENVIRONMENT=staging        optional label instead of APP_ENV (staging runs in production mode)
    SENTRY_TRACES_SAMPLE_RATE=0.25    optional override, a number from 0 to 1
"""
from __future__ import annotations

import os
from typing import Any, Callable, Mapping, Optional

from observability.logging import redact

_SECRET_HEADERS = {"authorization", "proxy-authorization", "cookie", "set-cookie", "x-api-key"}


def scrub_event(event: dict, hint: Any) -> dict:
    """Last stop before an event leaves: no request bodies, cookies, credentials, emails or keys.

    Never drops the event: if scrubbing itself fails the event goes out as it was, because
    losing an error report is worse than a field we failed to clean.
    """
    try:
        request = event.get("request")
        if isinstance(request, dict):
            for key in ("data", "cookies", "query_string"):
                request.pop(key, None)
            headers = request.get("headers")
            if isinstance(headers, dict):
                for key in [k for k in headers if str(k).lower() in _SECRET_HEADERS]:
                    del headers[key]
        event.pop("user", None)
        if isinstance(event.get("extra"), dict):
            event["extra"] = redact(event["extra"])
        for value in (event.get("exception") or {}).get("values") or []:
            if isinstance(value.get("value"), str):
                value["value"] = redact(value["value"])
        if isinstance(event.get("logentry"), dict) and isinstance(event["logentry"].get("message"), str):
            event["logentry"]["message"] = redact(event["logentry"]["message"])
        if isinstance(event.get("message"), str):
            event["message"] = redact(event["message"])
    except Exception:
        pass
    return event


def sentry_options(env: Mapping[str, str]) -> Optional[dict]:
    dsn = (env.get("SENTRY_DSN") or "").strip()
    if not dsn:
        return None
    environment = ((env.get("SENTRY_ENVIRONMENT") or "").strip() or env.get("APP_ENV") or "development").lower()
    rate = 0.1 if environment == "production" else 1.0
    try:
        override = float(env.get("SENTRY_TRACES_SAMPLE_RATE", ""))
        if 0.0 <= override <= 1.0:
            rate = override
    except ValueError:
        pass
    return {
        "dsn": dsn,
        "environment": environment,
        "release": env.get("RENDER_GIT_COMMIT") or None,  # which deploy an error came from
        "traces_sample_rate": rate,
        "send_default_pii": False,
        "max_request_body_size": "never",
        "before_send": scrub_event,
    }


def init_sentry(env: Optional[Mapping[str, str]] = None, init: Optional[Callable[..., Any]] = None) -> bool:
    """Start Sentry if a DSN is configured. Returns whether it is on. Never raises."""
    options = sentry_options(os.environ if env is None else env)
    if options is None:
        return False
    try:
        if init is None:
            import sentry_sdk

            init = sentry_sdk.init
        init(**options)
        return True
    except Exception:
        return False


def tag_request(request_id: str, tenant_id: Optional[str] = None) -> None:
    """Label Sentry events with the request, so an error links back to its log lines."""
    try:
        import sentry_sdk

        if sentry_sdk.get_client().is_active():
            sentry_sdk.set_tag("request_id", request_id)
            if tenant_id:
                sentry_sdk.set_tag("tenant_id", tenant_id)
    except Exception:
        pass
