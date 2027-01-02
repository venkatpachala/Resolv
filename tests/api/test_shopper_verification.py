"""Order verification with a synthetic store and a synthetic inbox: no shop is called and no mail leaves."""
import re
from datetime import datetime
from types import SimpleNamespace

from sqlalchemy import select

from controlplane.tenant_context import use_tenant
from controlplane.vault import open_seal
from db.models import OutboxRow, TenantAccountRow
from db.session import SessionLocal
from tests.api.test_shopper_evidence import WIDGET, brand, shopper


def live_store(monkeypatch, tenant):
    """The gates a legacy live brand passes, with a store that knows one order."""
    from tools.registry import TOOL_REGISTRY
    monkeypatch.setenv("SMTP_HOST", "smtp.invalid")

    def order(args, context):
        found = args["order_id"] == "A-100"
        return SimpleNamespace(status="success" if found else "error",
                               data={"customer": {"email": "buyer@example.test"}} if found else None)

    monkeypatch.setattr(TOOL_REGISTRY, "get", lambda name: SimpleNamespace(execute=order))
    with use_tenant(tenant), SessionLocal() as db:
        row = db.get(TenantAccountRow, tenant)
        row.sandbox_passed_at = row.live_enabled_at = datetime.utcnow()
        db.commit()


def mail(tenant):
    with use_tenant(tenant), SessionLocal() as db:
        return [row.payload_json for row in db.execute(select(OutboxRow).where(OutboxRow.tenant_id == tenant)).scalars()]


def test_the_chat_offers_verification_only_where_the_server_would_accept_it(monkeypatch):
    tenant, _ = brand()
    client, _ = shopper(tenant)
    assert 'data-verify="on"' not in client.get(f"/w/{tenant}").text
    live_store(monkeypatch, tenant)
    assert 'data-verify="on"' in client.get(f"/w/{tenant}").text
    monkeypatch.setenv("APP_ENV", "production")
    assert 'data-verify="on"' not in client.get(f"/w/{tenant}").text


def test_a_code_reaches_only_the_order_email_and_verifies_once(monkeypatch):
    tenant, _ = brand()
    client, case = shopper(tenant)
    live_store(monkeypatch, tenant)

    unknown = client.post("/v1/customer/verification", headers=WIDGET, json={"case_id": case, "order_id": "B-2"})
    assert unknown.status_code == 200 and mail(tenant) == []
    sent = client.post("/v1/customer/verification", headers=WIDGET, json={"case_id": case, "order_id": "A-100"})
    assert sent.status_code == 200 and sent.json()["message"] == unknown.json()["message"]
    [message] = mail(tenant)
    assert message["to"] == "buyer@example.test"
    code = re.search(r"\d{6}", open_seal(message["sealed_text"])).group()

    path = "/v1/customer/verification/" + sent.json()["challenge_id"]
    wrong = "000000" if code != "000000" else "000001"
    assert client.post(path, headers=WIDGET, json={"code": wrong}).status_code == 400
    stranger, _ = shopper(tenant)
    assert stranger.post(path, headers=WIDGET, json={"code": code}).status_code == 400
    assert client.post(path, headers=WIDGET, json={"code": code}).json() == {"verified": True}
    assert client.post(path, headers=WIDGET, json={"code": code}).status_code == 400
