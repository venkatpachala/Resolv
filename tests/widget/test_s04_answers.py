"""S04: how answers are shown.

The server labels a reply answered, handoff, human_owned or blocked. It has no label for "the policy
doesn't cover this", so the widget knows that one by the bot's fixed sentence. What the shopper sees for
each kind is checked in a real browser.
"""
from __future__ import annotations

from pathlib import Path

from test_s01_launcher import client  # noqa: F401  (shared fixture)
from controlplane.turns import finish_turn

ROOT = Path(__file__).resolve().parents[2]
NOT_COVERED = "The uploaded policy does not specify this. Please contact the support team for confirmation."


def test_the_widget_knows_the_bots_not_covered_sentence(client):
    # If the bot's wording changes, the widget stops offering what to do next.
    assert NOT_COVERED in (ROOT / "agents" / "qa.py").read_text(encoding="utf-8")
    assert NOT_COVERED in client.get("/_resolv/static/js/widget-chat.js").text


def test_the_labels_the_widget_relies_on():
    def label(data):
        return finish_turn({"response": "ok", **data}, message="hi", tenant_id="t", customer_ref="c")["disposition"]

    assert label({}) == "answered"
    assert label({"escalated": True}) == "handoff"
    assert label({"status": "human_owned"}) == "human_owned"
    assert label({"blocked": True}) == "blocked"
