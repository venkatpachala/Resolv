"""A1 sign up as the v3 screens draw it: the form, each problem under its own field, and nothing typed is lost."""
import uuid

import pytest

SHORT = "Use 8 to 256 characters"


def _form(**over):
    data = {"brand": "Juniper & Co.", "email": f"a1-{uuid.uuid4().hex[:8]}@brand.test", "password": "stoneware-1"}
    data.update(over)
    return data


@pytest.mark.parametrize("brand", ["", "   "])
def test_brand_name_is_required(client, brand):
    reply = client.post("/signup", data=_form(brand=brand))
    assert reply.status_code == 422 and "Enter a brand name of up to 128 characters" in reply.text


def test_every_problem_is_reported_at_once(client):
    reply = client.post("/signup", data={"brand": "", "email": "not-an-email", "password": "linen"})
    for words in ("Enter a brand name of up to 128 characters", "Enter a valid email", SHORT):
        assert words in reply.text


def test_a_short_password_is_shown_under_the_password_field_and_the_rest_is_kept(client):
    data = _form(password="linen")
    reply = client.post("/signup", data=data)
    assert reply.status_code == 422
    assert reply.text.index('id="password"') < reply.text.index(SHORT)
    assert 'value="Juniper &amp; Co."' in reply.text and f'value="{data["email"]}"' in reply.text


def test_the_password_is_never_echoed_back_into_the_page(client):
    assert "stoneware-1" not in client.post("/signup", data=_form(email="not-an-email")).text


def test_a_server_failure_keeps_what_was_typed_and_creates_no_session(client, monkeypatch):
    from identity.registration import RegistrationError

    def broken(*args, **kwargs):
        raise RegistrationError("Try again shortly", 503)

    monkeypatch.setattr("gateway.routers.console.begin_registration", broken)
    data = _form()
    reply = client.post("/signup", data=data)
    assert reply.status_code == 503 and "Try again shortly" in reply.text
    assert f'value="{data["email"]}"' in reply.text and "d2c_owner" not in reply.cookies


def test_the_form_has_the_parts_the_screen_behaviour_needs(client):
    page = client.get("/signup").text
    assert "/_resolv/static/js/auth-submit.js" in page
    assert 'class="show"' in page and 'data-busy="Creating account…"' in page
    assert client.get("/_resolv/static/js/auth-submit.js").status_code == 200
