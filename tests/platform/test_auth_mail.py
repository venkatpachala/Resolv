"""Deterministic Resolv merchant email checks with disposable storage."""
from datetime import datetime, timedelta
from email import policy
from email.parser import BytesParser
import json
import socketserver
from threading import Thread
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select

from controlplane.mail import MailConfigurationError, auth_mail_settings
from controlplane.outbox import drain
from controlplane.provenance import provenance_scope
from controlplane.vault import open_seal
from db.models import OutboxRow, PendingRegistrationRow
from db.session import SessionLocal, init_db
from identity.registration import REGISTRATION_SCOPE, begin_registration
from identity.security_sessions import digest


@pytest.fixture
def addresses(monkeypatch):
    init_db()
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("AUTH_VERIFICATION_SECRET", "synthetic-registration-secret-for-mail-tests")
    monkeypatch.setenv("AUTH_EMAIL_FROM", "accounts@example.test")
    monkeypatch.setenv("AUTH_SMTP_USERNAME", "")
    monkeypatch.setenv("AUTH_SMTP_PASSWORD", "")
    return uuid4().hex + "@example.test", uuid4().hex


def _registration(addresses):
    email, source = addresses
    return digest(begin_registration(email, "synthetic-mail-test-password", "Synthetic", source))


def _job(db, pending_id):
    return db.scalars(select(OutboxRow).where(
        OutboxRow.dedup_key == f"signup-verification:{pending_id}:1",
    )).one()


def _resend_mode(monkeypatch):
    monkeypatch.setenv("AUTH_EMAIL_MODE", "resend")
    monkeypatch.setenv("AUTH_RESEND_API_KEY", "synthetic-provider-value")


def _mock_http(monkeypatch, handler):
    client = httpx.Client
    monkeypatch.setattr("controlplane.mail.httpx.Client", lambda **kwargs: client(
        transport=httpx.MockTransport(handler), **kwargs,
    ))


