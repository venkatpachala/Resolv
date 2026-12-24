"""B1 brand details: name, website and logo, saved for the signed-in owner's brand only."""
from __future__ import annotations

import uuid

import pytest


def _tenant_name(tenant_id):
    from db.models import TenantAccountRow
    from db.session import SessionLocal

    with SessionLocal() as db:
        return db.get(TenantAccountRow, tenant_id).name


def test_brand_details_are_saved_and_shown_again(signed_in, owner):
    response = signed_in.post("/app/brand", json={"name": "Acme Organics", "website": "https://acme.example",
                                                  "logo_url": "https://acme.example/logo.png"})
    assert response.status_code == 200
    assert _tenant_name(owner["tenant_id"]) == "Acme Organics"
    page = signed_in.get("/app/brand")
    assert "https://acme.example/logo.png" in page.text and "Acme Organics" in page.text


def test_the_form_post_goes_back_home_with_a_notice(signed_in):
    response = signed_in.post("/app/brand", data={"name": "Form Co", "website": "https://form.example"},
                              follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/app?notice=brand-saved"


@pytest.mark.parametrize("field,value", [("website", "acme.example"), ("website", "http://acme.example"),
                                         ("logo_url", "javascript:alert(1)"), ("name", ""), ("name", "x" * 129)])
def test_bad_brand_details_are_refused_with_the_field_named(signed_in, field, value):
    body = {"name": "Acme", "website": "https://acme.example", "logo_url": "https://acme.example/logo.png"}
    body[field] = value
    response = signed_in.post("/app/brand", json=body)
    assert response.status_code == 400
    assert field in response.json()["fields"]


def test_the_session_decides_the_brand_not_the_request_body(signed_in, owner):
    from identity.accounts import signup

    other = signup(f"victim-{uuid.uuid4().hex[:8]}@brand.test", "correct-horse-battery", brand_name="Victim")["tenant_id"]
    signed_in.post("/app/brand", json={"tenant_id": other, "name": "Hijacked", "website": "https://x.example"})
    assert _tenant_name(other) == "Victim"
    assert _tenant_name(owner["tenant_id"]) == "Hijacked"  # the save landed on the owner's own brand


def test_brand_details_need_a_signed_in_owner(client):
    response = client.post("/app/brand", json={"name": "Nobody"}, follow_redirects=False)
    assert response.status_code == 401
