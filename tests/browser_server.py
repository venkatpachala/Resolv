"""Loopback-only browser regression server with disposable storage and fake model IO."""
import json
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    port = int(os.getenv("BROWSER_FIXTURE_PORT", "18080"))
    with TemporaryDirectory(prefix="resolv-browser-", ignore_cleanup_errors=True) as directory:
        from cryptography.fernet import Fernet

        database = Path(directory) / "browser.db"
        encryption_key = Fernet.generate_key().decode()
        state = os.getenv("BROWSER_FIXTURE_STATE_FILE")
        os.environ.update(
            DATABASE_URL="sqlite:///" + database.as_posix(),
            MIGRATION_DATABASE_URL="", PYTHON_DOTENV_DISABLED="1", APP_ENV="test",
            AUTH_EMAIL_MODE="capture", RESOLV_GOOGLE_OAUTH_ENABLED="0",
            TOOLS_MODE="mock", LIVE_REFUNDS_ENABLED="0", KNOWLEDGE_EMBEDDINGS="none",
            OPENAI_API_KEY="unconfigured", PINECONE_API_KEY="", SMTP_HOST="",
            LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false", COOKIE_SECURE="0",
            LLM_PROVIDER="openai", SUPERVISOR_MODEL="gpt-4o-mini", PLANNER_MODEL="gpt-4o-mini",
            QA_MODEL="gpt-4o-mini", OPS_SESSION_SECRET=secrets.token_hex(32),
            CREDENTIAL_ENCRYPTION_KEYS=encryption_key,
            PUBLIC_APP_URL="https://reset.example.test", TRUSTED_BROWSER_ORIGINS=f"http://127.0.0.1:{port}",
            TRUSTED_WIDGET_ORIGINS="", ALLOW_LEGACY_ACTOR_HEADERS="0",
            # Synthetic operations login for the ops page journey.
            OPS_USER="ops-browser", OPS_PASSWORD="synthetic-ops-password",
        )
        from evaluation.shopper_fixture import deterministic_models
        from gateway.main import app
        import uvicorn

        if state:
            # Private, ephemeral fixture IPC only. Never put this file in uploaded evidence.
            with os.fdopen(os.open(state, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as output:
                json.dump({"db": str(database), "key": encryption_key, "port": port}, output)
        try:
            from tests.knowledge_http_fixture import synthetic_policy_http
            with deterministic_models(), synthetic_policy_http():
                uvicorn.run(app, host="127.0.0.1", port=port, access_log=False)
        finally:
            if state:
                Path(state).unlink(missing_ok=True)
            from db.session import engine
            engine.dispose()


if __name__ == "__main__":
    main()
