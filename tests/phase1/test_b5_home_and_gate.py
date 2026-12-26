"""B5 home with the setup checklist, and the gate that guards every /app page (new and legacy)."""
from __future__ import annotations

import uuid

from resolv.config import SESSION_COOKIE


def test_home_shows_the_setup_checklist_in_order(signed_in):
    page = signed_in.get("/app")
    assert page.status_code == 200
    text = page.text
    assert text.index("Add your brand") < text.index("Add your policies") < text.index("Test a few") < text.index("Install the widget")


def test_checklist_ticks_brand_details_once_saved(signed_in, owner):
    from resolv.brand.profile import checklist

    before = {step["key"]: step["done"] for step in checklist(owner["tenant_id"])}
    signed_in.post("/app/brand", json={"name": "Done Co", "website": "done.example", "support_email": "care@done.example"})
    after = {step["key"]: step["done"] for step in checklist(owner["tenant_id"])}
    assert before["brand"] is False and after["brand"] is True


def test_brand_details_are_not_ticked_without_a_support_email(owner):
    from resolv.brand.profile import checklist
    from resolv.models import BrandProfileRow
    from db.session import SessionLocal
    from controlplane.tenant_context import use_tenant

    with use_tenant(owner["tenant_id"]), SessionLocal() as db:
        db.merge(BrandProfileRow(tenant_id=owner["tenant_id"], website="https://old.example"))
        db.commit()
    assert {s["key"]: s["done"] for s in checklist(owner["tenant_id"])}["brand"] is False


def test_checklist_ticks_shopify_stripe_and_policies_when_they_exist(owner):
    from controlplane.connections import save_connection
    from controlplane.knowledge import store_pdf
    from controlplane.tenant_context import use_tenant
    from pathlib import Path
    from resolv.brand.profile import checklist

    pdf = sorted(Path("evaluation/knowledge/policies").glob("*.pdf"))[0]
    with use_tenant(owner["tenant_id"]):
        save_connection(owner["tenant_id"], "shopify", shop_domain="tick-test.myshopify.com", token="shpat_tick_0001")
        save_connection(owner["tenant_id"], "stripe", shop_domain="", token="sk_test_tick_0001")
        store_pdf(owner["tenant_id"], pdf.name, pdf.read_bytes())
    done = {s["key"]: s["done"] for s in checklist(owner["tenant_id"])}
    assert done["shopify"] and done["stripe"] and done["policies"]


def test_signed_out_html_pages_go_to_log_in_and_json_calls_get_401(client):
    page = client.get("/app/connections", follow_redirects=False)
    assert page.status_code == 303 and page.headers["location"] == "/login?next=%2Fapp%2Fconnections"
    assert client.get("/app/connections", headers={"accept": "application/json"}).status_code == 401
    assert client.post("/app/knowledge/sample", follow_redirects=False).status_code == 401


def test_a_legacy_page_opens_through_the_gate(signed_in):
    assert signed_in.get("/app/inbox", follow_redirects=False).status_code == 200


def test_a_legacy_owner_cookie_on_its_own_opens_nothing(client, owner):
    from identity.owner_session import issue_owner_token

    client.cookies.set("d2c_owner", issue_owner_token(owner["tenant_id"]))
    page = client.get("/app/inbox", follow_redirects=False)
    assert page.status_code == 303 and page.headers["location"].startswith("/login")


def test_the_browser_is_never_handed_a_legacy_owner_cookie(signed_in):
    for path in ("/app", "/app/inbox", "/app/knowledge", "/app/connections"):
        assert "d2c_owner" not in signed_in.get(path, follow_redirects=False).headers.get("set-cookie", "")


def test_one_owner_never_sees_another_brands_pages(client, owner):
    other = client.post("/signup", json={"email": f"x-{uuid.uuid4().hex[:8]}@brand.test",
                                         "password": "correct-horse-battery", "brand": "Other Brand Ltd"})
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE, owner["cookie"])
    assert "Other Brand Ltd" not in client.get("/app").text
    assert "Other Brand Ltd" not in client.get("/app/brand").text
    assert other.status_code == 201


def test_a_cross_site_post_is_refused(signed_in):
    response = signed_in.post("/app/brand", json={"name": "x"}, headers={"origin": "https://evil.example"})
    assert response.status_code == 403
    assert signed_in.post("/logout", headers={"origin": "https://evil.example"}).status_code == 403


def test_a_same_site_post_is_allowed(signed_in):
    response = signed_in.post("/app/brand", json={"name": "Same Site", "website": "s.example", "support_email": "care@s.example"},
                              headers={"origin": "http://testserver"})
    assert response.status_code == 200


def test_an_unknown_app_page_is_not_found_for_a_signed_in_owner(signed_in):
    assert signed_in.get("/app/does-not-exist", follow_redirects=False).status_code == 404
