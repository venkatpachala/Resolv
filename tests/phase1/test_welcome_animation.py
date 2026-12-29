"""After signing in or up, the next page shows a short success tick before the console."""
import uuid
from pathlib import Path

from identity.registration import COOKIE, flow_csrf
from tests.registration_helpers import captured_registration_code

SCRIPT = "/_resolv/static/js/welcome.js"
ROOT = Path(__file__).resolve().parents[2]


def _welcome(response):
    return response.cookies.get("resolv_welcome")


def test_password_sign_up_says_account_created(client):
    reply = client.post("/signup", data={"email": f"w-{uuid.uuid4().hex[:8]}@brand.test", "password": "stoneware-1",
                                         "brand": "Juniper"}, follow_redirects=False)
    assert reply.status_code == 303 and _welcome(reply) is None  # not yet: the emailed code comes first
    token = client.cookies[COOKIE]
    done = client.post("/v1/auth/verify-email", data={"code": captured_registration_code(token), "_csrf": flow_csrf(token)},
                       follow_redirects=False)
    assert done.status_code == 303 and _welcome(done) == "signup"


def test_password_log_in_says_signed_in_and_the_script_can_read_it(client, owner):
    reply = client.post("/login", data={"email": owner["email"], "password": owner["password"]}, follow_redirects=False)
    assert _welcome(reply) == "signin"
    header = [h for h in reply.headers.get_list("set-cookie") if h.startswith("resolv_welcome=")][0].lower()
    assert "httponly" not in header and "max-age=15" in header


def test_a_failed_log_in_shows_nothing(client, owner):
    reply = client.post("/login", data={"email": owner["email"], "password": "wrong-password"})
    assert _welcome(reply) is None


def test_both_consoles_load_the_animation(signed_in):
    assert SCRIPT in signed_in.get("/app/account").text
    assert SCRIPT in (ROOT / "gateway/templates/app_base.html").read_text(encoding="utf-8")
    assert signed_in.get(SCRIPT).status_code == 200
