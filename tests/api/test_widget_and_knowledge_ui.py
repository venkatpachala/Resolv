"""What a brand owner sees on the Knowledge page, and what a shopper's widget can and cannot do.

Page and route behaviour only. No model calls, no API key.
"""
from __future__ import annotations

import os
import uuid

os.environ.setdefault("OPS_PASSWORD", "test-ops-password")
os.environ.setdefault("OPS_SESSION_SECRET", "test-ops-secret")

import pytest
from fastapi.testclient import TestClient

from db.session import init_db
from evaluation.knowledge.fixtures import text_pdf
from gateway.main import app
from tests.registration_helpers import complete_registration

client = TestClient(app)
init_db()


def owner():
    """A fresh signed-up brand: returns (cookies, tenant)."""
    c = TestClient(app)
    email = f"kn-{uuid.uuid4().hex[:8]}@brand.test"
    created = c.post("/signup", data={"email": email, "password": "correct-horse"}, follow_redirects=False)
    assert created.status_code == 303
    return c


def upload(c, name, data, content_type="application/pdf"):
    return c.post("/app/knowledge/upload", files={"file": (name, data, content_type)})


# ---- knowledge page ----------------------------------------------------------------------

def test_signed_out_visitors_cannot_open_or_use_the_knowledge_page():
    anon = TestClient(app)
    assert anon.get("/app/knowledge", follow_redirects=False).status_code in (303, 401)
    assert anon.post("/app/knowledge/upload", files={"file": ("a.pdf", text_pdf("x"), "application/pdf")},
                     follow_redirects=False).status_code in (303, 401)


def test_a_filename_with_html_is_escaped_on_the_page():
    c = owner()
    upload(c, '<script>alert(1)</script>.pdf', text_pdf("1. Returns accepted within seven days."))
    html = c.get("/app/knowledge").text
    assert "<script>alert(1)</script>" not in html


# ---- customer widget ---------------------------------------------------------------------

def test_widget_script_is_javascript_and_takes_the_tenant_from_its_own_url_encoded():
    response = client.get("/widget.js?tenant=acme-store")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/javascript")
    body = response.text
    assert 'searchParams.get("tenant")' in body      # the brand comes from the script tag's URL
    assert "encodeURIComponent(tenant)" in body       # and is encoded before it reaches the iframe path
    assert '"/w/"' in body


def test_widget_script_does_not_echo_a_hostile_tenant_value_into_the_script():
    response = client.get("/widget.js", params={"tenant": 'x";alert(1);//'})
    assert response.status_code == 200
    assert 'alert(1)' not in response.text


@pytest.mark.xfail(strict=True, reason="widget.js has no __TENANT__ placeholder, so the server-side tenant clean-up in widget.py is dead code")
def test_widget_script_server_side_tenant_binding_is_live():
    assert "__TENANT__" in open("gateway/static/widget.js", encoding="utf-8").read()


def test_widget_page_loads_for_any_tenant_name_without_leaking_server_data():
    page = client.get("/w/some-brand")
    assert page.status_code == 200
    assert "some-brand" in page.text
    for secret in ("OPS_SESSION_SECRET", "OPENAI_API_KEY", "sk-"):
        assert secret not in page.text


def test_widget_session_for_an_unknown_brand_is_404():
    response = client.post("/w/no-such-brand-" + uuid.uuid4().hex[:6] + "/session", json={"customer_ref": "visitor"})
    assert response.status_code == 404


def _verified_owner():
    c = TestClient(app, base_url="https://testserver", headers={"Origin": "https://testserver"})
    email = f"kn-{uuid.uuid4().hex[:8]}@brand.test"
    verified = complete_registration(c, email, "correct-horse", form=True)
    assert verified.status_code == 303, verified.text
    return c


def test_widget_session_cannot_be_pointed_at_another_brand_by_the_body():
    c = _verified_owner()
    mine = c.get("/app/install").text
    brand = next(w for w in mine.replace('"', " ").replace("=", " ").split() if w.startswith("kn") and len(w) > 10)
    response = client.post(f"/w/{brand}/session", json={"tenant_id": "someoneelse", "customer_ref": "visitor"})
    assert response.status_code == 400
    assert "tenant" in response.text.lower()
