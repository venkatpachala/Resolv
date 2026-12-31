"""A1 sign up as the v3 screens draw it: 02 form, 03 email taken, 04 short password, 05 creating, 06 server error."""
import uuid

import pytest

from resolv.auth import accounts
from resolv.config import SESSION_COOKIE

SERVER_ERROR = "We couldn't create your account. Try again."
TAKEN = "This email already has an account."
SHORT = "Use at least 8 characters"


def _form(**over):
    data = {"brand": "Juniper & Co.", "email": f"a1-{uuid.uuid4().hex[:8]}@brand.test", "password": "stoneware-1"}
    data.update(over)
    return data


@pytest.mark.parametrize("brand", ["", "   "])
def test_brand_name_is_required(client, brand):
    data = _form(brand=brand)
    reply = client.post("/signup", json=data)
    assert reply.status_code == 400
    assert reply.json()["fields"] == {"brand": "Enter your brand name"}
    assert accounts.find(data["email"]) is None


def test_every_problem_is_reported_at_once(client):
    reply = client.post("/signup", json={"brand": "", "email": "not-an-email", "password": "linen"})
    assert reply.json()["fields"] == {"brand": "Enter your brand name", "email": "Enter a valid email", "password": SHORT}


def test_a_taken_email_is_shown_under_the_email_field_with_a_log_in_link(client, owner):
    reply = client.post("/signup", data=_form(email=owner["email"]))
    assert reply.status_code == 400
    page = reply.text
    assert TAKEN in page and 'href="/login"' in page.split(TAKEN)[1][:120] and "Log in instead?" in page
    assert page.index('id="email"') < page.index(TAKEN) < page.index('id="password"')
    assert 'value="Juniper &amp; Co."' in page and f'value="{owner["email"]}"' in page
    assert "stoneware-1" not in page  # the password is never echoed back into the page


def test_a_short_password_is_shown_under_the_password_field(client):
    reply = client.post("/signup", data=_form(password="linen"))
    assert reply.status_code == 400
    assert reply.text.index('id="password"') < reply.text.index(SHORT)


def test_a_server_failure_keeps_what_was_typed_and_creates_no_session(client, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("database is down")

    monkeypatch.setattr(accounts, "create", broken)
    data = _form()
    reply = client.post("/signup", data=data)
    assert reply.status_code == 500
    assert SERVER_ERROR in reply.text.replace("&#39;", "'")
    assert f'value="{data["email"]}"' in reply.text and SESSION_COOKIE not in reply.cookies
    as_json = client.post("/signup", json=_form())
    assert as_json.status_code == 500 and as_json.json()["detail"] == SERVER_ERROR


def test_the_form_has_the_parts_the_screen_behaviour_needs(client):
    page = client.get("/signup").text
    assert "/_resolv/static/js/signup.js" in page
    assert 'class="show"' in page and 'data-busy="Creating account…"' in page
    assert client.get("/_resolv/static/js/signup.js").status_code == 200
