"""Owner settings boundaries and canonical V3 onboarding persistence."""
from datetime import datetime, timedelta
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select

from db.session import init_db, SessionLocal
from db.models import OwnerAccountRow, SecuritySessionRow, PlatformTenantRow
from gateway.main import app
from identity.accounts import signup
from identity.security_sessions import digest
from controlplane.keys import issue_key

PROFILE = {"brand_name": "Synthetic brand", "website_url": "brand.example.test",
           "support_email": "care@example.test", "timezone": "Asia/Kolkata", "tone": "Friendly"}


def owner():
    init_db()
    email = uuid4().hex + "@example.test"
    record = signup(email, "synthetic-password")
    client = TestClient(app, follow_redirects=False)
    assert client.post("/login", json={"email": email, "password": "synthetic-password"}).status_code == 200
    return client, record["tenant_id"]


def test_owner_session_settings_and_credential_boundaries():
    client, tenant = owner()
    assert client.get("/v1/auth/session").status_code == 200
    assert client.get("/v1/desk/settings").status_code == 200
    assert TestClient(app).get("/v1/desk/settings").status_code == 401
    _, staff = issue_key(tenant, role="supervisor", mode="test")
    _, widget = issue_key(tenant, role="widget", mode="test")
    visitor = TestClient(app)
    assert visitor.get("/v1/desk/settings", headers={"Authorization": "Bearer " + staff}).status_code == 200
    assert visitor.get("/v1/desk/settings", headers={"Authorization": "Bearer " + widget}).status_code == 403
    token = client.cookies["d2c_owner"]
    with SessionLocal() as db:
        db.get(SecuritySessionRow, digest(token)).expires_at = datetime.utcnow() - timedelta(seconds=1)
        db.commit()
    assert client.get("/v1/auth/session").status_code == client.get("/v1/desk/settings").status_code == 401


def test_profile_partial_update_stale_form_and_public_projection():
    client, tenant = owner()
    initial = client.get("/v1/desk/settings").json()
    assert client.put("/v1/desk/settings", json={**PROFILE, "expected_revision": initial["revision"]}).status_code == 200
    saved = client.get("/v1/desk/settings").json()
    assert saved["website_url"] == "https://brand.example.test"
    assert client.get("/v1/desk/setup").json()["profile_saved"]
    assert client.put("/v1/desk/settings", json={"widget_accent_colour": "#123ABC", "expected_revision": saved["revision"]}).status_code == 200
    updated = client.get("/v1/desk/settings").json()
    assert updated["support_email"] == saved["support_email"] and updated["tone"] == saved["tone"]
    assert client.put("/v1/desk/settings", json={"brand_name": "Stale", "expected_revision": saved["revision"]}).status_code == 409
    public = TestClient(app).get(f"/w/{tenant}/config").json()
    assert public["accent_colour"] == "#123ABC" and "revision" not in public
    second, _ = owner()
    assert second.get("/v1/desk/settings").json()["brand_name"] != "Synthetic brand"
    assert second.put("/v1/desk/settings", json={"tenant_id": tenant, "widget_position": "bottom_left"}).status_code == 422
    assert client.post("/v1/desk/activation", json={"enabled": True}).status_code == 409


def test_v3_brand_form_commits_only_valid_revision():
    client, tenant = owner()
    assert client.get("/app").headers["location"] == "/app/brand?setup=1"
    page = client.get("/app/brand?setup=1")
    assert page.status_code == 200 and "Tell us about your brand" in page.text
    assert 'name="expected_revision"' in page.text and 'name="_csrf"' in page.text
    revision = client.get("/v1/desk/settings").json()["revision"]
    data = {**PROFILE, "expected_revision": str(revision), "flow": "setup", "intent": "save_exit",
            "_csrf": client.cookies["d2c_csrf"]}
    assert client.post("/app/brand", data=data).headers["location"] == "/app/home"
    assert client.get("/app/home").status_code == 200
    assert client.get("/app").headers["location"] == "/app/setup/policies"
    assert client.post("/app/brand", data=data).status_code == 409
    assert client.get("/v1/desk/settings").json()["brand_name"] == PROFILE["brand_name"]


def test_brand_form_origin_proof_and_transaction_failure(monkeypatch):
    from controlplane import profile

    client, _ = owner()
    monkeypatch.setenv("TRUSTED_BROWSER_ORIGINS", "http://testserver")
    previous = client.get("/v1/desk/settings").json()
    values = {**PROFILE, "expected_revision": str(previous["revision"]), "flow": "setup"}
    origin = {"Origin": "http://testserver"}
    assert client.post("/app/brand", data=values, headers=origin).status_code == 403
    assert client.put("/v1/desk/settings", json=PROFILE, headers=origin).status_code == 403
    valid_form = {**values, "_csrf": client.cookies["d2c_csrf"]}
    assert client.post("/app/brand", data=valid_form, headers={"Origin": "https://foreign.test"}).status_code == 403
    stage = profile.save_settings

    def interrupted(db, *args, **kwargs):
        stage(db, *args, **kwargs)
        db.flush()
        raise HTTPException(503, "Synthetic save interruption")

    monkeypatch.setattr(profile, "save_settings", interrupted)
    failed = client.post("/app/brand", data=valid_form, headers=origin)
    assert failed.status_code == 503 and "Synthetic save interruption" in failed.text
    assert "resolv_profile_saved" not in failed.cookies
    assert client.get("/v1/desk/settings").json() == previous


def test_brand_form_rejects_missing_non_ascii_and_duplicate_revision(monkeypatch):
    client, _ = owner()
    monkeypatch.setenv("TRUSTED_BROWSER_ORIGINS", "http://testserver")
    from urllib.parse import urlencode
    before = client.get("/v1/desk/settings").json()
    values = [*PROFILE.items(), ("_csrf", client.cookies["d2c_csrf"])]
    headers = {"Origin": "http://testserver", "Content-Type": "application/x-www-form-urlencoded"}
    for revisions in ([], ["²"], ["garbage"], ["0", "0"]):
        response = client.post("/app/brand", content=urlencode(values + [
            ("expected_revision", value) for value in revisions
        ]), headers=headers)
        assert response.status_code == 409
        assert "Reload this page before saving." in response.text
        assert client.get("/v1/desk/settings").json() == before


def test_onboarding_openapi_preserves_native_form_and_owner_boundaries():
    schema = app.openapi()["paths"]
    assert "303" in schema["/app"]["get"]["responses"]
    form = schema["/app/brand"]["post"]
    assert form["security"] == [{"OwnerCookie": []}]
    assert {"303", "403", "409", "415", "422"} <= form["responses"].keys()
    body = form["requestBody"]["content"]["application/x-www-form-urlencoded"]["schema"]
    assert set(body["required"]) == {"_csrf", "expected_revision"}
    assert "auto_refund_max" not in body["properties"]
    assert schema["/v1/desk/settings"]["put"]["security"] == [{"OwnerCookie": []}, {"TenantBearer": []}]
