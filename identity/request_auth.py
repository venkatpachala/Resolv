"""Request-local read authentication snapshots; never a cross-request cache.

Sensitive/mutating requests always resolve current persisted authority. Read-only
requests may reuse an already verified principal within their single middleware
lifetime, checking the stored expiry boundary on every access.
"""
from contextvars import ContextVar
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from functools import wraps
from typing import Any


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    actor_id: str
    tenant_id: str | None
    credential_domain: str
    session_identity: str  # persisted digest, never raw cookie material
    role: str
    authorized_capabilities: tuple[str, ...]


@dataclass
class _RequestAuth:
    read_only: bool
    entries: dict[tuple[str, str], tuple[Any, datetime]] = field(default_factory=dict)
    principals: dict[str, AuthenticatedPrincipal] = field(default_factory=dict)


# GET is not sufficient: legacy installation pages consume reveal-once keys.
_SAFE_READ_PATHS = frozenset({'/v1/auth/session','/v1/ops/session','/v1/desk/dashboard','/v1/desk/cases'})


_current: ContextVar[_RequestAuth | None] = ContextVar('request_auth_snapshot', default=None)


@contextmanager
def request_auth(method, *, path=None):
    # path=None is explicit internal/test opt-in; HTTP middleware always supplies
    # its server-resolved path. New routes never inherit caching automatically.
    read_only = method in {'GET', 'HEAD'} and (path is None or path in _SAFE_READ_PATHS)
    token = _current.set(_RequestAuth(read_only))
    try:yield
    finally:_current.reset(token)


def scoped_request(fn):
    @wraps(fn)
    async def wrapped(request, *args, **kwargs):
        with request_auth(request.method,path=request.url.path):return await fn(request, *args, **kwargs)
    return wrapped


def cached(kind, identity, *, now=None):
    scope = _current.get()
    if scope is None or not scope.read_only:return None
    entry = scope.entries.get((kind, identity))
    if entry is None:return None
    value, expires = entry
    if expires <= (now or datetime.utcnow()):
        scope.entries.pop((kind, identity), None)
        return None
    return value


def remember(kind, identity, value, expires):
    scope = _current.get()
    if scope is not None and scope.read_only:scope.entries[(kind, identity)] = (value, expires)


def remember_principal(row):
    scope = _current.get()
    if scope is None:return
    domain = row['domain']
    scope.principals[domain] = AuthenticatedPrincipal(
        actor_id=row['actor_id'], tenant_id=row['tenant_id'], credential_domain=domain,
        session_identity=row['id'], role='owner' if domain == 'owner' else 'ops',
        authorized_capabilities=('merchant:read',) if domain == 'owner' else ('operations:read',))


def principal(domain):
    scope = _current.get()
    return scope.principals.get(domain) if scope is not None else None


def forget_session(domain, identity):
    scope = _current.get()
    if scope is not None:
        scope.entries.pop(('session:'+domain, identity), None)
        scope.entries.pop(('owner-principal', identity), None)
        scope.principals.pop(domain, None)
