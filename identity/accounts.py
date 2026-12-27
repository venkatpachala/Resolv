"""Brand signup. One email owns one tenant. The password is stored as a hash."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid

from sqlalchemy import select

from db.models import OwnerAccountRow
from db.session import SessionLocal

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def valid_email(value: str) -> bool:
    return len(value) <= 256 and _EMAIL.fullmatch(value) is not None


def hash_password(password: str, salt: str | None = None) -> str:
    material=salt or secrets.token_hex(16)
    value=hashlib.pbkdf2_hmac('sha256',password.encode(),material.encode(),600_000).hex()
    return f'pbkdf2$600000${material}${value}'


def verify_password(password: str, stored: str) -> bool:
    try:
        parts=stored.split('$')
        if len(parts)==3:
            scheme,salt,expected=parts;rounds=120_000
        else:
            scheme,iterations,salt,expected=parts;rounds=int(iterations)
        if scheme!='pbkdf2' or rounds not in {120_000,600_000} or not salt or len(password)>256:return False
        actual=hashlib.pbkdf2_hmac('sha256',password.encode(),salt.encode(),rounds).hex()
        return hmac.compare_digest(actual,expected)
    except (ValueError,TypeError):return False


_DUMMY_PASSWORD_HASH=hash_password("not-an-account-password",salt="fixed-enumeration-dummy")

def stage_account(db, email, password_hash, *, brand_name="", verified_at=None):
    """Stage owner, tenant and test keys in the caller's transaction."""
    from controlplane.keys import PREFIX_TEST, _hash
    from controlplane.vault import seal
    from db.models import ApiKeyRow, TenantAccountRow

    local = re.sub(r"[^a-z0-9]", "", email.partition("@")[0])[:16] or "brand"
    tenant_id = local + secrets.token_hex(3)
    owner = OwnerAccountRow(
        id=str(uuid.uuid4()), email=email, password_hash=password_hash,
        tenant_id=tenant_id, email_verified_at=verified_at,
    )
    db.add(TenantAccountRow(id=tenant_id, name=(brand_name.strip() or email.partition("@")[0])[:128]))
    db.flush()
    keys = {}
    for role in ("widget", "supervisor"):
        key = PREFIX_TEST + secrets.token_urlsafe(24)
        keys[f"{role}_key"] = key
        db.add(ApiKeyRow(id=str(uuid.uuid4()), tenant_id=tenant_id, prefix=key[:15],
                         key_hash=_hash(key), role=role, mode="test", reveal_once=seal(key)))
    db.add(owner)
    db.flush()
    return owner, keys


def signup(email: str, password: str, session_factory=SessionLocal, *, brand_name: str = "") -> dict:
    """Internal legacy provisioning helper. Public signup uses mailbox verification."""
    from sqlalchemy.exc import IntegrityError

    cleaned = (email or "").strip().lower()
    if not valid_email(cleaned):
        raise ValueError("Enter a valid email")
    if not 8 <= len(password or "") <= 256:
        raise ValueError("Password must be at least 8 characters")
    try:
        with session_factory() as db:
            if db.scalar(select(OwnerAccountRow.id).where(OwnerAccountRow.email == cleaned)):
                raise ValueError("Unable to create account with these details")
            owner, keys = stage_account(db, cleaned, hash_password(password), brand_name=brand_name)
            result = {"email": cleaned, "tenant_id": owner.tenant_id, **keys}
            db.commit()
            return result
    except IntegrityError:
        raise ValueError("Unable to create account with these details") from None


def tenant_for_credentials(email: str, password: str, session_factory=SessionLocal) -> str | None:
    cleaned = (email or "").strip().lower()
    with session_factory() as db:
        row = db.execute(
            select(OwnerAccountRow).where(OwnerAccountRow.email == cleaned)
        ).scalar_one_or_none()
        if row is not None:
            if row.password_hash.startswith("oidc-only$"):
                verify_password(password, _DUMMY_PASSWORD_HASH)
                return None
            from identity.security_sessions import credential
            if credential("owner",row.id,db) and verify_password(password, row.password_hash):
                return row.tenant_id
            return None
    verify_password(password,_DUMMY_PASSWORD_HASH)
    from identity.owner_session import credentials_match

    if credentials_match(cleaned, password):
        return "zepto"
    return None
