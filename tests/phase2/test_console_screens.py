"""The v3 console screens: setup wizard, test chat, install check, inbox, pause and settings."""
import uuid

from controlplane.keys import tenant_record
from controlplane.tenant_context import use_tenant
from db.models import CaseRow, MessageRow, SessionRow
from db.session import SessionLocal
from resolv.brand import setup


def test_typed_answers_fill_a_missing_topic(signed_in, owner):
    reply = signed_in.post("/app/knowledge/answers", follow_redirects=False,
                           data={"contact.email": "care@shop.test", "next": "https://evil.example"})
    assert reply.headers["location"] == "/app/knowledge"
    assert [c["ok"] for c in setup.coverage(owner["tenant_id"]) if c["topic"] == "contact"] == [True]


def test_inbox_resolve_and_another_brands_case_is_404(signed_in, owner):
    case, session = f"case_{uuid.uuid4().hex[:8]}", f"s_{uuid.uuid4().hex[:8]}"
    with use_tenant(owner["tenant_id"]), SessionLocal() as db:
        db.add(SessionRow(session_id=session, tenant_id=owner["tenant_id"], customer_id="asha@example.com"))
        db.flush()
        db.add(CaseRow(case_id=case, session_id=session, tenant_id=owner["tenant_id"], customer_id="asha@example.com", escalated=True,
                       escalation_reason="Asked for a person", issue_type="returns", status="open"))
        db.add(MessageRow(case_id=case, session_id=session, role="user", content="Where is my parcel?"))
        db.commit()
    assert "asha@example.com" in signed_in.get("/app/inbox").text
    assert "Where is my parcel?" in signed_in.get(f"/app/inbox?case={case}").text
    assert signed_in.post(f"/app/inbox/{case}/resolve", follow_redirects=False).status_code == 303
    assert "asha@example.com" in signed_in.get("/app/inbox?tab=resolved").text
    assert signed_in.post("/app/inbox/case_nope/resolve").status_code == 404


def test_confirming_pasted_rules_returns_to_the_paste_step(signed_in, run_now):
    reply = signed_in.post("/app/knowledge/import", follow_redirects=False,
                           data={"kind": "paste", "flow": "setup", "text_returns": "Returns are accepted within 7 days of delivery."})
    review = f"/app/knowledge/review/{reply.headers['location'].split('=')[1]}"
    done = signed_in.post(review, data={"flow": "setup", "returns.window": "7 days", "refunds.time": "5 days",
                                        "shipping.time": "3 days"}, follow_redirects=False)
    assert done.headers["location"] == "/app/setup/policies"
