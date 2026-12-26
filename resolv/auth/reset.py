"""Forgot and reset password (Part 5). The link works once, for TOKEN_TTL_SECONDS, and a reset
ends every session the owner had."""
from __future__ import annotations

from datetime import datetime, timedelta

from db.session import SessionLocal
from observability.logging import get_logger
from resolv import mail
from resolv.auth import accounts, sessions
from resolv.auth.tokens import digest, new_token
from resolv.models import PasswordResetRow

TOKEN_TTL_SECONDS = 60 * 60
logger = get_logger("resolv.reset")


def request_reset(email: str, base_url: str) -> None:
    """Same outcome for any email; only a real account gets a message."""
    row = accounts.find(email)
    if row is None:
        return
    token = new_token()
    with SessionLocal() as db:
        db.add(PasswordResetRow(id=digest(token), owner_id=row.id))
        db.commit()
    link = f"{base_url}/reset-password?token={token}"
    try:
        mail.send(row.email, "Reset your Resolv password",
                  f"Someone asked to reset the password for {row.email}.\n\nSet a new one here (works once, for "
                  f"one hour):\n{link}\n\nIf it wasn't you, ignore this email; your password stays the same.")
    except Exception as exc:  # the caller must not learn that this account exists
        # only the kind of failure: mail errors can carry the address, and the message carries the link
        logger.error("password reset email failed: %s %s", type(exc).__name__, getattr(exc, "smtp_code", ""))


def token_owner(token: str) -> str:
    """The owner id for a usable token; ValueError when it is unknown, used or expired."""
    with SessionLocal() as db:
        row = db.get(PasswordResetRow, digest(token or ""))
        if row is None or row.used_at is not None:
            raise ValueError("This link has expired or was already used")
        if row.created_at + timedelta(seconds=TOKEN_TTL_SECONDS) <= datetime.utcnow():
            raise ValueError("This link has expired or was already used")
        return row.owner_id


def complete(token: str, password: str) -> str:
    owner_id = token_owner(token)
    accounts.set_password(owner_id, password)
    with SessionLocal() as db:
        db.get(PasswordResetRow, digest(token)).used_at = datetime.utcnow()
        db.commit()
    sessions.end_all(owner_id)
    return owner_id
