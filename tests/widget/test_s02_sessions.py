"""S02: the shopper's session, which lets a visitor come back after a refresh without logging in.

Endpoint and page behaviour. Expiry, new conversation, retry and two tabs are checked in a real browser.
"""
from __future__ import annotations

from test_s01_launcher import brand, client, publish  # noqa: F401  (shared fixtures)


def start(client, tenant, **headers):
    response = client.post(f"/w/{tenant}/session", json={"customer_ref": "widget"}, headers=headers)
    assert response.status_code == 200, response.text
    return response


def test_a_new_shopper_gets_a_cookie_that_page_scripts_cannot_read(client, brand):
    cookie = start(client, brand).headers["set-cookie"].lower()
    assert cookie.startswith("d2c_session=") and "httponly" in cookie and "samesite=lax" in cookie
    current = client.get("/v1/customer/session").json()
    assert current["tenant_id"] == brand and current["expires_at"]


def test_no_session_is_a_401(client):
    assert client.get("/v1/customer/session").status_code == 401


def test_in_production_the_cookie_also_works_inside_a_shops_own_site(client, brand, monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    cookie = start(client, brand).headers["set-cookie"].lower()
    for part in ("httponly", "secure", "samesite=none", "partitioned"):
        assert part in cookie, cookie
    assert cookie.count("samesite=") == 1 and cookie.count("; secure") == 1


def test_the_shopper_cannot_choose_who_they_are(client, brand):
    client.post(f"/w/{brand}/session", json={"customer_ref": "someone-else@example.com"})
    start_one = client.cookies.get("d2c_session")
    from identity.session import load_customer_session
    assert load_customer_session(start_one).customer_ref.startswith("visitor_")
    assert client.post(f"/w/{brand}/session", json={"customer_ref": "x", "tenant_id": "other"}).status_code == 400


def test_the_widget_loads_the_session_code_and_has_the_screens_it_needs(client, brand):
    publish(brand)
    page = client.get(f"/w/{brand}").text
    assert page.index("js/widget-session.js") < page.index("js/widget.js?")
    for part in ('id="restart"', 'id="confirm"', 'id="problem"'):
        assert part in page
    script = client.get("/_resolv/static/js/widget-session.js")
    assert script.status_code == 200 and "session_id" not in script.text
