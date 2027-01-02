"""The shopper's private photo upload, as the widget calls it: the session cookie and nothing else."""
import uuid

from fastapi.testclient import TestClient

from controlplane.keys import ensure_tenant, issue_key
from controlplane.tenant_context import use_tenant
from db.session import init_db
from gateway.main import app

PNG = b"\x89PNG\r\n\x1a\n" + b"synthetic"
WIDGET = {"X-Resolv-Widget": "1"}


def brand():
    init_db()
    tenant = "evidence_" + uuid.uuid4().hex[:10]
    with use_tenant(tenant):
        ensure_tenant(tenant, "Synthetic Evidence Brand")
        _, key = issue_key(tenant, role="supervisor", mode="test")
    return tenant, {"Authorization": "Bearer " + key}


def shopper(tenant):
    """A shopper with a session and one live conversation, without asking a model anything."""
    from controlplane.provenance import provenance_scope
    from db.models import CaseRow
    from db.session import SessionLocal
    client = TestClient(app)
    session = client.post(f"/w/{tenant}/session", json={"customer_ref": "ignored"})
    assert session.status_code == 200
    from identity.session import load_customer_session
    ref = load_customer_session(session.json()["session_id"]).customer_ref
    case = "case_" + uuid.uuid4().hex
    with use_tenant(tenant), provenance_scope("LIVE"), SessionLocal() as db:
        db.add(CaseRow(case_id=case, session_id=case, tenant_id=tenant, customer_id=ref))
        db.commit()
    return client, case


def send(client, case, data=PNG, name="photo.png"):
    return client.post(f"/v1/customer/cases/{case}/evidence", headers=WIDGET, files={"file": (name, data, "image/png")})


def test_only_the_shopper_who_owns_the_conversation_can_attach_and_only_the_brand_can_read():
    tenant, merchant = brand()
    other_tenant, other_merchant = brand()
    owner, case = shopper(tenant)
    stranger, _ = shopper(tenant)
    saved = send(owner, case)
    assert saved.status_code == 200 and saved.json() == {"id": saved.json()["id"], "case_id": case, "received": True}
    assert send(stranger, case).status_code == 404
    assert send(shopper(other_tenant)[0], case).status_code == 404
    assert send(TestClient(app), case).status_code == 401
    url = "/v1/customer/evidence/" + saved.json()["id"]
    read = TestClient(app).get(url, headers=merchant)
    assert read.status_code == 200 and read.content == PNG
    assert read.headers["content-disposition"].startswith("attachment") and read.headers["cache-control"] == "no-store"
    assert TestClient(app).get(url, headers=other_merchant).status_code == 404
    assert owner.get(url).status_code == 401


def test_the_server_rejects_other_files_large_files_and_a_sixth_photo():
    tenant, _ = brand()
    client, case = shopper(tenant)
    assert send(client, case, b"<script>", "photo.png").status_code == 400  # The name and type don't count.
    assert send(client, case, b"").status_code in {400, 422}
    assert send(client, case, PNG + b"x" * (5 * 1024 * 1024)).status_code == 400
    assert [send(client, case).status_code for _ in range(5)] == [200] * 5
    sixth = send(client, case)
    assert sixth.status_code == 400 and "five attachments" in sixth.json()["detail"]
