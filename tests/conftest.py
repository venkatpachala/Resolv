"""Legacy fixtures explicitly opt into old internal actor headers; production never does.

Tests must not mutate the developer's database or use real provider credentials.
"""
import os
import sys
import tempfile
import pytest
from pathlib import Path

_database_dir = tempfile.TemporaryDirectory(prefix="d2c-tests-", ignore_cleanup_errors=True)
from tests.db_target import resolve_test_database_url

os.environ["DATABASE_URL"] = resolve_test_database_url(os.environ, Path(_database_dir.name))
os.environ["ALLOW_LEGACY_ACTOR_HEADERS"] = "1"
os.environ["TOOLS_MODE"] = "mock"
os.environ["APP_ENV"] = "test"
os.environ["AUTH_EMAIL_MODE"] = "capture"
os.environ["RESOLV_GOOGLE_OAUTH_ENABLED"] = "0"
os.environ["KNOWLEDGE_EMBEDDINGS"] = "none"
os.environ["PINECONE_API_KEY"] = ""
os.environ["LANGCHAIN_TRACING_V2"] = "false"
os.environ["SENTRY_DSN"] = ""  # tests must never post errors to the developer's real Sentry project
# Sign-in providers come from the developer's .env; tests that need one set it themselves.
for _name in ("TURNSTILE_SITE_KEY", "TURNSTILE_SECRET_KEY", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET",
              "SMTP_HOST", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM"):
    os.environ[_name] = ""
os.environ.setdefault("OPS_SESSION_SECRET", "test-session-secret-that-is-at-least-32-characters")
os.environ["LLM_PROVIDER"] = "openai"
os.environ["SUPERVISOR_MODEL"] = "gpt-4o-mini"
os.environ["PLANNER_MODEL"] = "gpt-4o-mini"
os.environ["QA_MODEL"] = "gpt-4o-mini"


@pytest.fixture(autouse=True)
def no_paid_model_calls(monkeypatch):
    def disabled(*args, **kwargs):
        raise RuntimeError("Model calls require an explicit test double")
    monkeypatch.setattr("langchain_openai.ChatOpenAI.invoke", disabled)
    monkeypatch.setattr("langchain_ollama.ChatOllama.invoke", disabled)


@pytest.fixture(autouse=True)
def fresh_signup_limit():
    """The limiter remembers every signup in the process; without this, tests late in the run get 429."""
    from controlplane.ratelimit import reset_auth_limits

    reset_auth_limits()


def pytest_sessionfinish(session, exitstatus):
    # Cleanup must not obscure collection errors by importing application code.
    database = sys.modules.get("db.session")
    if database is not None:
        database.engine.dispose()


@pytest.fixture
def live_provenance():
    """Explicit trusted LIVE scope for mocked transport/worker contract tests."""
    from controlplane.provenance import provenance_scope
    with provenance_scope("LIVE"):
        yield


def pytest_collection_modifyitems(items):
    # Windows puts the current node ID in an environment variable. Fail collection
    # consistently on every platform instead of crashing mid-suite on Windows.
    for item in items:
        if len(item.nodeid.encode("utf-16-le")) // 2 > 1024:
            raise pytest.UsageError(
                "Test ID exceeds the portable 1024 UTF-16-unit limit; assign a short "
                "descriptive parametrize id: " + item.nodeid[:120]
            )
