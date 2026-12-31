"""Owner accounts. Reuses the legacy sign-up (tenant, keys, owner row) and password hashing."""
from __future__ import annotations

import secrets
from typing import Optional

from sqlalchemy import select

from db.models import OwnerAccountRow
from db.session import SessionLocal
from identity.accounts import _EMAIL, hash_password, signup as legacy_signup, verify_password

MIN_PASSWORD = 8
EMAIL_TAKEN = "This email already has an account."


def find(email: str) -> Optional[OwnerAccountRow]:
    with SessionLocal() as db:
        return db.execute(select(OwnerAccountRow)
                          .where(OwnerAccountRow.email == (email or "").strip().lower())).scalar_one_or_none()


def get(owner_id: str) -> Optional[OwnerAccountRow]:
    with SessionLocal() as db:
        return db.get(OwnerAccountRow, owner_id)


def sign_up_errors(email: str, password: str, brand_name: str) -> dict:
    """What to show under each field of the sign-up form. Empty means create the account."""
    errors = {}
    cleaned = (email or "").strip().lower()
    if not (brand_name or "").strip():
        errors["brand"] = "Enter your brand name"
    if not _EMAIL.match(cleaned):
        errors["email"] = "Enter a valid email"
    elif find(cleaned) is not None:
        errors["email"] = EMAIL_TAKEN
    if len(password or "") < MIN_PASSWORD:
        errors["password"] = f"Use at least {MIN_PASSWORD} characters"
    return errors


def create(email: str, password: str, brand_name: str = "") -> OwnerAccountRow:
    """Raises ValueError with a message fit to show (bad email, short password, email taken)."""
    legacy_signup(email, password, brand_name=brand_name)
    return find(email)


def create_without_password(email: str, brand_name: str = "") -> OwnerAccountRow:
    """Google sign-up. A random password nobody knows; the owner can set one with Forgot password."""
    return create(email, secrets.token_urlsafe(32), brand_name)


def check_password(email: str, password: str) -> Optional[OwnerAccountRow]:
    row = find(email)
    stored = row.password_hash if row else hash_password("timing-equaliser")
    ok = verify_password(password or "", stored)  # hash either way, so timing doesn't reveal the email
    return row if (row and ok) else None


def set_password(owner_id: str, password: str) -> None:
    if len(password or "") < MIN_PASSWORD:
        raise ValueError(f"Password must be at least {MIN_PASSWORD} characters")
    with SessionLocal() as db:
        row = db.get(OwnerAccountRow, owner_id)
        row.password_hash = hash_password(password)
        db.commit()
