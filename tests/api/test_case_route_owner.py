"""The inbox reads workflow status from GET /v1/cases/{id} with the owner's own session."""
from __future__ import annotations

import os
import uuid

os.environ.setdefault("OPS_PASSWORD", "test-ops-password")
os.environ.setdefault("OPS_SESSION_SECRET", "test-ops-secret")

from fastapi.testclient import TestClient
from tests.registration_helpers import complete_registration

from controlplane.tenant_context import use_tenant
from db.models import CaseRow, HumanTaskRow, OwnerAccountRow, SessionRow, WorkflowRunRow
from db.session import SessionLocal, init_db
from gateway.main import app


def _owner():
    client = TestClient(app, follow_redirects=False)
    email = f"route-{uuid.uuid4().hex[:8]}@example.test"
    assert complete_registration(client, email, "correct-horse", form=True).status_code == 303
    with SessionLocal() as db:
        return client, db.query(OwnerAccountRow).filter(OwnerAccountRow.email == email).one().tenant_id


def test_owner_session_reads_its_own_case_workflow_and_no_one_elses():
    init_db()
    client, tenant = _owner()
    other, _ = _owner()
    session_id, case_id, run_id = uuid.uuid4().hex, uuid.uuid4().hex, uuid.uuid4().hex
    with use_tenant(tenant), SessionLocal() as db:
        db.add(SessionRow(session_id=session_id, tenant_id=tenant, customer_id="shopper"))
        db.flush()
        db.add(CaseRow(case_id=case_id, session_id=session_id, tenant_id=tenant, customer_id="shopper"))
        db.flush()
        db.add(WorkflowRunRow(id=run_id, tenant_id=tenant, case_id=case_id, workflow_name="refund",
                              status="waiting_approval"))
        db.flush()
        db.add(HumanTaskRow(id=uuid.uuid4().hex, tenant_id=tenant, case_id=case_id, workflow_run_id=run_id,
                            task_type="refund_approval", status="pending", payload_json={"amount": 500, "order_id": "A-1"}))
        db.commit()

    found = client.get(f"/v1/cases/{case_id}")
    assert found.status_code == 200
    body = found.json()
    assert body["workflow_status"] == "waiting_approval"
    assert [(t["type"], t["amount"], t["order_id"]) for t in body["pending_tasks"]] == [("refund_approval", 500, "A-1")]
    assert other.get(f"/v1/cases/{case_id}").status_code == 404
    assert TestClient(app).get(f"/v1/cases/{case_id}").status_code in (400, 401)
