"""Loopback-only browser regression server with disposable storage and fake model IO."""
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

        os.environ.update(
            DATABASE_URL="sqlite:///" + (Path(directory) / "browser.db").as_posix(),
            MIGRATION_DATABASE_URL="", PYTHON_DOTENV_DISABLED="1", APP_ENV="test",
            TOOLS_MODE="mock", LIVE_REFUNDS_ENABLED="0", KNOWLEDGE_EMBEDDINGS="none",
            OPENAI_API_KEY="unconfigured", PINECONE_API_KEY="", SMTP_HOST="",
            LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false", COOKIE_SECURE="0",
            LLM_PROVIDER="openai", SUPERVISOR_MODEL="gpt-4o-mini", PLANNER_MODEL="gpt-4o-mini",
            QA_MODEL="gpt-4o-mini", OPS_SESSION_SECRET=secrets.token_hex(32),
            CREDENTIAL_ENCRYPTION_KEYS=Fernet.generate_key().decode(),
            PUBLIC_APP_URL=f"http://127.0.0.1:{port}", TRUSTED_BROWSER_ORIGINS="",
            TRUSTED_WIDGET_ORIGINS="", ALLOW_LEGACY_ACTOR_HEADERS="0",
        )
        from evaluation.shopper_fixture import deterministic_models
        from gateway.main import app
        import uvicorn

        with deterministic_models():
            uvicorn.run(app, host="127.0.0.1", port=port, access_log=False)


if __name__ == "__main__":
    main()
