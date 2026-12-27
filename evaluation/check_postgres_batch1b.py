"""Restricted-role Batch 1B qualification on disposable local PostgreSQL only."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import secrets
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker


def parallel(function):
    ready = Barrier(2)

    def invoke(index):
        ready.wait(timeout=15)
        return function(index)

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(invoke, range(2)))


def restricted_checks(runtime):
    from controlplane.mail import AuthMailSettings
    from controlplane.outbox import drain
    from controlplane.tenant_context import use_tenant
    from controlplane.vault import open_seal
    from db.migrations_v5 import REGISTRATION_SCOPE, TABLE_SCOPES
    from db.models import ApiKeyRow, OutboxRow, OwnerAccountRow, PendingRegistrationRow, TenantAccountRow
    from db.session import SessionLocal
    from identity.registration import RegistrationError, begin_registration, purge_expired_registrations, verify_email
    from identity.security_sessions import digest, lookup

    with runtime.connect() as connection:
        flags = connection.execute(text("SELECT current_user, rolsuper, rolbypassrls, version() "
                                        "FROM pg_roles WHERE rolname=current_user")).one()
        assert tuple(flags[:3]) == ("d2c_test_app", False, False)
        for table in TABLE_SCOPES:
            assert connection.scalar(text("SELECT relrowsecurity AND relforcerowsecurity FROM pg_class "
                                          "WHERE oid=to_regclass(:table)"), {"table": table})
    mailbox = uuid4().hex + "@example.test"
    settings = AuthMailSettings("resend", sender="accounts@example.test", credential="synthetic-fixture")
    token = begin_registration(mailbox, secrets.token_urlsafe(20), "Synthetic registration", "pg-device")
    duplicate = begin_registration(mailbox, secrets.token_urlsafe(20), "Parallel registration", "pg-other-device")
    pending_ids = [digest(value) for value in (token, duplicate)]
    with SessionLocal() as db:
        assert db.get(PendingRegistrationRow, pending_ids[0]) is None
        db.execute(text("SELECT set_config('app.registration_id', :id, true)"), {"id": pending_ids[1]})
        assert db.get(PendingRegistrationRow, pending_ids[0]) is None
        assert db.get(PendingRegistrationRow, pending_ids[1]) is not None
        assert db.scalar(select(OwnerAccountRow.id).where(OwnerAccountRow.email == mailbox)) is None
        assert db.scalar(select(OutboxRow.id).where(OutboxRow.tenant_id == REGISTRATION_SCOPE)) is None
    with runtime.begin() as connection:
        try:
            with connection.begin_nested():
                connection.execute(text("UPDATE pending_registrations SET email=email WHERE false"))
        except DBAPIError as exc:
            assert exc.orig.pgcode == "42501"
        else:
            raise AssertionError("Runtime could mutate pending identity columns")

    codes = []
    with use_tenant(REGISTRATION_SCOPE), SessionLocal() as db:
        for identity in pending_ids:
            row = db.scalar(select(OutboxRow).where(OutboxRow.dedup_key == f"signup-verification:{identity}:1"))
            assert row is not None
            codes.append(open_seal(row.payload_json["sealed_text"]))
    with runtime.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM pending_registrations")) == 0

    from controlplane.shared_limits import allow

    fresh_bucket = "batch1b-pg-first-window:" + uuid4().hex
    assert parallel(lambda _: allow(fresh_bucket, 2, 3600)) == [True, True]
    assert not allow(fresh_bucket, 2, 3600)

    def finalize(index):
        try:
            return verify_email((token, duplicate)[index], codes[index], "pg-verify-device")
        except RegistrationError as error:
            assert str(error) == "Unable to finish registration. Sign in or start again."
            return None

    outcomes = parallel(finalize)
    winners = [result for result in outcomes if result is not None]
    assert len(winners) == 1
    tenant, session = winners[0]
    assert lookup(session, "ops") is None and lookup(session, "owner")["tenant_id"] == tenant
    with SessionLocal() as db:
        owner = db.scalar(select(OwnerAccountRow).where(OwnerAccountRow.email == mailbox))
        assert owner.email_verified_at is not None
        assert not db.get(TenantAccountRow, tenant).live_enabled_at
        assert set(db.scalars(select(ApiKeyRow.mode).where(ApiKeyRow.tenant_id == tenant))) == {"test"}
    with use_tenant(REGISTRATION_SCOPE), SessionLocal() as db:
        jobs = db.scalars(select(OutboxRow).where(OutboxRow.dedup_key.in_(
            [f"signup-verification:{identity}:1" for identity in pending_ids],
        ))).all()
        assert len(jobs) == 2 and all(job.payload_json == {} for job in jobs)
    print("Restricted PostgreSQL OTP transaction, distinct-flow collision, canonical session and RLS PASS")

    second = begin_registration(uuid4().hex + "@example.test", secrets.token_urlsafe(20), "", "pg-third-device")
    with use_tenant(REGISTRATION_SCOPE), SessionLocal() as db:
        job = db.scalar(select(OutboxRow).where(OutboxRow.dedup_key == f"signup-verification:{digest(second)}:1"))
        code = open_seal(job.payload_json["sealed_text"])
        job.payload_json = {**job.payload_json, "delivery_mode": "resend"}
        job_id = job.id
        db.commit()
    accepted_ids = []

    def mock_provider(configuration, **values):
        assert configuration is settings
        assert runtime.pool.checkedout() == 0
        assert values["kind"] == "signup_verification" and values["job_id"] == job_id
        accepted_ids.append(values["job_id"])
        return "provider_accepted"

    with patch("controlplane.mail.auth_mail_settings", return_value=settings), patch("controlplane.mail.send_auth_email", mock_provider):
        assert drain(REGISTRATION_SCOPE) == 1
        assert drain(REGISTRATION_SCOPE) == 0
    assert accepted_ids == [job_id]
    with use_tenant(REGISTRATION_SCOPE), SessionLocal() as db:
        job = db.get(OutboxRow, job_id)
        assert job.status == "provider_accepted" and job.payload_json == {}
    def claim(_):
        try:
            return verify_email(second, code, "pg-same-verify")
        except RegistrationError:
            return None
    assert sum(item is not None for item in parallel(claim)) == 1
    purge_expired_registrations()
    print("Restricted PostgreSQL outbox lease and payload purge, one same-flow verification winner PASS")
    return {"server": flags[3].split(",")[0], "role": flags[0],
            "otp_same_and_distinct_flow_single_winner": True, "identity_rls_and_column_denial": True, "first_window_quota_atomic": True,
            "provider_double_worker_and_lease": True, "external_delivery": False}


def main():
    url = make_url(os.environ["POSTGRES_TEST_ADMIN_URL"])
    if (url.host, url.port, url.database, url.username) != ("127.0.0.1", 55432, "d2c_test", "testadmin"):
        raise RuntimeError("Use the dedicated disposable local d2c_test PostgreSQL service")
    os.environ.update(DATABASE_URL=url.render_as_string(hide_password=False), APP_ENV="test",
                      PUBLIC_APP_URL="https://example.test", OPS_SESSION_SECRET=secrets.token_hex(32),
                      AUTH_EMAIL_MODE="capture", TOOLS_MODE="mock", LIVE_REFUNDS_ENABLED="0",
                      RESOLV_GOOGLE_OAUTH_ENABLED="0", KNOWLEDGE_EMBEDDINGS="none")
    from db.migrate import apply_migrations, verify_schema
    from db.session import SessionLocal

    admin = create_engine(url)
    runtime = create_engine(url.set(username="d2c_test_app", password="integration-test-only"), pool_size=8)
    try:
        apply_migrations(admin)
        verify_schema(admin)
        SessionLocal.configure(bind=runtime)
        evidence = restricted_checks(runtime)
        output = Path(os.getenv("BATCH1B_PG_EVIDENCE", "artifacts/batch1b/postgres-batch1b.json"))
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps({"status": "PASS", **evidence}, indent=2) + "\n", encoding="utf-8")
    finally:
        runtime.dispose()
        admin.dispose()


if __name__ == "__main__":
    main()
