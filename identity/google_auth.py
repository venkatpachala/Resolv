"""Google authorization-code exchange and single-use browser request state."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
import hmac
import os
import re
import secrets
from urllib.parse import urlsplit

from authlib.common.errors import AuthlibBaseError
from authlib.integrations.httpx_client import OAuth2Client
import httpx2
from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import KeySet
from sqlalchemy import delete, text
from sqlalchemy.orm import Session

from controlplane.settings import production
from controlplane.shared_limits import allow
from controlplane.vault import _cipher, open_seal, seal
from db.session import SessionLocal
from identity.accounts import valid_email
from identity.security_sessions import digest

AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
JWKS_ENDPOINT = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")
CALLBACK_PATH = "/v1/auth/google/callback"
FLOW_COOKIE = "__Host-d2c_google_flow"
FLOW_TTL_SECONDS = 600
_FLOW_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


class GoogleFlowError(ValueError):
    """A callback failure with no raw provider request or response data."""


class GoogleRateLimited(GoogleFlowError):
    """Google authorization attempts exceeded the source quota."""


@dataclass(frozen=True)
class GoogleConfig:
    client_id: str
    client_secret: str = field(repr=False)
    origin: str

    @property
    def redirect_uri(self) -> str:
        return self.origin + CALLBACK_PATH

    @classmethod
    def from_env(cls) -> GoogleConfig | None:
        if os.getenv("RESOLV_GOOGLE_OAUTH_ENABLED") != "1":
            return None
        client_id = os.getenv("RESOLV_GOOGLE_CLIENT_ID", "").strip()
        client_secret = os.getenv("RESOLV_GOOGLE_CLIENT_SECRET", "").strip()
        origin = os.getenv("PUBLIC_APP_URL", "").strip()
        if not client_id or not client_secret or "\\" in origin or any(ord(c) <= 32 for c in origin):
            return None
        try:
            url = urlsplit(origin)
            port = url.port
        except ValueError:
            return None
        if not url.hostname or url.username is not None or url.password is not None:
            return None
        if url.path not in {"", "/"} or url.query or url.fragment or port == 0:
            return None
        local = not production() and url.hostname in {"localhost", "127.0.0.1", "::1"}
        if url.scheme != "https" and not (url.scheme == "http" and local):
            return None
        try:
            _cipher()
        except ValueError:
            return None
        return cls(client_id, client_secret, f"{url.scheme}://{url.netloc}")


@dataclass(frozen=True)
class GoogleAttempt:
    nonce_digest: str = field(repr=False)
    verifier: str = field(repr=False)
    return_to: str


@dataclass(frozen=True)
class GoogleIdentity:
    subject: str
    email: str = field(repr=False)
    mailbox_authoritative: bool


def _client(config: GoogleConfig, **options) -> OAuth2Client:
    return OAuth2Client(
        config.client_id,
        config.client_secret,
        scope="openid email",
        redirect_uri=config.redirect_uri,
        token_endpoint_auth_method="client_secret_post",
        code_challenge_method="S256",
        timeout=5.0,
        follow_redirects=False,
        trust_env=False,
        **options,
    )


def _bind_request(db: Session, state_id: str) -> None:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.oauth_state', :state_id, true)"), {"state_id": state_id})


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def begin(config: GoogleConfig, return_to: str, source: str) -> tuple[str, str]:
    """Return a provider redirect and an independent HttpOnly cookie capability."""
    from db.models import OAuthRequestRow

    if not allow("google-start-source:" + source, 20, 900):
        raise GoogleRateLimited("Google sign-in is rate limited")
    state, nonce, binding, verifier = (secrets.token_urlsafe(32) for _ in range(4))
    with _client(config) as client:
        authorization_url, _ = client.create_authorization_url(
            AUTHORIZATION_ENDPOINT, state=state, nonce=nonce, code_verifier=verifier,
        )
    state_id = digest(state)
    with SessionLocal() as db:
        _bind_request(db, state_id)
        db.add(OAuthRequestRow(
            id=state_id,
            browser_digest=digest(binding),
            nonce_digest=digest(nonce),
            sealed_verifier=seal(verifier),
            return_to=return_to,
            expires_at=_utcnow() + timedelta(seconds=FLOW_TTL_SECONDS),
        ))
        db.commit()
    return authorization_url, binding


def consume(state: str | None, binding: str | None) -> GoogleAttempt | None:
    """Claim the flow once, including across parallel gateway workers."""
    from db.models import OAuthRequestRow

    if not state or not binding or not _FLOW_TOKEN.fullmatch(state) or not _FLOW_TOKEN.fullmatch(binding):
        return None
    state_id = digest(state)
    with SessionLocal() as db:
        _bind_request(db, state_id)
        row = db.execute(
            delete(OAuthRequestRow).where(
                OAuthRequestRow.id == state_id,
                OAuthRequestRow.browser_digest == digest(binding),
                OAuthRequestRow.expires_at > _utcnow(),
            ).returning(
                OAuthRequestRow.nonce_digest,
                OAuthRequestRow.sealed_verifier,
                OAuthRequestRow.return_to,
            )
        ).one_or_none()
        db.commit()
    if row is None:
        return None
    try:
        verifier = open_seal(row.sealed_verifier)
    except ValueError:
        raise GoogleFlowError("Google request unavailable") from None
    if not _FLOW_TOKEN.fullmatch(verifier):
        raise GoogleFlowError("Google request unavailable")
    return GoogleAttempt(row.nonce_digest, verifier, row.return_to)


def _read_identity(token: str, key_set: KeySet, config: GoogleConfig, attempt: GoogleAttempt) -> GoogleIdentity:
    claims = jwt.decode(token, key_set, algorithms=["RS256"]).claims
    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise GoogleFlowError("Google identity issuer invalid")
    jwt.JWTClaimsRegistry(
        aud={"essential": True, "value": config.client_id},
        exp={"essential": True},
        iat={"essential": True},
        sub={"essential": True},
    ).validate(claims)
    if any(type(claims[key]) is not int for key in ("iat", "exp")):
        raise GoogleFlowError("Google identity timestamps invalid")
    if claims["exp"] <= claims["iat"]:
        raise GoogleFlowError("Google identity timestamps invalid")
    audience = claims["aud"]
    if audience not in (config.client_id, [config.client_id]) or claims.get("azp", config.client_id) != config.client_id:
        raise GoogleFlowError("Google identity audience invalid")
    nonce = claims.get("nonce")
    if not isinstance(nonce, str) or not _FLOW_TOKEN.fullmatch(nonce) or not hmac.compare_digest(digest(nonce), attempt.nonce_digest):
        raise GoogleFlowError("Google identity nonce mismatch")
    subject, email = claims["sub"], claims.get("email")
    if not isinstance(subject, str) or not subject.isascii() or not subject.isprintable() or len(subject) > 255:
        raise GoogleFlowError("Google subject invalid")
    if claims.get("email_verified") is not True or not isinstance(email, str) or not valid_email(email):
        raise GoogleFlowError("Google email is not verified")
    email = email.lower()
    domain = email.rsplit("@", 1)[1]
    hosted_domain = claims.get("hd")
    authoritative = domain == "gmail.com" or (isinstance(hosted_domain, str) and hosted_domain.lower() == domain)
    return GoogleIdentity(subject, email, authoritative)


def exchange(config: GoogleConfig, code: str, attempt: GoogleAttempt, *, transport=None) -> GoogleIdentity:
    """Exchange after consuming state, outside a database transaction."""
    if not code or len(code) > 2048 or any(ord(c) <= 32 or ord(c) >= 127 for c in code):
        raise GoogleFlowError("Google authorization code invalid")
    try:
        with _client(config, transport=transport) as client:
            tokens = client.fetch_token(
                TOKEN_ENDPOINT, code=code, code_verifier=attempt.verifier,
                grant_type="authorization_code",
            )
        id_token = tokens.get("id_token")
        if not isinstance(id_token, str) or not 1 <= len(id_token) <= 16384:
            raise GoogleFlowError("Google identity token unavailable")
        with httpx2.Client(timeout=5.0, follow_redirects=False, trust_env=False, transport=transport) as client:
            response = client.get(JWKS_ENDPOINT)
            response.raise_for_status()
            key_document = response.json()
            if not isinstance(key_document, dict) or not isinstance(key_document.get("keys"), list):
                raise GoogleFlowError("Google identity keys unavailable")
            keys = KeySet.import_key_set(key_document)
        return _read_identity(id_token, keys, config, attempt)
    except GoogleFlowError:
        raise
    except (AuthlibBaseError, httpx2.HTTPError, JoseError, ValueError, TypeError, KeyError):
        raise GoogleFlowError("Google identity could not be verified") from None
