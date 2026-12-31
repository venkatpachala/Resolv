"""B1 brand details (productdesign.md 8.4 step 1): name, website, support email and hours, logo
upload, brand colour. Saved for the signed-in owner's brand only."""
from __future__ import annotations

import uuid

import pytest

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
GOOD = {"name": "Acme Organics", "website": "acme.example", "support_email": "care@acme.example",
        "support_hours": "Mon–Sat, 10:00–19:00", "colour": "DCF58F"}


def _tenant_name(tenant_id):
    from db.models import TenantAccountRow
    from db.session import SessionLocal

    with SessionLocal() as db:
        return db.get(TenantAccountRow, tenant_id).name


def _save(client, data=None, logo=None, **over):
    form = {**GOOD, **(data or {}), **over}
    files = {"logo": logo} if logo else None
    return client.post("/app/brand", data=form, files=files, follow_redirects=False)


@pytest.mark.parametrize("field,value", [
    ("name", ""), ("name", "x" * 129),
    ("website", ""), ("website", "juniper co"), ("website", "javascript:alert(1)"), ("website", "localhost"),
    ("support_email", ""), ("support_email", "not-an-email"),
    ("support_hours", "x" * 81),
    ("colour", "red"), ("colour", "#12345"),
])
def test_bad_brand_details_are_refused_with_the_field_named(signed_in, field, value):
    response = signed_in.post("/app/brand", json={**GOOD, field: value})
    assert response.status_code == 400
    assert field in response.json()["fields"]


def test_support_hours_are_optional_and_colour_defaults_to_ink(signed_in):
    response = signed_in.post("/app/brand", json={**GOOD, "support_hours": "", "colour": ""})
    assert response.status_code == 200 and response.json()["brand"]["colour"] == "#0F0F0F"


def test_an_svg_logo_is_served_so_it_can_never_run_script(signed_in, owner):
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>'
    assert _save(signed_in, logo=("logo.svg", svg, "image/svg+xml")).status_code == 303
    served = signed_in.get(f"/brand/{owner['tenant_id']}/logo")
    assert served.headers["content-type"].startswith("image/svg+xml")
    assert "sandbox" in served.headers["content-security-policy"]


def test_the_logo_can_be_removed(signed_in, owner):
    _save(signed_in, logo=("logo.png", PNG, "image/png"))
    assert _save(signed_in, remove_logo="1").status_code == 303
    assert signed_in.get(f"/brand/{owner['tenant_id']}/logo").status_code == 404


def test_saving_without_a_new_file_keeps_the_logo(signed_in, owner):
    _save(signed_in, logo=("logo.png", PNG, "image/png"))
    _save(signed_in, name="Renamed Co")
    assert signed_in.get(f"/brand/{owner['tenant_id']}/logo").status_code == 200


def test_the_session_decides_the_brand_not_the_request_body(signed_in, owner):
    from identity.accounts import signup

    other = signup(f"victim-{uuid.uuid4().hex[:8]}@brand.test", "correct-horse-battery", brand_name="Victim")["tenant_id"]
    signed_in.post("/app/brand", json={**GOOD, "tenant_id": other, "name": "Hijacked"})
    assert _tenant_name(other) == "Victim"
    assert _tenant_name(owner["tenant_id"]) == "Hijacked"  # the save landed on the owner's own brand


def test_brand_details_need_a_signed_in_owner(client):
    response = client.post("/app/brand", json={"name": "Nobody"}, follow_redirects=False)
    assert response.status_code == 401


def test_an_unknown_brand_has_no_logo(client):
    assert client.get("/brand/no-such-brand/logo").status_code == 404
