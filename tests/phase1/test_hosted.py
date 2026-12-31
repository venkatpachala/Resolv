"""Running behind a hosting proxy with no separate worker (Render free)."""
import time
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from resolv import inline_worker
from resolv.app import app
from resolv.auth.limits import SIGNUP_LIMIT


ROOT = Path(__file__).resolve().parents[2]


def _signup(client, i, headers):
    return client.post("/signup", json={"email": f"h{i}@example.com", "password": "password-123", "brand": "B"},
                       headers=headers)


def test_with_no_client_ip_header_setting_it_is_ignored(client, monkeypatch):
    monkeypatch.delenv("CLIENT_IP_HEADER", raising=False)
    codes = [_signup(client, i, {"cf-connecting-ip": f"203.0.113.{i}"}).status_code for i in range(SIGNUP_LIMIT + 1)]
    assert codes[-1] == 429


def test_the_proxy_header_is_each_visitors_address(client, monkeypatch):
    monkeypatch.setenv("CLIENT_IP_HEADER", "cf-connecting-ip")
    same = [_signup(client, i, {"cf-connecting-ip": "203.0.113.7", "x-forwarded-for": f"198.51.100.{i}"}).status_code
            for i in range(SIGNUP_LIMIT + 1)]
    assert same[-1] == 429
    assert _signup(client, 99, {"cf-connecting-ip": "203.0.113.8"}).status_code != 429


def test_every_route_sees_the_address_and_https(monkeypatch):
    monkeypatch.setenv("CLIENT_IP_HEADER", "cf-connecting-ip")
    seen = {}

    async def inner(scope, receive, send):
        seen.update(client=scope["client"][0], scheme=scope["scheme"])

    import asyncio

    from resolv.proxy import BehindProxy

    scope = {"type": "http", "client": ("10.1.2.3", 1), "scheme": "http",
             "headers": [(b"cf-connecting-ip", b"203.0.113.9"), (b"x-forwarded-proto", b"https")]}
    asyncio.run(BehindProxy(inner)(scope, None, None))
    assert seen == {"client": "203.0.113.9", "scheme": "https"}
    bad = dict(scope, client=("10.1.2.3", 1), headers=[(b"cf-connecting-ip", b"not-an-address")])
    asyncio.run(BehindProxy(inner)(bad, None, None))
    assert seen["client"] == "10.1.2.3"


def test_the_worker_runs_inside_the_web_app_when_asked(monkeypatch):
    monkeypatch.setenv("RUN_WORKER_IN_WEB", "1")
    with TestClient(app) as client:
        for _ in range(50):
            if client.get("/ready").json().get("worker") == "ok":
                break
            time.sleep(0.1)
        assert client.get("/ready").json()["worker"] == "ok"
    assert not inline_worker.running()


def test_it_does_not_run_by_default(monkeypatch):
    monkeypatch.delenv("RUN_WORKER_IN_WEB", raising=False)
    with TestClient(app):
        assert not inline_worker.running()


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


def test_connection_checks_can_be_live_while_the_old_tools_stay_mocked(monkeypatch):
    from resolv.connections import health

    monkeypatch.setenv("TOOLS_MODE", "mock")
    monkeypatch.delenv("CONNECTION_CHECKS", raising=False)
    assert not health.live_checks()
    monkeypatch.setenv("CONNECTION_CHECKS", "live")
    assert health.live_checks()
