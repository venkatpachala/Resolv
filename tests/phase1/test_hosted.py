"""Running on a host with no separate worker (Render free)."""
import time

from fastapi.testclient import TestClient

from resolv import inline_worker
from resolv.app import app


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
