"""Persistent mailbox verification. A pending flow is never an owner principal."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import hashlib
import hmac
import os
import re
import secrets

from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError

from controlplane.provenance import current, provenance_scope
from controlplane.settings import production
from controlplane.shared_limits import allow
from controlplane.tenant_context import use_tenant
from db.migrations_v5 import REGISTRATION_SCOPE
from db.models import OAuthRequestRow, OutboxRow, OwnerAccountRow, PendingRegistrationRow
from db.session import SessionLocal
from identity.accounts import hash_password, stage_account
from identity.security_sessions import audit, digest, stage_owner_session

COOKIE = "d2c_registration"
FLOW_SECONDS = 1800
TOKEN_SHAPE = re.compile(r"[A-Za-z0-9_-]{43}")
MAILBOX = re.compile(
    r"[A-Za-z0-9_+%!'*=/^~?{}|&$#-]+(?:\.[A-Za-z0-9_+%!'*=/^~?{}|&$#-]+)*"
    r"@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}"
)


class RegistrationError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def valid_registration_email(email):
    return len(email) <= 254 and len(email.partition("@")[0]) <= 64 and MAILBOX.fullmatch(email) is not None


def _config():
    secret = os.getenv("AUTH_VERIFICATION_SECRET") or ("" if production() else os.getenv("OPS_SESSION_SECRET", ""))
    try:
        seconds = int(os.getenv("AUTH_VERIFICATION_TTL_SECONDS", "600"))
        cooldown = int(os.getenv("AUTH_VERIFICATION_RESEND_SECONDS", "60"))
        attempts = int(os.getenv("AUTH_VERIFICATION_MAX_ATTEMPTS", "5"))
    except ValueError:
        raise RegistrationError("Email verification is temporarily unavailable.", 503) from None
    if len(secret) < 32 or not (60 <= seconds <= 900 and 15 <= cooldown <= 600 and 1 <= attempts <= 10):
        raise RegistrationError("Email verification is temporarily unavailable.", 503)
    return secret.encode(), seconds, cooldown, attempts


def _require_mail(email):
    from controlplane.mail import MailConfigurationError, auth_mail_settings, synthetic_mailbox

    try:
        mode = auth_mail_settings().mode
        if mode in {"capture", "smtp_sink"} and not synthetic_mailbox(email):
            raise RegistrationError("Use a synthetic email address in this environment.", 422)
        if mode != "disabled":
            return
    except MailConfigurationError:
        pass
    raise RegistrationError("Email verification is temporarily unavailable.", 503)


def flow_csrf(token):
    if not token or not TOKEN_SHAPE.fullmatch(token):
        return ""
    secret, *_ = _config()
    return hmac.new(secret, ("registration-csrf:" + token).encode(), hashlib.sha256).hexdigest()


def _otp_digest(secret, row_id, generation, code):
    return hmac.new(secret, f"registration-otp:{row_id}:{generation}:{code}".encode(), hashlib.sha256).hexdigest()


def _scope(db, name, value):
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config(:setting, :value, true)"), {"setting": name, "value": value})


def _pending(db, token, *, lock=False):
    if not token or not TOKEN_SHAPE.fullmatch(token):
        return None
    if lock and db.bind.dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    row_id = digest(token)
    _scope(db, "app.registration_id", row_id)
    return db.get(PendingRegistrationRow, row_id, with_for_update=lock)


def _mail_key(row):
    return f"signup-verification:{row.id}:{row.generation}"


def _purge_mail(db, row):
    job = db.scalar(select(OutboxRow).where(
        OutboxRow.tenant_id == REGISTRATION_SCOPE, OutboxRow.dedup_key == _mail_key(row),
    ))
    if job:
        job.payload_json = {}
        if job.status == "pending":
            job.status = "dead"
            job.last_error = "verification_superseded"


def _issue_code(db, row, now, config):
    from controlplane.outbox import enqueue_auth_email

    secret, ttl, cooldown, _ = config
    code = f"{secrets.randbelow(1_000_000):06d}"
    if hmac.compare_digest(row.otp_digest or "", _otp_digest(secret, row.id, row.generation, code)):
        # Select independently among all other values without repeated sampling.
        candidate = secrets.randbelow(999_999)
        code = f"{candidate + (candidate >= int(code)):06d}"
    row.generation += 1
    row.attempts = 0
    row.otp_digest = _otp_digest(secret, row.id, row.generation, code)
    row.code_expires_at = min(row.expires_at, now + timedelta(seconds=ttl))
    row.resend_after = now + timedelta(seconds=cooldown)
    if row.password_hash is not None:
        enqueue_auth_email(db, tenant_id=REGISTRATION_SCOPE, key=_mail_key(row), kind="signup_verification",
                           to=row.email, subject="Verify your Resolv email",
                           text=code, expires_at=row.code_expires_at)


def _rate(action, email, source, *, source_limit, email_limit, window):
    # Mailbox and source quotas persist across challenges, resends and processes.
    if not allow(f"registration:{action}:source:{source}", source_limit, window):
        raise RegistrationError("Too many attempts. Try again later.", 429)
    if not allow(f"registration:{action}:mailbox:{email}", email_limit, window):
        raise RegistrationError("Too many attempts. Try again later.", 429)


def begin_registration(email, password, brand, source):
    if current() == "TEST":
        raise RegistrationError("Registration is unavailable in merchant Test.", 403)
    config = _config()
    email = email.strip().lower()
    if not valid_registration_email(email) or not 8 <= len(password) <= 256 or len(brand) > 128:
        raise RegistrationError("Enter a valid email, password and brand name.", 422)
    _require_mail(email)
    _rate("mail", email, source, source_limit=20, email_limit=5, window=3600)
    token = secrets.token_urlsafe(32)
    now = datetime.utcnow()
    password_hash = hash_password(password)  # Identical password work on the duplicate path.
    with use_tenant(REGISTRATION_SCOPE), provenance_scope("LIVE"), SessionLocal() as db:
        _scope(db, "app.registration_id", digest(token))
        exists = db.scalar(select(OwnerAccountRow.id).where(OwnerAccountRow.email == email))
        row = PendingRegistrationRow(
            id=digest(token), email=email, brand=brand, password_hash=None if exists else password_hash,
            generation=0, expires_at=now + timedelta(seconds=FLOW_SECONDS),
        )
        db.add(row)
        _issue_code(db, row, now, config)
        db.commit()
    return token


@dataclass(frozen=True)
class VerificationView:
    email: str
    masked_email: str
    resend_seconds: int
    challenge_exhausted: bool
    verification_expired: bool
    flow_expired: bool


def verification_view(token):
    now = datetime.utcnow()
    _, _, _, max_attempts = _config()
    with SessionLocal() as db:
        row = _pending(db, token)
        if row is None:
            return None
        local, _, domain = row.email.partition("@")
        return VerificationView(
            email=row.email, masked_email=f"{local[:1]}***@{domain}",
            resend_seconds=max(0, int((row.resend_after - now).total_seconds() + 0.999)),
            challenge_exhausted=row.attempts >= max_attempts,
            verification_expired=row.code_expires_at <= now, flow_expired=row.expires_at <= now,
        )


def resend_verification(token, source):
    config = _config()
    view = verification_view(token)
    if view is None or view.flow_expired:
        raise RegistrationError("Start again to request a new code.")
    if view.resend_seconds:
        raise RegistrationError("Wait before requesting another code.", 429)
    _require_mail(view.email)
    _rate("mail", view.email, source, source_limit=20, email_limit=5, window=3600)
    with use_tenant(REGISTRATION_SCOPE), provenance_scope("LIVE"), SessionLocal() as db:
        row = _pending(db, token, lock=True)
        now = datetime.utcnow()
        if row is None or row.expires_at <= now:
            raise RegistrationError("Start again to request a new code.")
        if row.resend_after > now:
            raise RegistrationError("Wait before requesting another code.", 429)
        _purge_mail(db, row)
        _issue_code(db, row, now, config)
        db.commit()


def verify_email(token, code, source):
    secret, _, _, max_attempts = _config()
    view = verification_view(token)
    if view is None or view.flow_expired:
        raise RegistrationError("The code is invalid or expired.")
    _rate("verify", view.email, source, source_limit=40, email_limit=16, window=3600)
    with use_tenant(REGISTRATION_SCOPE), SessionLocal() as db:
        row = _pending(db, token, lock=True)
        now = datetime.utcnow()
        if row is None or row.code_expires_at <= now or row.attempts >= max_attempts:
            raise RegistrationError("The code is invalid, expired, or out of attempts.")
        submitted = _otp_digest(secret, row.id, row.generation, code)
        if not hmac.compare_digest(submitted, row.otp_digest) or row.password_hash is None:
            row.attempts += 1
            if row.attempts >= max_attempts:
                _purge_mail(db, row)
            db.commit()
            raise RegistrationError("The code is invalid, expired, or out of attempts.")
        try:
            with db.begin_nested():
                account, _ = stage_account(db, row.email, row.password_hash, brand_name=row.brand, verified_at=now)
                owner_token = stage_owner_session(db, account, now)
                tenant = account.tenant_id
                audit(db, "owner", account.id, "email_verified", account.id, tenant)
        except IntegrityError:
            # Another browser verified first. The losing transaction cannot leave a tenant behind.
            owner_token = None
        _purge_mail(db, row)
        db.delete(row)
        db.commit()
    if owner_token is None:
        raise RegistrationError("Unable to finish registration. Sign in or start again.")
    return tenant, owner_token


def verification_eligible(db, dedup_key):
    """Called just before delivery, within the worker's reserved scope."""
    parts = dedup_key.split(":")
    if len(parts) != 3 or parts[0] != "signup-verification" or not parts[2].isdigit():
        return False
    _, identity, generation = parts
    _scope(db, "app.registration_id", identity)
    row = db.get(PendingRegistrationRow, identity)
    if row is None or row.password_hash is None:
        return False
    try:
        _, _, _, attempts = _config()
    except RegistrationError:
        return False
    return row.generation == int(generation) and row.code_expires_at > datetime.utcnow() and row.attempts < attempts


def purge_expired_registrations():
    """Bounded worker sweep of expired pre-authentication state."""
    now = datetime.utcnow()
    with SessionLocal() as db:
        _scope(db, "app.auth_cleanup", "1")
        for table in (PendingRegistrationRow, OAuthRequestRow):
            expired = select(table.id).where(table.expires_at <= now).order_by(table.expires_at).limit(100)
            db.execute(delete(table).where(table.id.in_(expired)))
        db.commit()
