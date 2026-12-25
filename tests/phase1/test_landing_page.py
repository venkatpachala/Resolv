"""Step 0: the v3 landing page is the front door of the app."""
import re


def test_the_front_page_is_the_v3_landing_page(client):
    reply = client.get("/")
    assert reply.status_code == 200
    assert "Live chat that answers," in reply.text and 'id="example"' in reply.text
    assert reply.text.count('href="/signup"') == 4 and 'href="/login"' in reply.text


def test_every_stylesheet_the_landing_page_asks_for_is_served(client):
    sheets = re.findall(r'<link rel="stylesheet" href="([^"]+)"', client.get("/").text)
    assert len(sheets) == 4
    for href in sheets:
        assert href.startswith("/_resolv/static/") and client.get(href).status_code == 200, href


def test_a_signed_in_owner_who_clicks_start_free_can_open_the_console_or_make_another_account(signed_in, owner):
    page = signed_in.get("/signup", follow_redirects=False)
    assert page.status_code == 200 and owner["email"] in page.text
    assert 'href="/app">Open console</a>' in page.text and "Create another account" in page.text


def test_every_link_on_the_landing_page_opens(client):
    page = client.get("/").text
    links = set(re.findall(r'<a [^>]*href="([^"]+)"', page))
    assert {"/signup", "/login", "#how"} <= links
    for link in links - {"#"}:
        if link.startswith("#"):
            assert f'id="{link[1:]}"' in page, link
        else:
            assert client.get(link).status_code == 200, link


def test_pricing_says_free_and_the_old_price_page_leads_there(client):
    page = client.get("/").text
    assert "Free to use" in page[page.index('id="pricing"'):]
    old = client.get("/pricing", follow_redirects=False)
    assert old.status_code == 302 and old.headers["location"] == "/#pricing"


def test_the_page_claims_nothing_the_product_does_not_do(client):
    page = client.get("/").text
    for claim in ("Pause any time", "10 minutes</span>", "Quick replies", "Topic rules", "Paste your"):
        assert claim not in page, claim
    assert page.count("Coming soon") == 2  # the branded chat, and the dashboard


def test_the_three_jobs_are_proper_tabs(client):
    page = client.get("/").text
    for name in re.findall(r'role="tab"[^>]*aria-controls="([^"]+)"', page):
        assert re.search(rf'role="tabpanel" id="{name}"', page), name
    assert page.count('role="tab"') == page.count('role="tabpanel"') == 3


def test_fonts_are_our_own_and_scripts_are_compressed(client):
    css = client.get("/_resolv/static/css/tokens.css").text
    assert "fonts.googleapis" not in css + client.get("/").text
    for font in re.findall(r'url\("(fonts/[^"]+)"\)', css):
        assert client.get("/_resolv/static/css/" + font).status_code == 200, font
    script = client.get("/_resolv/static/js/gsap.min.js", headers={"accept-encoding": "gzip"})
    assert script.headers.get("content-encoding") == "gzip"
