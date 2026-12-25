"""Step 0: the v3 landing page is the front door of the app."""
import re


def test_the_front_page_is_the_v3_landing_page(client):
    reply = client.get("/")
    assert reply.status_code == 200
    assert "Live chat that answers," in reply.text and 'id="demo"' in reply.text
    assert reply.text.count('href="/signup"') == 4 and 'href="/login"' in reply.text


def test_every_stylesheet_the_landing_page_asks_for_is_served(client):
    sheets = re.findall(r'<link rel="stylesheet" href="([^"]+)"', client.get("/").text)
    assert len(sheets) == 4
    for href in sheets:
        assert href.startswith("/_resolv/static/") and client.get(href).status_code == 200, href


def test_a_signed_in_owner_who_clicks_start_free_goes_to_the_console(signed_in):
    assert signed_in.get("/").status_code == 200
    started = signed_in.get("/signup", follow_redirects=False)
    assert started.status_code == 303 and started.headers["location"] == "/app"


def test_every_link_on_the_landing_page_opens(client):
    page = client.get("/").text
    links = set(re.findall(r'<a [^>]*href="([^"]+)"', page))
    assert {"/signup", "/login", "#how"} <= links
    for link in links - {"#"}:
        if link.startswith("#"):
            assert f'id="{link[1:]}"' in page, link
        else:
            assert client.get(link).status_code == 200, link
