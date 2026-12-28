"""Loopback-only synthetic shopper fixture; real graph/storage, doubled model IO.

Run with ``uv run --frozen python -m evaluation.shopper_fixture``. It creates a
new private directory on each run and never opens an existing database.
"""
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import secrets
import tempfile
from unittest.mock import patch


POLICY = (
    "1. Return and refund policy: Returns are accepted within thirty days "
    "when unused and in original packaging. Original packaging is required for returns."
)
ANSWER = "Returns are accepted within thirty days when unused and in original packaging."


@contextmanager
def deterministic_models():
    """Replace model methods only; graph, retrieval and persistence stay real."""
    from langchain_core.messages import AIMessage
    calls = []

    def invoke(self, prompt, *args, **kwargs):
        text = prompt.to_string() if hasattr(prompt, "to_string") else str(prompt)
        kind = "supervisor" if "CLASSIFICATION RULES" in text else "reranker" if "retrieval reranker" in text else "qa"
        calls.append(kind)
        if kind == "supervisor":
            content = json.dumps(dict(intent="policy_query", intent_type="knowledge",
                risk="low", needs_escalation=False, is_continuation=False,
                affirmation_of=None, confidence=0.95))
        else:
            content = "[0]" if kind == "reranker" else ANSWER
        return AIMessage(content=content)

    def forbidden(*args, **kwargs):
        raise RuntimeError("External provider/mail IO is prohibited in the synthetic fixture")

    with ExitStack() as stack:
        stack.enter_context(patch("langchain_openai.ChatOpenAI.invoke", invoke))
        stack.enter_context(patch("langchain_ollama.ChatOllama.invoke", invoke))
        stack.enter_context(patch("requests.sessions.Session.request", forbidden))
        stack.enter_context(patch("smtplib.SMTP", forbidden))
        yield calls


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("Use an unprivileged port")
    private = Path(tempfile.mkdtemp(prefix="resolv-shopper-"))
    private.chmod(0o700)
    # Set configuration before importing application modules. No real account,
    # model, embedding or provider credential is used by this fixture.
    from cryptography.fernet import Fernet
    os.environ.update(APP_ENV="development", DATABASE_URL="sqlite:///" + str(private / "demo.db"),
        MIGRATION_DATABASE_URL="", TOOLS_MODE="mock", LIVE_REFUNDS_ENABLED="0",
        KNOWLEDGE_EMBEDDINGS="none", PINECONE_API_KEY="", OPENAI_API_KEY="unconfigured",
        LLM_PROVIDER="openai", SUPERVISOR_MODEL="gpt-4o-mini", PLANNER_MODEL="gpt-4o-mini",
        QA_MODEL="gpt-4o-mini", LANGCHAIN_TRACING_V2="false", ALLOW_LEGACY_ACTOR_HEADERS="0",
        SMTP_HOST="", OPS_SESSION_SECRET=secrets.token_hex(32),
        CREDENTIAL_ENCRYPTION_KEYS=Fernet.generate_key().decode(), COOKIE_SECURE="0",
        PUBLIC_APP_URL=f"http://127.0.0.1:{args.port}",
        TRUSTED_BROWSER_ORIGINS="http://127.0.0.1:8080,http://localhost:8080",
        TRUSTED_WIDGET_ORIGINS="http://127.0.0.1:8080,http://localhost:8080")
    from db.session import init_db
    from controlplane.keys import ensure_tenant, issue_key
    from controlplane.tenant_context import use_tenant
    from gateway.main import app
    from fastapi.testclient import TestClient
    init_db()
    tenant = "shopper_demo"
    with use_tenant(tenant):
        ensure_tenant(tenant, "Synthetic Shopper Demo")
        _, key = issue_key(tenant, role="supervisor", mode="test")
    credentials = private / "merchant.json"
    credentials.write_text(json.dumps({"tenant_id": tenant, "authorization": "Bearer " + key}))
    credentials.chmod(0o600)
    headers = {"Authorization": "Bearer " + key}
    with deterministic_models(), TestClient(app) as client:
        steps = [
            client.put("/v1/desk/settings", headers=headers, json={"brand_name": "Synthetic Shopper Demo", "website_url": "shop.example.test", "support_email": "help@example.test"}),
            client.post("/v1/knowledge/text", headers=headers, json={"title": "Return and refund policy", "category": "returns", "text": POLICY}),
        ]
        assert all(r.status_code == 200 for r in steps)
        sid = client.post("/v1/desk/test/sessions", headers=headers).json()["session_id"]
        answer = client.post(f"/v1/desk/test/sessions/{sid}/messages", headers=headers, json={"message": "What is the return policy?"})
        assert answer.status_code == 200 and answer.json().get("citations"), "Test graph must retrieve policy"
        assert client.put("/v1/desk/setup", headers=headers, json={"accept_test": True, "skip_installation": True}).status_code == 200
        assert client.post("/v1/desk/activation", headers=headers, json={"enabled": True}).status_code == 200
    print(f"Synthetic backend: http://127.0.0.1:{args.port}; tenant: {tenant}", flush=True)
    print(f"Server-side merchant fixture credential file (keep private): {credentials}", flush=True)
    import uvicorn
    with deterministic_models():
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
