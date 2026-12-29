"""Running on Render free: the settings file and the image start the app and its worker."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_uptime_monitors_that_send_head_get_200(client):
    assert client.head("/health").status_code == 200
    assert client.get("/health").json()["db"] == "ok"


def test_the_render_file_describes_the_free_web_service():
    spec = yaml.safe_load((ROOT / "render.yaml").read_text(encoding="utf-8"))
    assert "databases" not in spec and len(spec["services"]) == 1
    service = spec["services"][0]
    assert (service["plan"], service["region"], service["branch"]) == ("free", "singapore", "PRITAM.EXE/main-test")
    assert service["healthCheckPath"] == "/health"
    env = {e["key"]: e for e in service["envVars"]}
    assert env["SMTP_PORT"]["value"] == "2587" and env["RUN_WORKER_IN_WEB"]["value"] == "1"
    assert env["CLIENT_IP_HEADER"]["value"] == "cf-connecting-ip" and env["LIVE_REFUNDS_ENABLED"]["value"] == "0"
    assert env["SHOPIFY_API_VERSION"]["value"] == "2026-10"
    assert env["TOOLS_MODE"]["value"] == "mock" and env["CONNECTION_CHECKS"]["value"] == "live"
    for secret in ("DATABASE_URL", "OPENAI_API_KEY", "SENTRY_DSN", "SMTP_PASSWORD", "CREDENTIAL_ENCRYPTION_KEYS",
                   "RESOLV_GOOGLE_CLIENT_SECRET", "SHOPIFY_API_SECRET", "TURNSTILE_SECRET_KEY"):
        assert env[secret] == {"key": secret, "sync": False}


def test_the_image_starts_the_new_app():
    assert "deployments/render/start.sh" in (ROOT / "Dockerfile").read_text(encoding="utf-8").split("CMD ", 1)[1]
    start = (ROOT / "deployments/render/start.sh").read_text(encoding="utf-8")
    assert "gateway.main:app" in start and "controlplane.worker" in start and "RENDER_EXTERNAL_URL" in start
