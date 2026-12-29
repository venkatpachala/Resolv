"""The account pages' forms post to ``gateway.main``'s own routes, with the hidden ``_csrf`` proof it requires."""
import re
import uuid

from fastapi.testclient import TestClient

from gateway.main import app as gateway_app
from identity.registration import COOKIE, flow_csrf
from tests.registration_helpers import captured_registration_code

ORIGIN = {"Origin": "https://testserver"}
PASSWORD = "correct-horse-battery"


def _client(app):
    peer = uuid.uuid4().int
    return TestClient(app, base_url="https://testserver",
                      client=(f"198.18.{(peer >> 8) % 256}.{peer % 256}", 49152))


def _form(page: str, action: str) -> str:
    found = re.search(rf'<form[^>]*action="{re.escape(action)}"[^>]*>.*?</form>', page, re.S)
    assert found, f"no form posting to {action}"
    return found.group(0)


def _proof(form: str) -> str:
    found = re.search(r'name="_csrf" value="([^"]*)"', form)
    assert found, "form has no _csrf field"
    return found.group(1)


def _sign_up(client, extra=None, domain="example.com"):
    data = {"brand": "Shared Pages", "email": f"{uuid.uuid4().hex}@{domain}", "password": PASSWORD, **(extra or {})}
    return client.post("/signup", data=data, headers=ORIGIN, follow_redirects=False)


def _verify_gateway_email(client):
    token = client.cookies[COOKIE]
    verified = client.post("/v1/auth/verify-email",
                           data={"code": captured_registration_code(token), "_csrf": flow_csrf(token)},
                           headers=ORIGIN, follow_redirects=False)
    assert verified.status_code == 303, verified.text


def test_gateway_signup_log_out_and_log_in_work_from_its_own_pages():
    client = _client(gateway_app)
    form = _form(client.get("/signup").text, "/signup")
    assert _sign_up(client, {"_csrf": _proof(form)}, domain="example.test").status_code == 303
    _verify_gateway_email(client)

    page = client.get("/app/account").text
    logout = _form(page, "/logout")
    out = client.post("/logout", data={"_csrf": _proof(logout)}, headers=ORIGIN, follow_redirects=False)
    assert out.status_code == 303

    _proof(_form(client.get("/login").text, "/login"))


def test_gateway_recovery_and_password_forms_use_its_routes():
    client = _client(gateway_app)
    _proof(_form(client.get("/forgot-password").text, "/v1/auth/forgot-password"))
    reset = _form(client.get("/reset-password").text, "/v1/auth/reset-password")
    _proof(reset)
    assert 'name="token"' in reset

    _sign_up(client, {"_csrf": _proof(_form(client.get("/signup").text, "/signup"))}, domain="example.test")
    _verify_gateway_email(client)
    page = client.get("/app/account").text
    change = _form(page, "/v1/auth/password")
    _proof(change)
    assert 'name="current_password"' in change and 'name="new_password"' in change
    assert "/app/account/delete" not in page  # there is no such route
    assert 'href="/app/sandbox"' in page
