import logging
import json
import os
import sys
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, Optional
import uuid
import re

_PRIVATE = {"message", "query", "response", "prompt", "content", "text", "message_preview", "contact", "email", "phone", "token", "password", "authorization", "secret", "api_key", "reset_token", "reset_url", "sealed_text", "code", "code_hash", "cookie", "set-cookie", "order_id", "order_number", "customer_id", "session_id", "session_token", "customer_session_id", "csrf_token", "error", "error_message", "exception", "database_url", "migration_database_url"}


def redact(value, key: str = ""):
    if key.lower() in _PRIVATE or any(part in key.lower() for part in ("access_token", "secret_key", "password", "reset_token", "reset_url")):
        return "[redacted]"
    if isinstance(value, dict):
        return {str(k): redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    if isinstance(value, str):
        value = re.sub(r"([?#&](?:token|reset_token|password|api_key|code)=)[^\s&]+",r"\1[redacted]",value,flags=re.I)
        value = re.sub(r"(/(?:sessions|verification)/)[A-Za-z0-9_-]{32,128}",r"\1[redacted]",value)
        value = re.sub(r"(?:sk|pk)_(?:live|test)_[A-Za-z0-9_-]+", "[redacted]", value)
        value = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[email]", value)
        value=re.sub(r"\bsk-[A-Za-z0-9_-]{16,}","[redacted]",value)
        value=re.sub(r"\bd2c_(?:test|live)_[A-Za-z0-9_-]{16,}","[redacted]",value)
        value=re.sub(r"(?i)\b(?:Bearer|Session)\s+[A-Za-z0-9_.-]{16,}","[redacted]",value)
        return value[:1000]
    return value

class JsonFormatter(logging.Formatter):
    def format(self, record):
        log_record = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }

        # Add extra fields
        if hasattr(record, "extra_data"):
            log_record.update(record.extra_data)

        return json.dumps(redact(log_record), default=str)

def attach_log_file(logger: logging.Logger, path) -> logging.Handler:
    """Also write this logger's JSON lines to a file (append). Asking twice for one file adds nothing."""
    target = Path(path).resolve()
    for existing in logger.handlers:
        if isinstance(existing, logging.FileHandler) and Path(existing.baseFilename) == target:
            return existing
    target.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(target, mode="a", encoding="utf-8")
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    return handler


def get_logger(name: str = "d2c_agent"):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)

    if os.getenv("LOG_FILE"):  # opt in: scripts/dev.ps1 sets it so every request can be traced
        attach_log_file(logger, os.environ["LOG_FILE"])

    return logger

logger = get_logger()

def new_request_id() -> str:
    return str(uuid.uuid4())

def log_event(
    event: str,
    request_id: str,
    node: Optional[str] = None,
    data: Optional[Dict[str, Any]] = None,
    level: str = "info"
):
    from controlplane.tenant_context import current_scope

    scope = current_scope()
    payload = redact(dict(data or {}))
    payload.setdefault("tenant_id", scope.tenant_id or None)
    payload.setdefault("case_id", scope.case_id or None)
    extra = {
        "extra_data": {
            "event": event,
            "request_id": request_id or scope.request_id,
            "node": node,
            **payload,
        }
    }

    if level == "error":
        logger.error(event, extra=extra)
    elif level == "warning":
        logger.warning(event, extra=extra)
    else:
        logger.info(event, extra=extra)
