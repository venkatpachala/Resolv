"""Offline Google client and the gateway's single-use flow state."""
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import base64
import hashlib
import logging
import secrets
import time
from urllib.parse import parse_qs, urlsplit

import httpx2
from joserfc import jwt
from joserfc.jwk import RSAKey
import pytest

from db.models import OAuthRequestRow
from db.session import SessionLocal, init_db
from identity import google_auth as google
from identity.security_sessions import digest
from observability.google_callback_logging import GoogleCallbackQueryFilter


@pytest.fixture
def config():
    return google.GoogleConfig("local-fixture.apps.googleusercontent.com", "synthetic-client-secret", "https://app.example.test")


@pytest.fixture(scope="module")
def signing_key():
    return RSAKey.generate_key(parameters={"kid": "synthetic-fixture"})


@pytest.fixture
def claims_and_attempt(config):
    nonce = secrets.token_urlsafe(32)
    now = int(time.time())
    return {
        "iss": "https://accounts.google.com",
        "aud": config.client_id,
        "iat": now - 1,
        "exp": now + 300,
        "nonce": nonce,
        "sub": "synthetic-provider-subject",
        "email": "merchant@gmail.com",
        "email_verified": True,
    }, google.GoogleAttempt(digest(nonce), secrets.token_urlsafe(32), "/app/account")


def provider_transport(config, attempt, key, claims, *, token_status=200, timeout=False, public_key=None):
    def respond(request):
        if request.url == google.TOKEN_ENDPOINT:
            assert request.method == "POST"
            values = parse_qs(request.content.decode())
            assert values == {
                "code": ["synthetic-code"],
                "grant_type": ["authorization_code"],
                "redirect_uri": [config.redirect_uri],
                "code_verifier": [attempt.verifier],
                "client_id": [config.client_id],
                "client_secret": [config.client_secret],
            }
            if timeout:
                raise httpx2.ReadTimeout("synthetic internal provider failure", request=request)
            if token_status != 200:
                return httpx2.Response(token_status, json={"error": "invalid_grant", "error_description": "provider body not surfaced"})
            id_token = jwt.encode({"alg": "RS256", "kid": "synthetic-fixture"}, claims, key)
            return httpx2.Response(200, json={"id_token": id_token, "access_token": "synthetic-access", "token_type": "Bearer"})
        assert request.url == google.JWKS_ENDPOINT
        assert request.method == "GET"
        return httpx2.Response(200, json={"keys": [(public_key or key).as_dict()]})

    return httpx2.MockTransport(respond)


def test_config_requires_explicit_enablement_and_exact_callback_origin(monkeypatch):
    monkeypatch.setenv("RESOLV_GOOGLE_OAUTH_ENABLED", "0")
    monkeypatch.setenv("RESOLV_GOOGLE_CLIENT_ID", "synthetic-client-id")
    monkeypatch.setenv("RESOLV_GOOGLE_CLIENT_SECRET", "synthetic-client-secret")
    monkeypatch.setenv("PUBLIC_APP_URL", "https://resolv.example.test/")
    assert google.GoogleConfig.from_env() is None
    monkeypatch.setenv("RESOLV_GOOGLE_OAUTH_ENABLED", "1")
    settings = google.GoogleConfig.from_env()
    assert settings.redirect_uri == "https://resolv.example.test/v1/auth/google/callback"
    assert settings.client_secret not in repr(settings)
    monkeypatch.setenv("PUBLIC_APP_URL", "https://resolv.example.test/another/path")
    assert google.GoogleConfig.from_env() is None
    monkeypatch.setenv("PUBLIC_APP_URL", "http://127.0.0.1:18080")
    monkeypatch.setenv("APP_ENV", "development")
    assert google.GoogleConfig.from_env() is not None
    monkeypatch.setenv("APP_ENV", "production")
    assert google.GoogleConfig.from_env() is None