def test_mail_mode_is_explicit_and_local_capture_cannot_run_in_production(monkeypatch):
    monkeypatch.delenv("AUTH_EMAIL_MODE", raising=False)
    monkeypatch.setenv("SMTP_HOST", "legacy-relay.example.test")
    assert auth_mail_settings().mode == "disabled"
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("AUTH_EMAIL_MODE", "capture")
    with pytest.raises(MailConfigurationError, match="disposable test"):
        auth_mail_settings()
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("AUTH_EMAIL_MODE", "smtp_sink")
    monkeypatch.setenv("AUTH_EMAIL_FROM", "accounts@example.test")
    monkeypatch.setenv("AUTH_SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("AUTH_SMTP_USERNAME", "")
    monkeypatch.setenv("AUTH_SMTP_PASSWORD", "")
    with pytest.raises(MailConfigurationError, match="loopback"):
        auth_mail_settings()
    monkeypatch.setenv("AUTH_EMAIL_FROM", "@example.test")
    with pytest.raises(MailConfigurationError, match="sender address"):
        auth_mail_settings()


def test_capture_has_no_network_and_cannot_be_sent_after_provider_switch(addresses, monkeypatch):
    monkeypatch.setenv("AUTH_EMAIL_MODE", "capture")
    pending = _registration(addresses)
    with SessionLocal() as db:
        encrypted = _job(db, pending).payload_json["sealed_text"]
        assert encrypted.startswith("enc:v2:")
        assert len(open_seal(encrypted)) == 6
    _mock_http(monkeypatch, lambda request: pytest.fail("capture attempted network delivery"))
    with provenance_scope("TEST"):
        assert drain(REGISTRATION_SCOPE) == 0
    assert drain(REGISTRATION_SCOPE) == 0
    _resend_mode(monkeypatch)
    assert drain(REGISTRATION_SCOPE) == 0
    with SessionLocal() as db:
        retired = _job(db, pending)
        assert retired.status == "dead" and retired.payload_json == {}
        assert retired.last_error == "auth_message_obsolete"


def test_provider_restart_retries_same_idempotency_key_and_erases_body(addresses, monkeypatch):
    _resend_mode(monkeypatch)
    pending = _registration(addresses)
    simulated = {}
    calls = []

    def accept_once(request):
        assert str(request.url) == "https://api.resend.com/emails"
        assert request.headers["authorization"] == "Bearer synthetic-provider-value"
        assert SessionLocal.kw["bind"].pool.checkedout() == 0
        key = request.headers["idempotency-key"]
        body = json.loads(request.content)
        assert body["to"] == [addresses[0]]
        assert body["subject"] == "Verify your Resolv email"
        calls.append(key)
        if key not in simulated:
            simulated[key] = body
            raise httpx.ReadTimeout("Synthetic transport timed out after acceptance", request=request)
        assert body == simulated[key]
        return httpx.Response(200, json={"id": "synthetic-acceptance"})

    _mock_http(monkeypatch, accept_once)
    assert drain(REGISTRATION_SCOPE) == 0
    with SessionLocal() as db:
        row = _job(db, pending)
        assert row.status == "pending" and row.last_error == "provider_network_failure" and row.attempts == 1
        assert row.available_at > datetime.utcnow()
        assert row.payload_json["sealed_text"].startswith("enc:v2:")
        row.available_at = datetime.utcnow() - timedelta(seconds=1)
        db.commit()
    # drain reacquires its lease and opens new sessions just as a restarted worker does.
    assert drain(REGISTRATION_SCOPE) == 1
    assert drain(REGISTRATION_SCOPE) == 0
    assert len(calls) == 2 and len(simulated) == 1
    with SessionLocal() as db:
        row = _job(db, pending)
        assert row.status == "provider_accepted" and row.last_error is None and row.attempts == 2
        assert row.payload_json == {}


def test_permanent_provider_failure_retires_job_without_storing_details(addresses, monkeypatch, caplog):
    _resend_mode(monkeypatch)
    pending = _registration(addresses)
    _mock_http(monkeypatch, lambda request: httpx.Response(403, text="synthetic-private-provider-error"))
    assert drain(REGISTRATION_SCOPE) == 0
    with SessionLocal() as db:
        rejected = _job(db, pending)
        assert rejected.status == "dead" and rejected.last_error == "provider_rejected"
        assert rejected.payload_json == {} and rejected.attempts == 1
    assert "synthetic-private-provider-error" not in caplog.text


def test_expired_and_obsolete_queued_mail_is_never_sent(addresses, monkeypatch):
    _resend_mode(monkeypatch)
    pending = _registration(addresses)
    _mock_http(monkeypatch, lambda request: pytest.fail("obsolete message attempted provider delivery"))
    with SessionLocal() as db:
        db.get(PendingRegistrationRow, pending).generation += 1
        db.commit()
    assert drain(REGISTRATION_SCOPE) == 0
    with SessionLocal() as db:
        row = _job(db, pending)
        assert row.status == "dead" and row.payload_json == {}
    expired = _registration(addresses)
    with SessionLocal() as db:
        row = _job(db, expired)
        row.payload_json = {**row.payload_json, "expires_at": (datetime.utcnow() - timedelta(seconds=1)).isoformat()}
        db.commit()
    monkeypatch.setenv("AUTH_EMAIL_MODE", "disabled")
    assert drain(REGISTRATION_SCOPE) == 0
    with SessionLocal() as db:
        row = _job(db, expired)
        assert row.status == "dead" and row.last_error == "auth_message_expired" and row.payload_json == {}


class SinkHandler(socketserver.StreamRequestHandler):
    """Disposable loopback SMTP server that only records the submitted message."""

    def handle(self):
        self.connection.settimeout(5)
        self.wfile.write(b"220 localhost ready\r\n")
        while line := self.rfile.readline():
            command = line.upper()
            if command.startswith(b"DATA"):
                self.wfile.write(b"354 End with dot\r\n")
                data = bytearray()
                while line := self.rfile.readline():
                    if line == b".\r\n":
                        break
                    data.extend(line)
                self.server.messages.append(bytes(data))
            elif command.startswith(b"QUIT"):
                self.wfile.write(b"221 Bye\r\n")
                return
            self.wfile.write(b"250 Ok\r\n")


def test_local_smtp_sink_records_synthetic_message_without_claiming_inbox_delivery(addresses, monkeypatch):
    monkeypatch.setenv("AUTH_EMAIL_MODE", "smtp_sink")
    monkeypatch.setenv("AUTH_SMTP_HOST", "127.0.0.1")
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), SinkHandler) as sink:
        sink.messages = []
        monkeypatch.setenv("AUTH_SMTP_PORT", str(sink.server_address[1]))
        thread = Thread(target=sink.serve_forever, daemon=True)
        thread.start()
        try:
            pending = _registration(addresses)
            assert drain(REGISTRATION_SCOPE) == 1
            assert len(sink.messages) == 1
            message = BytesParser(policy=policy.default).parsebytes(sink.messages[0])
            assert message["To"].addresses[0].addr_spec == addresses[0]
            assert "Your Resolv email verification code is" in message.get_content()
            with SessionLocal() as db:
                job = _job(db, pending)
                assert job.status == "sink_accepted" and job.payload_json == {}
        finally:
            sink.shutdown()
            thread.join(timeout=5)


