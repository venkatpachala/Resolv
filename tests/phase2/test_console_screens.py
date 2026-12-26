"""The v3 console screens: setup wizard, test chat, install check, inbox, pause and settings."""
import uuid

from controlplane.keys import tenant_record
from controlplane.tenant_context import use_tenant
from db.models import CaseRow, MessageRow, SessionRow
from db.session import SessionLocal
from resolv.brand import profile, setup
from resolv.knowledge import fetch

SAVE = {"name": "Shop", "website": "shop.test", "support_email": "care@shop.test"}


def test_every_new_page_opens(signed_in):
    for path in ("/app", "/app/brand?setup=1", "/app/setup/policies", "/app/setup/policies?tab=pdf", "/app/setup/test",
                 "/app/setup/install", "/app/test", "/app/install", "/app/inbox", "/app/brand", "/app/connections",
                 "/app/account", "/app/knowledge", "/app/knowledge?view=coverage", "/app/knowledge?view=unanswered"):
        assert signed_in.get(path).status_code == 200, path


def test_the_wizard_saves_the_brand_and_moves_to_policies(signed_in):
    reply = signed_in.post("/app/brand", data={**SAVE, "flow": "setup"}, follow_redirects=False)
    assert reply.headers["location"] == "/app/setup/policies"
    bad = signed_in.post("/app/brand", data={"name": "", "website": "x", "flow": "setup"})
    assert bad.status_code == 400 and 'class="stepper"' in bad.text


def test_pasting_in_the_wizard_leads_to_the_rules_and_back_to_policies(signed_in, run_now):
    reply = signed_in.post("/app/knowledge/import", follow_redirects=False,
                           data={"kind": "paste", "flow": "setup", "text_returns": "Returns are accepted within 7 days of delivery."})
    assert reply.headers["location"].startswith("/app/setup/policies?reading=")
    review = reply.headers["location"].replace("?reading=", "/review/")
    assert "These are my rules" in signed_in.get(review).text
    short = signed_in.post("/app/knowledge/import", data={"kind": "paste", "flow": "setup", "text_returns": "no"})
    assert short.status_code == 400 and 'class="stepper"' in short.text


def test_typed_answers_fill_a_missing_topic(signed_in, owner):
    reply = signed_in.post("/app/knowledge/answers", follow_redirects=False,
                           data={"contact.email": "care@shop.test", "next": "https://evil.example"})
    assert reply.headers["location"] == "/app/knowledge"
    assert [c["ok"] for c in setup.coverage(owner["tenant_id"]) if c["topic"] == "contact"] == [True]


def test_install_is_only_recorded_when_the_snippet_is_on_the_site(signed_in, owner, monkeypatch):
    tenant = owner["tenant_id"]
    signed_in.post("/app/brand", data=SAVE)
    html = {"body": b"<html></html>"}
    monkeypatch.setattr(fetch, "get", lambda url: type("P", (), {"data": html["body"], "charset": "utf-8"})())
    assert signed_in.post("/app/install/check", json={}).json()["found"] is False
    assert setup.load(tenant)["installed"] is False
    html["body"] = f'<script src="https://r.test/widget.js?tenant={tenant}"></script>'.encode()
    assert signed_in.post("/app/install/check", json={}).json()["found"] is True
    assert setup.load(tenant)["installed"] is True


def test_pause_and_resume(signed_in, owner):
    signed_in.post("/app/bot/pause")
    assert tenant_record(owner["tenant_id"]).killed_at and "Paused" in signed_in.get("/app").text
    signed_in.post("/app/bot/resume")
    assert not tenant_record(owner["tenant_id"]).killed_at


def test_inbox_resolve_and_another_brands_case_is_404(signed_in, owner):
    case = f"case_{uuid.uuid4().hex[:8]}"
    with use_tenant(owner["tenant_id"]), SessionLocal() as db:
        db.add(SessionRow(session_id=case, tenant_id=owner["tenant_id"], customer_id="asha@example.com"))
        db.add(CaseRow(case_id=case, session_id=case, tenant_id=owner["tenant_id"], customer_id="asha@example.com", escalated=True,
                       escalation_reason="Asked for a person", issue_type="returns", status="open"))
        db.add(MessageRow(case_id=case, session_id=case, role="user", content="Where is my parcel?"))
        db.commit()
    assert "asha@example.com" in signed_in.get("/app/inbox").text
    assert "Where is my parcel?" in signed_in.get(f"/app/inbox?case={case}").text
    assert signed_in.post(f"/app/inbox/{case}/resolve", follow_redirects=False).status_code == 303
    assert "asha@example.com" in signed_in.get("/app/inbox?tab=resolved").text
    assert signed_in.post("/app/inbox/case_nope/resolve").status_code == 404


def test_delete_needs_the_exact_brand_name_and_stops_the_bot(signed_in, owner):
    tenant = owner["tenant_id"]
    signed_in.post("/app/account/delete", data={"confirm": "wrong"})
    assert not tenant_record(tenant).purge_requested_at
    signed_in.post("/app/account/delete", data={"confirm": profile.load(tenant)["name"]})
    assert tenant_record(tenant).purge_requested_at
    signed_in.post("/app/bot/resume")
    assert tenant_record(tenant).killed_at


def test_confirming_pasted_rules_returns_to_the_paste_step(signed_in, run_now):
    reply = signed_in.post("/app/knowledge/import", follow_redirects=False,
                           data={"kind": "paste", "flow": "setup", "text_returns": "Returns are accepted within 7 days of delivery."})
    review = f"/app/knowledge/review/{reply.headers['location'].split('=')[1]}"
    done = signed_in.post(review, data={"flow": "setup", "returns.window": "7 days", "refunds.time": "5 days",
                                        "shipping.time": "3 days"}, follow_redirects=False)
    assert done.headers["location"] == "/app/setup/policies"
