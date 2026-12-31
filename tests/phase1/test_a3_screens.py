"""A3 reset password as the v3 screens draw it: forgot, link sent, new password, mismatch, expired."""
import uuid

from resolv.auth import reset


def test_forgot_reads_as_designed(client):
    page = client.get("/forgot-password").text
    assert "Send reset link" in page and "Enter your account email" in page and "Back to log in" in page


def test_link_sent_looks_the_same_for_any_email(client):
    email = f"nobody-{uuid.uuid4().hex[:8]}@brand.test"
    page = client.post("/forgot-password", data={"email": email}).text
    assert "<h1" in page and "Check your email" in page
    assert f"If an account exists for {email}, we sent a link. It expires in 1 hour." in page


def test_the_typed_email_cannot_inject_markup(client):
    page = client.post("/forgot-password", data={"email": "<b>x</b>@brand.test"}).text
    assert "<b>x</b>" not in page


def test_new_password_has_show_on_both_boxes(client, monkeypatch):
    monkeypatch.setattr(reset, "token_owner", lambda token: "owner")
    page = client.get("/reset-password?token=t").text
    assert "Confirm password" in page and "Save new password" in page and page.count('class="show"') == 2


def test_a_mismatch_is_shown_under_confirm_only(client, monkeypatch):
    monkeypatch.setattr(reset, "token_owner", lambda token: "owner")
    reply = client.post("/reset-password", data={"token": "t", "password": "linen-soft-2026", "confirm": "linen-soft-2025"})
    assert reply.status_code == 400 and reply.text.count("Passwords don&#39;t match") == 1
    assert reply.text.index('id="confirm"') < reply.text.index("Passwords don&#39;t match")
    assert 'class="banner' not in reply.text


def test_an_expired_link_offers_a_new_one(client):
    reply = client.get("/reset-password?token=not-a-token")
    assert reply.status_code == 400
    for words in ("This link has expired.", "Reset links work once, for 1 hour.", "Send a new link", "Back to log in"):
        assert words in reply.text
    posted = client.post("/reset-password", data={"token": "nope", "password": "linen-soft-2026", "confirm": "linen-soft-2026"})
    assert "This link has expired." in posted.text and 'class="banner' not in posted.text
