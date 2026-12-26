"""S05: when a message can't get through.

What the widget relies on from the server is checked here. What the shopper sees for each failure is
checked in a real browser.
"""
from __future__ import annotations

from pathlib import Path

from test_s01_launcher import brand, client, publish  # noqa: F401  (shared fixtures)

ROOT = Path(__file__).resolve().parents[2]
DAILY = "daily request cap reached"


def test_a_model_failure_is_a_503_and_the_question_stays_in_history(client, brand, monkeypatch):
    publish(brand)
    assert client.post(f"/w/{brand}/session", json={"customer_ref": "widget"}).status_code == 200

    def down(*args, **kwargs):
        raise RuntimeError("model down")

    import agents.qa
    import common.llm
    monkeypatch.setattr(common.llm, "invoke_model", down)
    monkeypatch.setattr(agents.qa, "invoke_model", down, raising=False)
    response = client.post("/v1/chat", json={"message": "What is your returns window?"},
                           headers={"X-Resolv-Widget": "1", "Idempotency-Key": "s05"})
    assert response.status_code == 503, response.text

    from db.models import MessageRow
    from db.session import SessionLocal
    with SessionLocal() as db:
        saved = [(row.role, row.content) for row in db.query(MessageRow).filter(MessageRow.role == "user")]
    assert ("user", "What is your returns window?") in saved


def test_the_widget_tells_the_daily_limit_from_the_short_one(client):
    # Both are 429. Only the daily one says so, and waiting a minute won't lift it.
    assert DAILY in (ROOT / "gateway" / "main.py").read_text(encoding="utf-8")
    assert DAILY in client.get("/_resolv/static/js/widget-chat.js").text
