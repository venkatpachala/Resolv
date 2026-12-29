"""The new shopper widget's files. No route serves its page yet; these hold what its scripts rely on in the app."""
from pathlib import Path

from controlplane.turns import finish_turn

ROOT = Path(__file__).resolve().parents[2]
CHAT = (ROOT / "resolv/web/static/js/widget-chat.js").read_text(encoding="utf-8")
NOT_COVERED = "The uploaded policy does not specify this. Please contact the support team for confirmation."


def test_messages_are_only_ever_shown_as_text():
    assert "innerHTML" not in CHAT and "insertAdjacentHTML" not in CHAT


def test_the_widget_knows_the_bots_not_covered_sentence():
    # If the bot's wording changes, the widget stops offering what to do next.
    assert NOT_COVERED in (ROOT / "agents" / "qa.py").read_text(encoding="utf-8") and NOT_COVERED in CHAT


def test_the_widget_tells_the_daily_limit_from_the_short_one():
    # Both are 429. Only the daily one says so, and waiting a minute won't lift it.
    daily = "daily request cap reached"
    assert daily in (ROOT / "gateway" / "main.py").read_text(encoding="utf-8") and daily in CHAT


def test_the_labels_the_widget_relies_on():
    def label(data):
        return finish_turn({"response": "ok", **data}, message="hi", tenant_id="t", customer_ref="c")["disposition"]

    assert label({}) == "answered"
    assert label({"escalated": True}) == "handoff"
    assert label({"status": "human_owned"}) == "human_owned"
    assert label({"blocked": True}) == "blocked"
