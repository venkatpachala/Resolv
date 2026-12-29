"""A logged-in visitor to the front page gets a Console button with a short loading tick."""


def test_logged_out_visitors_see_the_page_as_before(client):
    page = client.get("/")
    assert page.status_code == 200 and "data-console" not in page.text and "console.js" not in page.text
    client.cookies.set("d2c_owner", "broken")
    assert "data-console" not in client.get("/").text


def test_logged_in_visitors_get_a_console_button(signed_in):
    page = signed_in.get("/")
    assert 'href="/app" data-console>Console</a>' in page.text
    assert 'href="/login">Log in</a>' not in page.text and 'href="/signup">Start free</a>' in page.text
    assert page.text.count("data-console>Console</a>") == 2  # the header and the phone menu
    assert "/_resolv/static/js/console.js" in page.text and page.headers["cache-control"] == "no-store"
    assert signed_in.get("/_resolv/static/js/console.js").status_code == 200


def test_visitors_see_a_console_link_that_asks_them_to_log_in(client):
    assert client.get("/").text.count('href="/app">Console</a>') == 2
    asked = client.get("/app", follow_redirects=False)
    assert asked.status_code == 303 and asked.headers["location"].startswith("/login")


def test_the_vercel_copy_sends_console_to_the_app():
    import json
    from pathlib import Path

    config = Path(__file__).resolve().parents[2] / "docs/product-design/v3/screens/landing/vercel.json"
    sent = {r["source"]: r["destination"] for r in json.loads(config.read_text(encoding="utf-8"))["redirects"]}
    assert sent["/app"].endswith("/app")


def test_a_second_account_can_be_made_from_the_same_browser(signed_in):
    import uuid

    from tests.phase1.conftest import log_out

    assert "Create another account" in signed_in.get("/app/account").text
    out = log_out(signed_in, next="/signup")
    assert out.status_code == 303 and out.headers["location"] == "/signup"
    assert 'id="signup"' in signed_in.get("/signup").text
    email = f"second-{uuid.uuid4().hex[:8]}@brand.test"
    made = signed_in.post("/signup", data={"brand": "Second Brand", "email": email, "password": "correct horse 9"},
                          follow_redirects=False)
    assert made.status_code == 303 and made.headers["location"].startswith("/verify-email")


def test_logging_out_only_goes_to_our_own_sign_in_pages(signed_in):
    from tests.phase1.conftest import log_out

    assert log_out(signed_in, next="https://evil.example").headers["location"] == "/"
