"""Persistent owner authentication; never accepts ops credentials or stateless cookies."""
from typing import Optional
from datetime import datetime
from sqlalchemy import select
from db.session import SessionLocal
from db.models import OwnerAccountRow
from identity.security_sessions import issue,lookup,revoke
COOKIE_NAME='d2c_owner'
TTL_SECONDS=12*60*60
OWNER_EMAIL='ops@zepto.local'


def credentials_match(email,password):
    return False  # Legacy shared ops-password merchant fallback removed.


def issue_owner_token(tenant_id='zepto',*,now=None,password=None):
    with SessionLocal()as db:
        row=db.execute(select(OwnerAccountRow).where(OwnerAccountRow.tenant_id==tenant_id)).scalars().first()
        if row is None:raise ValueError('Account unavailable')
        actor=row.id
    return issue('owner',actor,tenant_id,datetime.utcfromtimestamp(now)if now is not None else None,expected_password=password)


def read_owner(token:Optional[str],*,now=None):
    row=lookup(token,'owner',datetime.utcfromtimestamp(now)if now is not None else None)
    return row['tenant_id']if row else None
