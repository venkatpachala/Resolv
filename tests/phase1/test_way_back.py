"""Every page a visitor can reach has a visible way back to the website."""
import pytest

BACK = "Back to website"
OPEN = ["/login", "/login?signed_out=1", "/signup", "/forgot-password", "/reset-password?token=x",
        "/docs", "/status", "/support", "/privacy", "/terms"]
CONSOLE = ["/app", "/app/brand", "/app/connections", "/app/account", "/app/inbox", "/app/knowledge",
           "/app/sandbox", "/app/install", "/login", "/signup"]


@pytest.mark.parametrize("path", OPEN)
def test_public_pages_link_back_to_the_website(client, path):
    page = client.get(path).text
    assert BACK in page and 'href="/"' in page


@pytest.mark.parametrize("path", CONSOLE)
def test_console_pages_link_back_to_the_website_and_home(signed_in, path):
    page = signed_in.get(path).text
    assert BACK in page and 'href="/"' in page and 'href="/app"' in page


def test_the_back_button_never_shows_a_stale_or_private_page(client, signed_in):
    for path in ("/login", "/signup", "/app", "/app/account"):
        assert signed_in.get(path).headers["cache-control"] == "no-store", path
