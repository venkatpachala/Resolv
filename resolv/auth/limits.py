"""Lockout and rate limits kept in the database (Part 2), so every API process agrees.

Login: 5 failures for one email within 15 minutes lock it until the oldest of those failures is
15 minutes old. Only failures count; a success clears them. Known and unknown emails take exactly
the same path, so the replies can't tell them apart.
Sign-up: 30 per network address per hour.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import delete, func, select

from db.session import SessionLocal
from resolv.models import AttemptRow

LOCK_AFTER = 5
LOCK_SECONDS = 15 * 60
SIGNUP_LIMIT = 30
SIGNUP_WINDOW = 60 * 60
LOCKED_MESSAGE = "Too many attempts. Wait 15 minutes, or reset your password."


def _key(kind: str, value: str) -> str:
    return f"{kind}:{(value or '').strip().lower()}"[:320]


def _count(key: str, seconds: int) -> int:
    since = datetime.utcnow() - timedelta(seconds=seconds)
    with SessionLocal() as db:
        return db.execute(select(func.count()).select_from(AttemptRow)
                          .where(AttemptRow.key == key).where(AttemptRow.at > since)).scalar() or 0


KEEP_SECONDS = 24 * 60 * 60  # longer than any window above


def _add(key: str) -> None:
    with SessionLocal() as db:
        db.execute(delete(AttemptRow).where(AttemptRow.at < datetime.utcnow() - timedelta(seconds=KEEP_SECONDS)))
        db.add(AttemptRow(key=key))
        db.commit()


def login_locked(email: str) -> bool:
    return _count(_key("login-fail", email), LOCK_SECONDS) >= LOCK_AFTER


def login_lock_remaining(email: str) -> int:
    """Seconds until a locked account can try again; 0 when it isn't locked."""
    since = datetime.utcnow() - timedelta(seconds=LOCK_SECONDS)
    with SessionLocal() as db:
        recent = db.execute(select(AttemptRow.at).where(AttemptRow.key == _key("login-fail", email))
                            .where(AttemptRow.at > since).order_by(AttemptRow.at.desc()).limit(LOCK_AFTER)).scalars().all()
    if len(recent) < LOCK_AFTER:
        return 0
    left = recent[-1] + timedelta(seconds=LOCK_SECONDS) - datetime.utcnow()
    return max(1, int(left.total_seconds() + 0.999))


def note_login_failure(email: str) -> None:
    _add(_key("login-fail", email))


def note_login_success(email: str) -> None:
    with SessionLocal() as db:
        db.execute(delete(AttemptRow).where(AttemptRow.key == _key("login-fail", email)))
        db.commit()


def take_signup_slot(ip: str) -> bool:
    key = _key("signup", ip or "unknown")
    if _count(key, SIGNUP_WINDOW) >= SIGNUP_LIMIT:
        return False
    _add(key)
    return True


def take_slot(kind: str, value: str, limit: int, seconds: int) -> bool:
    key = _key(kind, value)
    if _count(key, seconds) >= limit:
        return False
    _add(key)
    return True


def reset_all() -> None:
    """Tests only: forget every attempt."""
    with SessionLocal() as db:
        db.execute(delete(AttemptRow))
        db.commit()