def test_state_persists_protected_fields_and_has_one_concurrent_consumer(config):
    init_db()
    location, binding = google.begin(config, "/app/account", "oauth-fixture-state")
    values = parse_qs(urlsplit(location).query)
    assert location.startswith(google.AUTHORIZATION_ENDPOINT + "?")
    assert values["response_type"] == ["code"]
    assert values["scope"] == ["openid email"]
    assert values["redirect_uri"] == [config.redirect_uri]
    assert values["code_challenge_method"] == ["S256"]
    assert config.client_secret not in location and binding not in location
    state, nonce = values["state"][0], values["nonce"][0]
    with SessionLocal() as db:
        persisted = db.get(OAuthRequestRow, digest(state))
        assert persisted.browser_digest == digest(binding)
        assert persisted.nonce_digest == digest(nonce)
        assert persisted.sealed_verifier.startswith("enc:v2:")
        assert persisted.expires_at > datetime.now(UTC).replace(tzinfo=None)
    assert google.consume(state, secrets.token_urlsafe(32)) is None
    assert google.consume(secrets.token_urlsafe(32), binding) is None
    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = list(pool.map(lambda _: google.consume(state, binding), range(2)))
    consumed = [attempt for attempt in attempts if attempt is not None]
    assert len(consumed) == 1
    attempt = consumed[0]
    expected_challenge = base64.urlsafe_b64encode(hashlib.sha256(attempt.verifier.encode()).digest()).decode().rstrip("=")
    assert values["code_challenge"] == [expected_challenge]
    assert attempt.return_to == "/app/account"
    assert google.consume(state, binding) is None


def test_expired_state_cannot_be_claimed(config):
    init_db()
    location, binding = google.begin(config, "/app/account", "oauth-fixture-expiry")
    state = parse_qs(urlsplit(location).query)["state"][0]
    with SessionLocal() as db:
        row = db.get(OAuthRequestRow, digest(state))
        row.expires_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(seconds=1)
        db.commit()
    assert google.consume(state, binding) is None


def test_signed_identity_and_mailbox_authority(config, signing_key, claims_and_attempt):
    claims, attempt = claims_and_attempt
    transport = provider_transport(config, attempt, signing_key, claims)
    identity = google.exchange(config, "synthetic-code", attempt, transport=transport)
    assert identity == google.GoogleIdentity("synthetic-provider-subject", "merchant@gmail.com", True)
    claims["email"] = "merchant@example.test"
    transport = provider_transport(config, attempt, signing_key, claims)
    assert not google.exchange(config, "synthetic-code", attempt, transport=transport).mailbox_authoritative
    claims["hd"] = "example.test"
    transport = provider_transport(config, attempt, signing_key, claims)
    assert google.exchange(config, "synthetic-code", attempt, transport=transport).mailbox_authoritative


@pytest.mark.parametrize("field,value", [
    ("iss", "https://issuer.example.test"),
    ("iss", ["https://accounts.google.com"]),
    ("aud", "another-fixture-client"),
    ("aud", ["local-fixture.apps.googleusercontent.com", "another-fixture-client"]),
    ("azp", "another-fixture-client"),
    ("nonce", "another-nonce"),
    ("nonce", None),
    ("email_verified", False),
    ("email_verified", "true"),
    ("exp", 1),
    ("sub", ""),
])
def test_signed_token_must_match_registered_client_and_request(config, signing_key, claims_and_attempt, field, value):
    claims, attempt = claims_and_attempt
    claims[field] = value
    transport = provider_transport(config, attempt, signing_key, claims)
    with pytest.raises(google.GoogleFlowError):
        google.exchange(config, "synthetic-code", attempt, transport=transport)


def test_signed_token_requires_the_provider_key(config, signing_key, claims_and_attempt):
    claims, attempt = claims_and_attempt
    unrelated_key = RSAKey.generate_key(parameters={"kid": "synthetic-fixture"})
    transport = provider_transport(config, attempt, signing_key, claims, public_key=unrelated_key)
    with pytest.raises(google.GoogleFlowError, match="^Google identity could not be verified$"):
        google.exchange(config, "synthetic-code", attempt, transport=transport)


@pytest.mark.parametrize("options", [{"token_status": 400}, {"timeout": True}])
def test_provider_errors_do_not_surface_raw_failure_data(config, signing_key, claims_and_attempt, options):
    claims, attempt = claims_and_attempt
    transport = provider_transport(config, attempt, signing_key, claims, **options)
    with pytest.raises(google.GoogleFlowError, match="^Google identity could not be verified$"):
        google.exchange(config, "synthetic-code", attempt, transport=transport)


def test_callback_access_log_keeps_path_and_drops_query_parameters():
    args = ("127.0.0.1:10101", "GET", google.CALLBACK_PATH + "?code=synthetic-code&state=synthetic-state", "1.1", 303)
    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d', args, None)
    assert GoogleCallbackQueryFilter().filter(record)
    assert google.CALLBACK_PATH in record.getMessage()
    assert "synthetic-code" not in record.getMessage()
    assert "synthetic-state" not in record.getMessage()
