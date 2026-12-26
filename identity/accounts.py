"""Brand signup. One email owns one tenant. The password is stored as a hash."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid

from sqlalchemy import select

from controlplane.keys import ensure_tenant, issue_key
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

def signup(email: str, password: str, session_factory=SessionLocal, *, brand_name: str = "") -> dict:
    cleaned = (email or "").strip().lower()
    if not valid_email(cleaned):
        raise ValueError("Enter a valid email")
    if not 8 <= len(password or "") <= 256:
        raise ValueError("Password must be at least 8 characters")
    with session_factory() as db:
        existing = db.execute(
            select(OwnerAccountRow).where(OwnerAccountRow.email == cleaned)
        ).scalar_one_or_none()
        if existing is not None:
            raise ValueError("Unable to create account with these details")
    local = re.sub(r"[^a-z0-9]", "", cleaned.split("@", 1)[0])[:16] or "brand"
    tenant_id = f"{local}{secrets.token_hex(3)}"
    from db.models import TenantAccountRow,ApiKeyRow
    from controlplane.keys import PREFIX_TEST,_hash
    from sqlalchemy.exc import IntegrityError
    widget_key=PREFIX_TEST+secrets.token_urlsafe(24)
    supervisor_key=PREFIX_TEST+secrets.token_urlsafe(24)
    try:
        with session_factory() as db:
            db.add(TenantAccountRow(id=tenant_id,name=(brand_name.strip() or cleaned.split('@')[0])[:128]))
            db.flush()
            for role,key in (('widget',widget_key),('supervisor',supervisor_key)):
                db.add(ApiKeyRow(id=str(uuid.uuid4()),tenant_id=tenant_id,prefix=key[:15],key_hash=_hash(key),role=role,mode='test',reveal_once=__import__('controlplane.vault',fromlist=['seal']).seal(key)))
            db.add(OwnerAccountRow(id=str(uuid.uuid4()),email=cleaned,password_hash=hash_password(password),tenant_id=tenant_id))
            db.commit()
    except IntegrityError:
        raise ValueError('Unable to create account with these details') from None

    return {
        "email": cleaned,
        "tenant_id": tenant_id,
        "widget_key": widget_key,
        "supervisor_key": supervisor_key,
    }


def tenant_for_credentials(email: str, password: str, session_factory=SessionLocal) -> str | None:
    cleaned = (email or "").strip().lower()
    with session_factory() as db:
        row = db.execute(
            select(OwnerAccountRow).where(OwnerAccountRow.email == cleaned)
        ).scalar_one_or_none()
        if row is not None:
            from identity.security_sessions import credential
            if credential("owner",row.id,db) and verify_password(password, row.password_hash):
                return row.tenant_id
            return None
    verify_password(password,_DUMMY_PASSWORD_HASH)
    from identity.owner_session import credentials_match

    if credentials_match(cleaned, password):
        return "zepto"
    return None
