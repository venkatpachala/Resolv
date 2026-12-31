"""scripts/staging.py: settings merge and every account check, with the network replaced."""
import importlib.util
import os
import smtplib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SECRETS = {
    "OPS_SESSION_SECRET": "ops-secret-value-that-is-long-enough-123456",
    "GOOGLE_CLIENT_ID": "1234-abc.apps.googleusercontent.com",
    "GOOGLE_CLIENT_SECRET": "GOCSPX-google-secret-value",
    "TURNSTILE_SITE_KEY": "0x4AAAAsite",
    "TURNSTILE_SECRET_KEY": "0x4AAAAturnstile-secret-value",
    "SHOPIFY_API_KEY": "shopify-key-value",
    "SHOPIFY_API_SECRET": "shopify-secret-value",
    "STRIPE_SECRET_KEY": "sk_test_stripe-secret-value",
    "SMTP_PASSWORD": "smtp-secret-value",
    "METRICS_TOKEN": "metrics-token-value-0123456789",
}


def _load():
    spec = importlib.util.spec_from_file_location("staging", ROOT / "scripts" / "staging.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["staging"] = module  # dataclasses look their module up here
    spec.loader.exec_module(module)
    return module


class Reply:
    def __init__(self, status=200, body=None):
        self.status_code, self._body = status, body or {}

    def json(self):
        return self._body


class FakeHttp:
    def __init__(self, replies):
        self.replies, self.calls = replies, []

    def _answer(self, method, url, kwargs):
        self.calls.append((method, url, kwargs))
        reply = self.replies.get(url)
        if isinstance(reply, Exception):
            raise reply
        return reply or Reply(404)

    def get(self, url, **kwargs):
        return self._answer("GET", url, kwargs)

    def post(self, url, **kwargs):
        return self._answer("POST", url, kwargs)


class FakeSmtp:
    instances = []

    def __init__(self, host, port, timeout):
        self.host, self.port, self.logged_in, self.sent = host, port, None, False
        FakeSmtp.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        pass

    def login(self, user, password):
        if password != SECRETS["SMTP_PASSWORD"]:
            raise smtplib.SMTPAuthenticationError(535, b"no")
        self.logged_in = user

    def sendmail(self, *args):
        self.sent = True


# --- settings merge -------------------------------------------------------------------------

def test_staging_defaults_override_env_and_env_staging_overrides_both(tmp_path):
    s = _load()
    (tmp_path / ".env").write_text(
        "DATABASE_URL=sqlite:///local.db\nTOOLS_MODE=mock\n"
        "SUPABASE_DATABASE_URL=postgresql://d2c_app.ref:pw@pooler/postgres\n"
        "# a comment\n\nOPENAI_API_KEY=\"sk-quoted\"\r\n", encoding="utf-8")
    (tmp_path / ".env.staging").write_text("PUBLIC_APP_URL=https://resolv.example.com\nSTAGING_PORT=8100\n",
                                           encoding="utf-8")
    env = s.staging_env(tmp_path)
    assert env["DATABASE_URL"] == "postgresql://d2c_app.ref:pw@pooler/postgres"  # never the SQLite file
    assert env["APP_ENV"] == "production" and env["TOOLS_MODE"] == "live" and env["COOKIE_SECURE"] == "1"
    assert env["SENTRY_ENVIRONMENT"] == "staging"
    assert env["OPENAI_API_KEY"] == "sk-quoted"
    assert env["PUBLIC_APP_URL"] == "https://resolv.example.com" and env["STAGING_PORT"] == "8100"


def test_env_staging_may_point_at_another_database(tmp_path):
    s = _load()
    (tmp_path / ".env").write_text("SUPABASE_DATABASE_URL=postgresql://a/b\n", encoding="utf-8")
    (tmp_path / ".env.staging").write_text("DATABASE_URL=postgresql://other/db\n", encoding="utf-8")
    assert s.staging_env(tmp_path)["DATABASE_URL"] == "postgresql://other/db"


def test_env_staging_is_git_ignored():
    import subprocess

    probe = subprocess.run(["git", "check-ignore", "-q", ".env.staging"], cwd=ROOT)
    assert probe.returncode == 0


# --- one check at a time --------------------------------------------------------------------

def test_settings_check_uses_the_production_start_up_rules_and_leaves_the_environment_alone():
    s = _load()
    before = dict(os.environ)
    bad = {"APP_ENV": "production", "DATABASE_URL": "sqlite:///x.db", "PUBLIC_APP_URL": "http://plain"}
    result = s.check_settings(bad)
    assert result.status == "fail"
    assert "PostgreSQL" in result.detail and "https" in result.detail
    assert dict(os.environ) == before


def test_settings_check_needs_a_metrics_token():
    from cryptography.fernet import Fernet

    s = _load()
    good = {"APP_ENV": "production", "DATABASE_URL": "postgresql://u:p@h/db", "PUBLIC_APP_URL": "https://x.example",
            "OPS_SESSION_SECRET": SECRETS["OPS_SESSION_SECRET"], "OPENAI_API_KEY": "sk-x",
            "CREDENTIAL_ENCRYPTION_KEYS": Fernet.generate_key().decode(),
            "ALLOW_LEGACY_ACTOR_HEADERS": "0",  # the test run turns these on; production refuses them
            "SHOPIFY_API_VERSION": "2026-10"}
    missing_version = s.check_settings({**good, "SHOPIFY_API_VERSION": "", "METRICS_TOKEN": SECRETS["METRICS_TOKEN"]})
    assert missing_version.status == "fail" and "SHOPIFY_API_VERSION" in missing_version.detail
    assert s.check_settings({**good, "ALLOW_LEGACY_ACTOR_HEADERS": "1",
                             "METRICS_TOKEN": SECRETS["METRICS_TOKEN"]}).status == "fail"
    assert s.check_settings({**good, "METRICS_TOKEN": "short"}).status == "fail"
    assert s.check_settings({**good, "METRICS_TOKEN": SECRETS["METRICS_TOKEN"]}).status == "ok"


def test_database_check_refuses_sqlite():
    s = _load()
    result = s.check_database({"DATABASE_URL": "sqlite:///local.db"})
    assert result.status == "fail" and "Postgres" in result.detail


@pytest.mark.skipif(not os.environ.get("DATABASE_URL", "").startswith("postgres"),
                    reason="needs the Postgres test database (scripts/test-postgres.ps1)")
def test_database_check_refuses_a_login_that_bypasses_row_level_security():
    s = _load()
    # The Docker test login is the database owner, which is exactly what staging must not use.
    result = s.check_database({"DATABASE_URL": os.environ["DATABASE_URL"]})
    assert result.status == "fail"


def test_google_check(monkeypatch):
    s = _load()
    env = {"GOOGLE_CLIENT_ID": SECRETS["GOOGLE_CLIENT_ID"], "GOOGLE_CLIENT_SECRET": "x",
           "PUBLIC_APP_URL": "https://resolv.example.com/"}
    ok = FakeHttp({s.GOOGLE_DISCOVERY: Reply(body={"issuer": "https://accounts.google.com"})})
    result = s.check_google(env, ok)
    assert result.status == "ok"
    assert "https://resolv.example.com/auth/google/callback" in result.detail
    assert s.check_google({}, ok).status == "skip"
    assert s.check_google({"GOOGLE_CLIENT_ID": "x"}, ok).status == "fail"
    assert s.check_google({**env, "GOOGLE_CLIENT_ID": "not-a-client"}, ok).status == "fail"
    assert s.check_google(env, FakeHttp({s.GOOGLE_DISCOVERY: OSError()})).status == "fail"


def test_turnstile_check_tells_a_refused_secret_from_a_good_one():
    s = _load()
    env = {"TURNSTILE_SITE_KEY": "site", "TURNSTILE_SECRET_KEY": SECRETS["TURNSTILE_SECRET_KEY"]}
    good = FakeHttp({s.TURNSTILE_VERIFY: Reply(body={"success": False, "error-codes": ["invalid-input-response"]})})
    assert s.check_turnstile(env, good).status == "ok"
    method, url, kwargs = good.calls[0]
    assert method == "POST" and kwargs["data"]["response"] == "staging-check"
    refused = FakeHttp({s.TURNSTILE_VERIFY: Reply(body={"success": False, "error-codes": ["invalid-input-secret"]})})
    assert s.check_turnstile(env, refused).status == "fail"
    test_keys = FakeHttp({s.TURNSTILE_VERIFY: Reply(body={"success": True})})
    assert "test keys" in s.check_turnstile(env, test_keys).detail
    assert s.check_turnstile({"TURNSTILE_SITE_KEY": "site"}, good).status == "fail"


def test_shopify_check_names_the_redirect_url_to_allow():
    s = _load()
    env = {"SHOPIFY_API_KEY": "k", "SHOPIFY_API_SECRET": "s", "PUBLIC_APP_URL": "https://resolv.example.com"}
    result = s.check_shopify(env)
    assert result.status == "ok" and "https://resolv.example.com/app/connections/shopify/callback" in result.detail
    assert s.check_shopify({}).status == "skip"
    assert s.check_shopify({"SHOPIFY_API_SECRET": "s"}).status == "fail"


def test_stripe_check_accepts_only_a_working_test_key():
    s = _load()
    ok = FakeHttp({s.STRIPE_BALANCE: Reply(200)})
    assert s.check_stripe({"STRIPE_SECRET_KEY": SECRETS["STRIPE_SECRET_KEY"]}, ok).status == "ok"
    assert ok.calls[0][2]["auth"] == (SECRETS["STRIPE_SECRET_KEY"], "")
    live = FakeHttp({})
    assert s.check_stripe({"STRIPE_SECRET_KEY": "sk_live_real"}, live).status == "fail"
    assert live.calls == []  # a live key is never even sent
    assert s.check_stripe({"STRIPE_SECRET_KEY": "sk_test_x"}, FakeHttp({s.STRIPE_BALANCE: Reply(401)})).status == "fail"
    assert s.check_stripe({}, ok).status == "skip"


def test_smtp_check_signs_in_and_sends_nothing():
    s = _load()
    FakeSmtp.instances.clear()
    env = {"SMTP_HOST": "smtp.example.com", "SMTP_PORT": "587", "SMTP_FROM": "no-reply@example.com",
           "SMTP_USERNAME": "user", "SMTP_PASSWORD": SECRETS["SMTP_PASSWORD"]}
    assert s.check_smtp(env, FakeSmtp).status == "ok"
    assert FakeSmtp.instances[0].logged_in == "user" and not FakeSmtp.instances[0].sent
    assert s.check_smtp({**env, "SMTP_PASSWORD": "wrong"}, FakeSmtp).status == "fail"
    assert s.check_smtp({}, FakeSmtp).status == "fail"  # production mode never sends reset mail without it
    assert s.check_smtp({**env, "SMTP_FROM": ""}, FakeSmtp).status == "fail"


def test_proxy_and_public_url_only_warn():
    s = _load()
    assert s.check_proxy({}).status == "warn"
    assert s.check_proxy({"TRUSTED_PROXY_IPS": "127.0.0.1"}).status == "ok"
    env = {"PUBLIC_APP_URL": "https://resolv.example.com"}
    assert s.check_public_url(env, FakeHttp({"https://resolv.example.com/health": Reply(200)})).status == "ok"
    assert s.check_public_url(env, FakeHttp({"https://resolv.example.com/health": OSError()})).status == "warn"


# --- the whole report -----------------------------------------------------------------------

def test_report_never_prints_a_secret_and_fails_when_any_check_fails(capsys):
    s = _load()
    env = {**SECRETS, "DATABASE_URL": "sqlite:///x.db", "PUBLIC_APP_URL": "https://resolv.example.com",
           "SMTP_HOST": "smtp.example.com", "SMTP_FROM": "a@example.com", "SMTP_USERNAME": "user",
           "TRUSTED_PROXY_IPS": "127.0.0.1"}
    http = FakeHttp({
        s.GOOGLE_DISCOVERY: Reply(body={"issuer": "https://accounts.google.com"}),
        s.TURNSTILE_VERIFY: Reply(body={"success": False, "error-codes": ["invalid-input-response"]}),
        s.STRIPE_BALANCE: Reply(200),
        "https://resolv.example.com/health": Reply(200),
    })
    code = s.report(s.run_checks(env, http=http, smtp_factory=FakeSmtp))
    out = capsys.readouterr().out
    assert code == 1 and "not ready: settings, database" in out
    for value in SECRETS.values():
        assert value not in out


def test_init_creates_env_staging_with_fresh_secrets_and_never_overwrites(tmp_path):
    from cryptography.fernet import Fernet

    s = _load()
    (tmp_path / ".env.staging.example").write_text(
        (ROOT / ".env.staging.example").read_text(encoding="utf-8"), encoding="utf-8")
    assert "created" in s.init(tmp_path)
    made = s.parse_env_file(tmp_path / ".env.staging")
    Fernet(made["CREDENTIAL_ENCRYPTION_KEYS"].encode())  # a usable key
    assert len(made["METRICS_TOKEN"]) >= 32
    assert made["TRUSTED_PROXY_IPS"] == "127.0.0.1" and made["GOOGLE_CLIENT_ID"] == ""
    assert made["SHOPIFY_API_VERSION"] == "2026-10"
    first = (tmp_path / ".env.staging").read_text(encoding="utf-8")
    assert "already exists" in s.init(tmp_path)
    assert (tmp_path / ".env.staging").read_text(encoding="utf-8") == first
    (tmp_path / ".env.staging").unlink()
    s.init(tmp_path)
    assert s.parse_env_file(tmp_path / ".env.staging")["METRICS_TOKEN"] != made["METRICS_TOKEN"]


def test_set_public_url_rewrites_only_that_line_and_lists_what_to_register(tmp_path):
    s = _load()
    (tmp_path / ".env.staging").write_text(
        "# keep me\nPUBLIC_APP_URL=https://old.trycloudflare.com\nMETRICS_TOKEN=keep-this-value\n", encoding="utf-8")
    message = s.set_public_url("https://new-words-here.trycloudflare.com/", tmp_path)
    text = (tmp_path / ".env.staging").read_text(encoding="utf-8")
    assert "PUBLIC_APP_URL=https://new-words-here.trycloudflare.com\n" in text
    assert "# keep me" in text and "METRICS_TOKEN=keep-this-value" in text and "old." not in text
    for path in (s.GOOGLE_CALLBACK, "/app/connections", s.SHOPIFY_CALLBACK):
        assert "https://new-words-here.trycloudflare.com" + path in message


def test_set_public_url_adds_the_line_when_missing_and_refuses_plain_http(tmp_path):
    s = _load()
    (tmp_path / ".env.staging").write_text("METRICS_TOKEN=x", encoding="utf-8")
    s.set_public_url("https://a.trycloudflare.com", tmp_path)
    assert s.parse_env_file(tmp_path / ".env.staging") == {"METRICS_TOKEN": "x",
                                                           "PUBLIC_APP_URL": "https://a.trycloudflare.com"}
    with pytest.raises(ValueError):
        s.set_public_url("http://a.trycloudflare.com", tmp_path)


def test_tunnel_address_is_found_in_the_cloudflared_log(tmp_path):
    s = _load()
    log = tmp_path / "tunnel.log"
    assert s.tunnel_url(log) == ""
    log.write_text('2026-12-24T10:00:00Z INF Requesting new quick Tunnel on trycloudflare.com...\n'
                   '2026-12-24T10:00:02Z INF |  https://bright-lake-sample-words.trycloudflare.com  |\n',
                   encoding="utf-8")
    assert s.tunnel_url(log) == "https://bright-lake-sample-words.trycloudflare.com"
