"""A logged-in visitor to the front page gets a Console button with a short loading tick."""


def test_logged_out_visitors_see_the_page_as_before(client):
    page = client.get("/")
    assert page.status_code == 200 and "data-console" not in page.text and "console.js" not in page.text
    client.cookies.set("resolv_session", "broken")
    assert "data-console" not in client.get("/").text


def test_logged_in_visitors_get_a_console_button(signed_in):
    page = signed_in.get("/")
    assert 'href="/app" data-console>Console</a>' in page.text
    assert 'href="/login">Log in</a>' in page.text and 'href="/signup">Start free</a>' in page.text
    assert "/_resolv/static/js/console.js" in page.text and page.headers["cache-control"] == "no-store"
    assert signed_in.get("/_resolv/static/js/console.js").status_code == 200
