"""Phase 1 watch (build plan section 9): auth_events_total{event, outcome} on /metrics."""
from __future__ import annotations

import re
import uuid

import pytest


def _value(client, event, outcome):
    text = client.get("/metrics").text
    match = re.search(rf'^auth_events_total\{{event="{event}",outcome="{outcome}"\}} ([0-9.e+]+)$', text, re.M)
    return float(match.group(1)) if match else 0.0


def _login(client, email, password):
    return client.post("/login", json={"email": email, "password": password})


def test_sign_up_log_in_and_log_out_are_counted(client):
    before = {k: _value(client, *k) for k in [("signup", "ok"), ("login", "ok"), ("logout", "ok")]}
    email = f"m-{uuid.uuid4().hex[:8]}@brand.test"
    client.post("/signup", json={"email": email, "password": "correct-horse-battery", "brand": "Phase One Co"})
    client.post("/logout")
    _login(client, email, "correct-horse-battery")
    for key, was in before.items():
        assert _value(client, *key) == was + 1, key


def test_failed_log_ins_and_the_lockout_are_counted(client, owner):
    failed, started, refused = (_value(client, "login", "failed"), _value(client, "lockout", "started"),
                                _value(client, "lockout", "refused"))
    for _ in range(5):
        _login(client, owner["email"], "wrong-password-x")
    _login(client, owner["email"], owner["password"])
    assert _value(client, "login", "failed") == failed + 5
    assert _value(client, "lockout", "started") == started + 1
    assert _value(client, "lockout", "refused") == refused + 1


def test_reset_requests_and_resets_are_counted(client, owner, monkeypatch):
    sent = []
    monkeypatch.setattr("resolv.mail.send", lambda to, subject, text: sent.append(text))
    requested, done = _value(client, "reset", "requested"), _value(client, "reset", "ok")
    client.post("/forgot-password", json={"email": owner["email"]})
    token = re.search(r"token=([A-Za-z0-9_\-]+)", sent[-1]).group(1)
    client.post("/reset-password", json={"token": token, "password": "brand-new-pass-1"})
    assert _value(client, "reset", "requested") == requested + 1
    assert _value(client, "reset", "ok") == done + 1


def test_a_refused_bot_check_is_counted(client, monkeypatch):
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "test-only-turnstile-secret")
    before = _value(client, "bot_check", "refused")
    client.post("/signup", json={"email": f"b-{uuid.uuid4().hex[:8]}@brand.test", "password": "correct-horse-battery", "brand": "Phase One Co"})
    assert _value(client, "bot_check", "refused") == before + 1


def test_labels_never_carry_an_email_or_address(client, owner):
    _login(client, owner["email"], "wrong-password-x")
    lines = [line for line in client.get("/metrics").text.splitlines() if line.startswith("auth_events_total{")]
    assert lines and all("@" not in line and owner["tenant_id"] not in line for line in lines)


def test_in_production_metrics_need_the_token(client, monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("METRICS_TOKEN", "test-metrics-token")
    assert client.get("/metrics").status_code == 401
    ok = client.get("/metrics", headers={"authorization": "Bearer test-metrics-token"})
    assert ok.status_code == 200 and "auth_events_total" in ok.text


def test_a_fresh_server_lists_the_counter_before_any_sign_in():
    """Dashboards and alerts need the series from the first scrape, not after the first event."""
    import subprocess
    import sys

    script = ("from fastapi.testclient import TestClient\n"
              "from resolv.app import app\n"
              "print(TestClient(app).get('/metrics').text)\n")
    out = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-2000:]
    assert "# TYPE auth_events_total counter" in out.stdout