def test_temporary_rejection_honors_retry_after_and_retires_after_budget(addresses, monkeypatch):
    _resend_mode(monkeypatch)
    pending = _registration(addresses)
    _mock_http(monkeypatch, lambda request: httpx.Response(429, headers={"Retry-After": "120"}))
    for attempt in range(1, 7):
        started = datetime.utcnow()
        assert drain(REGISTRATION_SCOPE) == 0
        with SessionLocal() as db:
            row = _job(db, pending)
            assert row.attempts == attempt and row.last_error == "provider_retryable"
            if attempt < 6:
                assert row.status == "pending" and row.available_at >= started + timedelta(seconds=120)
                row.available_at = started - timedelta(seconds=1)
                db.commit()
            else:
                assert row.status == "dead" and row.payload_json == {}


def test_real_smtp_config_verifies_tls_and_treats_missing_quit_as_accepted(addresses, monkeypatch):
    from controlplane.mail import send_auth_email
    from controlplane.vault import seal
    from cryptography.fernet import Fernet
    import ssl

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("AUTH_EMAIL_MODE", "smtp")
    monkeypatch.setenv("AUTH_SMTP_HOST", "relay.example.test")
    monkeypatch.setenv("AUTH_SMTP_TLS", "implicit")
    monkeypatch.setenv("AUTH_SMTP_PORT", "465")
    monkeypatch.setenv("AUTH_SMTP_USERNAME", "synthetic-account")
    monkeypatch.setenv("AUTH_SMTP_PASSWORD", "synthetic-relay-credential")
    transcript = []

    class VerifiedSMTP:
        def __init__(self, host, port, *, timeout, context):
            assert (host, port, timeout) == ("relay.example.test", 465, 10)
            assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED

        def login(self, username, password):
            assert (username, password) == ("synthetic-account", "synthetic-relay-credential")

        def send_message(self, message):
            transcript.append(message)

        def quit(self):
            raise OSError("simulated disconnect after DATA accepted")

        def close(self):
            pass

    monkeypatch.setattr("controlplane.mail.smtplib.SMTP_SSL", VerifiedSMTP)
    # Fixture account uses the configured test vault key in production mode.
    monkeypatch.setenv("CREDENTIAL_ENCRYPTION_KEYS", Fernet.generate_key().decode())
    with provenance_scope("LIVE"):
        status = send_auth_email(auth_mail_settings(), to=addresses[0], subject="Security notice",
                                 sealed_text=seal("Synthetic notification"), job_id="a" * 32,
                                 kind="password_changed")
    assert status == "provider_accepted" and len(transcript) == 1
    assert transcript[0]["Message-ID"] == "<resolv-auth-" + "a" * 32 + "@example.test>"
