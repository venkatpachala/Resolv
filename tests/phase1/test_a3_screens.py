"""A3 reset password as the v3 screens draw it: forgot, link sent, new password, expired."""
import uuid


def test_forgot_reads_as_designed(client):
    page = client.get("/forgot-password").text
    assert "Send reset link" in page and "Enter your account email" in page and "Back to log in" in page


def test_link_sent_looks_the_same_for_a_real_and_an_unknown_email(client, owner):
    pages = []
    for email in (owner["email"], f"nobody-{uuid.uuid4().hex[:8]}@brand.test"):
        reply = client.post("/v1/auth/forgot-password", data={"email": email, "_csrf": ""})
        assert reply.status_code == 200 and "Check your email" in reply.text and email not in reply.text
        pages.append(reply.text)
    assert pages[0] == pages[1]


def test_new_password_has_show_on_both_boxes(client):
    page = client.get("/reset-password?token=t").text
    assert "Confirm password" in page and "Save new password" in page and page.count('class="show"') == 2


def test_an_expired_link_offers_a_new_one(client):
    reply = client.post("/v1/auth/reset-password", data={"token": "nope", "password": "linen-soft-2026", "_csrf": ""})
    assert reply.status_code == 422
    for words in ("This reset link is invalid or expired.", "Send a new link", "Back to log in"):
        assert words in reply.text
