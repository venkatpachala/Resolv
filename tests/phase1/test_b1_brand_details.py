"""B1 brand details: name, website and logo, saved for the signed-in owner's brand only."""
from __future__ import annotations

import pytest

not_built = pytest.mark.xfail(strict=True, reason="Phase 1: not built yet. When this passes, delete the marker.")


def _tenant_name(tenant_id):
    from db.models import TenantAccountRow
    from db.session import SessionLocal

    with SessionLocal() as db:
        return db.get(TenantAccountRow, tenant_id).name


@not_built
def test_brand_details_are_saved(client, owner):
    response = client.post("/app/brand", cookies={"d2c_owner": owner["cookie"]},
                           json={"name": "Acme Organics", "website": "https://acme.example",
                                 "logo_url": "https://acme.example/logo.png"})
    assert response.status_code == 200
    assert _tenant_name(owner["tenant_id"]) == "Acme Organics"


@not_built
@pytest.mark.parametrize("field,value", [("website", "acme.example"), ("website", "http://acme.example"),
                                         ("logo_url", "javascript:alert(1)"), ("name", "")])
def test_bad_brand_details_are_refused_with_the_field_named(client, owner, field, value):
    body = {"name": "Acme", "website": "https://acme.example", "logo_url": "https://acme.example/logo.png"}
    body[field] = value
    response = client.post("/app/brand", cookies={"d2c_owner": owner["cookie"]}, json=body)
    assert response.status_code == 400
    assert field in response.json()["fields"]


@not_built
def test_the_cookie_decides_the_brand_not_the_request_body(client, owner):
    from identity.accounts import signup

    import uuid

    other = signup(f"victim-{uuid.uuid4().hex[:8]}@brand.test", "correct-horse-battery", brand_name="Victim")["tenant_id"]
    client.post("/app/brand", cookies={"d2c_owner": owner["cookie"]},
                json={"tenant_id": other, "name": "Hijacked", "website": "https://x.example", "logo_url": ""})
    assert _tenant_name(other) == "Victim"
    assert _tenant_name(owner["tenant_id"]) == "Hijacked"  # the save landed on the owner's own brand


def test_brand_details_need_a_signed_in_owner(client):
    response = client.post("/app/brand", json={"name": "Nobody"}, follow_redirects=False)
    assert response.status_code in (303, 401, 404)
