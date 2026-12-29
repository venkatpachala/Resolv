"""Resolve a validated Google identity to a canonical merchant session."""

from datetime import datetime
import secrets

from sqlalchemy.exc import IntegrityError

from db.models import FederatedIdentityRow, OwnerAccountRow
from db.session import SessionLocal
from identity.accounts import stage_account
from identity.google_auth import GoogleFlowError
from identity.registration import _scope, valid_registration_email
from identity.security_sessions import audit, digest, stage_owner_session


def google_session(identity):
    if not valid_registration_email(identity.email):
        raise GoogleFlowError("invalid_mailbox")
    identifier = digest("google:" + identity.subject)
    now = datetime.utcnow()
    try:
        with SessionLocal() as db:
            _scope(db, "app.federated_id", identifier)
            link = db.get(FederatedIdentityRow, identifier)
            if link is not None:
                if link.provider != "google" or link.subject != identity.subject:
                    raise GoogleFlowError("identity_unavailable")
                owner = db.get(OwnerAccountRow, link.owner_id, with_for_update=True)
                if owner is None or owner.email_verified_at is None:
                    raise GoogleFlowError("owner_unavailable")
                created = False
            else:
                if not identity.mailbox_authoritative:
                    raise GoogleFlowError("mailbox_not_authoritative")
                # Existing owners retain control. The unique email constraint is
                # the final arbiter when independent registrations race.
                from sqlalchemy import select
                if db.scalar(select(OwnerAccountRow.id).where(OwnerAccountRow.email == identity.email)):
                    raise GoogleFlowError("ownership_proof_required")
                owner, _ = stage_account(db, identity.email, "oidc-only$" + secrets.token_hex(32), verified_at=now)
                db.add(FederatedIdentityRow(id=identifier, provider="google", subject=identity.subject, owner_id=owner.id))
                created = True
            token = stage_owner_session(db, owner, now)
            audit(db, "owner", owner.id, "google_signup" if created else "google_login", owner.id, owner.tenant_id)
            db.commit()
            return token, created
    except (IntegrityError, ValueError) as exc:
        if isinstance(exc, GoogleFlowError):
            raise
        raise GoogleFlowError("owner_unavailable") from None
