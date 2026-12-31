"""S03: the message box and conversation history.

What the widget relies on from the server, and what the page holds. Sending, retrying, drafts and
history after a refresh are checked in a real browser.
"""
from __future__ import annotations

from test_s01_launcher import brand, client, publish  # noqa: F401  (shared fixtures)


def session(client, tenant):
    assert client.post(f"/w/{tenant}/session", json={"customer_ref": "widget"}).status_code == 200


def test_the_server_refuses_blank_and_over_long_messages(client, brand):
    session(client, brand)
    for message in ("", "   ", "x" * 1001):
        response = client.post("/v1/chat", json={"message": message}, headers={"X-Resolv-Widget": "1"})
        assert response.status_code == 422, (len(message), response.text)


def test_no_session_cannot_send_or_read(client):
    assert client.post("/v1/chat", json={"message": "hello"}).status_code == 401
    assert client.get("/v1/customer/cases/anything/messages").status_code == 401


def test_one_shopper_cannot_read_another_conversation(client, brand):
    session(client, brand)
    assert client.get("/v1/customer/cases/not-mine/messages").status_code == 404


def test_the_widget_has_the_composer_and_loads_the_chat_code(client, brand):
    publish(brand)
    page = client.get(f"/w/{brand}").text
    assert page.index("js/widget-chat.js") < page.index("js/widget.js?")
    for part in ('id="log"', 'id="question"', 'maxlength="1000"', 'id="send"', 'id="count"'):
        assert part in page
    assert "Attach photo" not in page and 'aria-disabled="true"' not in page


def test_messages_are_only_ever_shown_as_text(client):
    script = client.get("/_resolv/static/js/widget-chat.js")
    assert script.status_code == 200
    assert "innerHTML" not in script.text and "insertAdjacentHTML" not in script.text
