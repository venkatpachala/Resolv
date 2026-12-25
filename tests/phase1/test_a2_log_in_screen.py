"""A2 log in as the v3 screens draw it: 01 form with Show, 02 wrong details, 03 locked with a countdown."""
import re
import uuid


def _fail(client, email, times=1):
    for _ in range(times):
        reply = client.post("/login", data={"email": email, "password": "wrong-password-x"})
    return reply


def test_the_form_reads_as_designed(client):
    page = client.get("/login").text
    assert "<h1>Welcome back</h1>" in page and "Forgot password?" in page and 'class="show"' in page
    assert "/_resolv/static/js/show-password.js" in page
    assert client.get("/_resolv/static/js/show-password.js").status_code == 200


def test_wrong_details_use_the_design_wording_once(client, owner):
    reply = _fail(client, owner["email"])
    assert reply.status_code == 401
    assert reply.text.count("Email or password is incorrect.") == 1 and 'class="form-error"' in reply.text
    assert f'value="{owner["email"]}"' in reply.text


def test_a_locked_account_shows_the_minutes_left_and_a_countdown(client):
    email = f"lock-{uuid.uuid4().hex[:8]}@brand.test"
    _fail(client, email, 5)
    reply = _fail(client, email)
    assert reply.status_code == 429 and "Too many attempts. Try again in 15 minutes." in reply.text
    left = int(re.search(r'data-lock-seconds="(\d+)"', reply.text).group(1))
    assert 880 <= left <= 900 and "/_resolv/static/js/login.js" in reply.text


def test_an_unlocked_page_has_no_countdown(client):
    assert "data-lock-seconds" not in client.get("/login").text
