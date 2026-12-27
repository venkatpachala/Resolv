"""Bearer resolution for /v1 routes. Header auth stays when no key is sent."""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException, Request

from controlplane.keys import AuthError, Principal, authenticate


def bearer_principal(request: Request) -> Optional[Principal]:
    header = request.headers.get("authorization") or ""
    if not header.lower().startswith("bearer "):
        return None
    token = header.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="invalid api key")
    try:
        return authenticate(token)
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


def session_principal(request: Request) -> Optional[Principal]:
    """Bearer key wins. An owner cookie is that tenant's supervisor in test mode."""
    if request.headers.get("authorization", "").lower().startswith("session "):
        return None
    principal = bearer_principal(request)
    if principal is not None:
        return principal
    from identity.owner_session import COOKIE_NAME
    from identity.security_sessions import lookup
    from controlplane.keys import tenant_record

    owner = lookup(request.cookies.get(COOKIE_NAME),'owner')
    if not owner:
        return None
    tenant_id=owner['tenant_id']
    from identity.request_auth import cached,remember
    from datetime import datetime,timedelta
    previous=cached('owner-principal',owner['id'])
    if previous is not None:return previous
    row = tenant_record(tenant_id)
    result = Principal(
        key_id="owner:"+owner["actor_id"],
        tenant_id=tenant_id,
        role="supervisor",
        mode="test",
        prefix="owner",
        sandbox_passed_at=None if row is None else row.sandbox_passed_at,
        killed_at=None if row is None else row.killed_at,
    )
    # Only GET/HEAD request scopes retain this snapshot. Mutable writes resolve
    # authority again; the owner session itself is checked before every hit.
    remember('owner-principal',owner['id'],result,datetime.utcnow()+timedelta(minutes=30))
    return result


def require_principal(request: Request, *, required_detail: str = "api key required") -> Principal:
    principal = session_principal(request)
    if principal is None:
        raise HTTPException(status_code=401, detail=required_detail)
    return principal
