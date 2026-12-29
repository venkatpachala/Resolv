"""Synthetic mailbox verification through the canonical gateway."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import secrets
from threading import Barrier
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from tests.registration_helpers import captured_registration_code
from db.models import ApiKeyRow, OutboxRow, OwnerAccountRow, PendingRegistrationRow, TenantAccountRow
from db.session import SessionLocal, init_db
from gateway.main import app
from identity.registration import COOKIE
from identity.security_sessions import digest


def browser():
    value = uuid4().int
    return TestClient(app, base_url="https://example.test", follow_redirects=False,
                      client=(f"198.19.{(value >> 8) % 256}.{value % 256}", 49152))


def address():
    return uuid4().hex + "@example.test"


def start(client, email, password=None):
    result = client.post("/signup", json={"email": email, "password": password or secrets.token_urlsafe(20),
                                         "brand": "Disposable brand"})
    assert result.status_code == 202, result.text
    assert result.json()["status"] == "verification_required"
    assert set(result.json()) == {"status", "message", "csrf_token"}
    assert "Secure" in result.headers["set-cookie"] and "HttpOnly" in result.headers["set-cookie"]
    assert not result.cookies.get("d2c_owner")
    return result.cookies[COOKIE], result.json()["csrf_token"]


def verify(client, code, proof, **headers):
    return client.post("/v1/auth/verify-email", json={"code": code}, headers={"X-CSRF-Token": proof, **headers})


def stored_pending(token):
    with SessionLocal() as db:
        return db.get(PendingRegistrationRow, digest(token))


def test_pending_has_no_authority_then_verifies_once(monkeypatch, caplog):
    monkeypatch.setenv("PUBLIC_APP_URL", "https://example.test")
    init_db()
    email = address()
    password = secrets.token_urlsafe(20)
    with browser() as client:
        token, proof = start(client, email, password)
        code = captured_registration_code(token)
        row = stored_pending(token)
        assert row.password_hash.startswith("pbkdf2$")
        assert row.password_hash != password and row.otp_digest not in {code, digest(code)}
        with SessionLocal() as db:
            assert db.scalar(select(OwnerAccountRow.id).where(OwnerAccountRow.email == email)) is None
        assert client.get("/v1/auth/session").status_code == 401
        assert client.get("/v1/desk/setup").status_code == 401
        assert client.post("/login", json={"email": email, "password": password}).status_code == 401
        assert verify(client, code, "").status_code == 403
        assert verify(client, code, proof, Origin="https://untrusted.example.test").status_code == 403
        assert stored_pending(token).attempts == 0
        result = verify(client, code, proof)
        assert result.status_code == 200 and set(result.json()) == {"ok", "tenant_id"}
        assert COOKIE not in client.cookies and client.cookies.get("d2c_owner")
        tenant = result.json()["tenant_id"]
        assert stored_pending(token) is None
        with SessionLocal() as db:
            owner = db.scalar(select(OwnerAccountRow).where(OwnerAccountRow.email == email))
            assert owner.email_verified_at and owner.tenant_id == tenant
            assert db.get(TenantAccountRow, tenant).live_enabled_at is None
            assert set(db.scalars(select(ApiKeyRow.mode).where(ApiKeyRow.tenant_id == tenant))) == {"test"}
            assert db.scalar(select(OutboxRow).where(OutboxRow.dedup_key == f"signup-verification:{digest(token)}:1")).payload_json == {}
        assert client.get("/v1/auth/session").json()["tenant_id"] == tenant
        assert client.get("/v1/ops/session").status_code == 401
        with browser() as replay:
            replay.cookies.set(COOKIE, token)
            assert verify(replay, code, proof).status_code == 400
        for raw in (token, code, password):
            assert raw not in result.text and raw not in caplog.text
        client.post("/logout")
        assert client.get("/v1/auth/session").status_code == 401
        assert client.post("/login", json={"email": email, "password": password}).status_code == 200


def test_expiry_attempt_exhaustion_resend_invalidation_and_mailbox_quota():
    init_db()
    email = address()
    with browser() as client:
        token, proof = start(client, email)
        code = captured_registration_code(token)
        wrong = str((int(code) + 1) % 1_000_000).zfill(6)
        for _ in range(5):
            assert verify(client, wrong, proof).status_code == 400
        assert stored_pending(token).attempts == 5
        assert verify(client, code, proof).status_code == 400
        resend = lambda: client.post("/v1/auth/resend-verification", headers={"X-CSRF-Token": proof}, json={})
        assert resend().status_code == 429
        with SessionLocal() as db:
            row = db.get(PendingRegistrationRow, digest(token))
            row.resend_after = datetime.utcnow() - timedelta(seconds=1)
            row.code_expires_at = row.resend_after
            db.commit()
        assert resend().status_code == 200
        code2 = captured_registration_code(token)
        assert code2 != code
        assert verify(client, code, proof).status_code == 400
        with SessionLocal() as db:
            row = db.get(PendingRegistrationRow, digest(token))
            row.code_expires_at = datetime.utcnow() - timedelta(seconds=1)
            db.commit()
        assert verify(client, code2, proof).status_code == 400
        assert stored_pending(token).attempts == 1
        for _ in range(3):
            with browser() as visitor:
                start(visitor, email)
        with browser() as visitor:
            assert visitor.post("/signup", json={"email": email, "password": secrets.token_urlsafe(20)}).status_code == 429


def test_duplicate_response_generic_and_concurrent_verification_single_winner():
    init_db()
    email = address()
    with browser() as first, browser() as second:
        left, proof_left = start(first, email)
        right, proof_right = start(second, email)
        pending = [(first, left, proof_left), (second, right, proof_right)]
        prepared = [(caller, captured_registration_code(token), proof) for caller, token, proof in pending]
        barrier = Barrier(2)

        def submit(item):
            caller, code, proof = item
            barrier.wait(timeout=10)
            return verify(caller, code, proof)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, prepared))
        assert sorted(result.status_code for result in results) == [200, 400]
        assert sum(bool(result.cookies.get("d2c_owner")) for result in results) == 1
    with browser() as duplicate:
        token, _ = start(duplicate, email)
        assert stored_pending(token).password_hash is None
        with SessionLocal() as db:
            assert db.scalar(select(func.count()).select_from(OwnerAccountRow).where(OwnerAccountRow.email == email)) == 1
            assert db.scalar(select(OutboxRow).where(OutboxRow.dedup_key == f"signup-verification:{digest(token)}:1")) is None


def test_missing_mail_configuration_queues_nothing(monkeypatch):
    init_db()
    monkeypatch.setenv("AUTH_EMAIL_MODE", "disabled")
    with browser() as client:
        result = client.post("/signup", json={"email": address(), "password": secrets.token_urlsafe(20)})
        assert result.status_code == 503 and COOKIE not in result.cookies
