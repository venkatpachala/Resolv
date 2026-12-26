"""Supervisor cookie. A customer session cannot mint this."""
from __future__ import annotations

import hashlib
import hmac
import os
import time
from typing import Optional

COOKIE_NAME = "d2c_ops"
TTL_SECONDS = 8 * 60 * 60


def _secret() -> str:
    return os.getenv("OPS_SESSION_SECRET") or os.getenv("OPS_PASSWORD") or ""


def issue_ops_token(*, now=None):
    from identity.security_sessions import issue
    from datetime import datetime
    return issue('ops',os.getenv('OPS_USER',''),now=datetime.utcfromtimestamp(now) if now is not None else None)


def ops_role(token, *, now=None):
    from identity.security_sessions import lookup
    from datetime import datetime
    return 'supervisor' if lookup(token,'ops',datetime.utcfromtimestamp(now) if now is not None else None) else None


def credentials_match(username: str, password: str) -> bool:
    expected_user = os.getenv("OPS_USER", "")
    expected_password = os.getenv("OPS_PASSWORD", "")
    if not expected_user or not expected_password:
        return False
    user_ok = hmac.compare_digest(
        hashlib.sha256(username.encode("utf-8")).hexdigest(),
        hashlib.sha256(expected_user.encode("utf-8")).hexdigest(),
    )
    pass_ok = hmac.compare_digest(
        hashlib.sha256(password.encode("utf-8")).hexdigest(),
        hashlib.sha256(expected_password.encode("utf-8")).hexdigest(),
    )
    return user_ok and pass_ok
