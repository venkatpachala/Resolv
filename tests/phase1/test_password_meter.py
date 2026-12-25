"""Every place an owner types a new password shows the strength meter."""
import re

from resolv.auth import reset

SCRIPT = "/_resolv/static/js/password-meter.js"


def _metered_inputs(page):
    return re.findall(r'<input[^>]*id="([^"]+)"[^>]*data-meter', page)


def test_sign_up_meters_the_password(client):
    page = client.get("/signup").text
    assert _metered_inputs(page) == ["password"] and SCRIPT in page
    assert client.get(SCRIPT).status_code == 200


def test_reset_meters_the_new_password_only(client, monkeypatch):
    monkeypatch.setattr(reset, "token_owner", lambda token: "owner")
    page = client.get("/reset-password?token=t").text
    assert _metered_inputs(page) == ["password"] and SCRIPT in page and "8 or more characters" in page


def test_change_password_meters_the_new_password_only(signed_in):
    page = signed_in.get("/app/account").text
    assert _metered_inputs(page) == ["new"] and SCRIPT in page and "8 or more characters" in page


def test_log_in_has_no_meter(client):
    assert SCRIPT not in client.get("/login").text
