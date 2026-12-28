"""V3 additive capabilities using existing authenticated services."""
import uuid
from datetime import datetime
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select, func
from gateway.contracts import (TestMessage, TextPolicy, ActivationInput, SessionResult,
    KnowledgeDocument, ActivationResult, OrderCheckResult, OrderCheckList,
    KnowledgeCapabilities, TestTurnResult, EvidenceList, DashboardResult, SetupProgressInput, SetupResult)
from gateway.routers.desk import staff
from db.session import SessionLocal
from db.models import (CustomerSessionRow, CaseRow, InteractionRow, DailyUsageRow,
    IntakeRequestRow, OperatorCaseRow)
from controlplane.profile import lock_config, setup
from controlplane.provenance import test_conversation
from identity.session import create_customer_session, load_customer_session

router = APIRouter(tags=["release-contracts"])


@router.post("/v1/desk/test/sessions", response_model=SessionResult)
def start_test(request: Request):
    principal = staff(request)
    with test_conversation():
        session = create_customer_session(principal.tenant_id, "test_" + uuid.uuid4().hex)
    return {"session_id": session.id, "tenant_id": session.tenant_id,
            "expires_at": session.expires_at.isoformat() + "Z"}


def owned_test(request, session_id):
    principal = staff(request)
    session = load_customer_session(session_id)
    if session is None or session.tenant_id != principal.tenant_id or session.provenance != "TEST":
        raise HTTPException(404, "test session not found")
    return principal, session


@router.post("/v1/desk/test/sessions/{session_id}/messages", response_model=TestTurnResult)
async def test_message(session_id: str, body: TestMessage, request: Request):
    principal, session = owned_test(request, session_id)
    from controlplane.turns import run_product_chat
    return await run_product_chat(request, tenant_id=principal.tenant_id,
        customer_ref=session.customer_ref, message=body.message,
        session_cookie=session.id, force_mock=True, test_mode=True)


@router.get("/v1/desk/test/sessions/{session_id}/evidence", response_model=EvidenceList)
def test_evidence(session_id: str, request: Request):
    principal, session = owned_test(request, session_id)
    from controlplane.inbox import evidence_for_case
    with SessionLocal() as db:
        cases = db.execute(select(CaseRow).where(CaseRow.tenant_id == principal.tenant_id,
            CaseRow.customer_id == session.customer_ref, CaseRow.provenance == "TEST")).scalars().all()
        return {"items": [item for case in cases for item in evidence_for_case(db, case)]}


@router.post("/v1/desk/test/sessions/{session_id}/reset", response_model=SessionResult)
def reset_test(session_id: str, request: Request):
    principal, session = owned_test(request, session_id)
    # Expire only this exact test capability. Historical test evidence is retained.
    with SessionLocal() as db:
        row = db.get(CustomerSessionRow, session.id)
        row.expires_at = datetime.utcnow()
        db.commit()
    return start_test(request)


@router.get("/v1/desk/dashboard", response_model=DashboardResult)
def dashboard(request: Request):
    principal = staff(request)
    with SessionLocal() as db:
        return dashboard_view(db, principal.tenant_id)


def dashboard_view(db, tenant):
    from controlplane.quota import daily_request_cap, _day
    cases = db.execute(select(CaseRow).where(CaseRow.tenant_id == tenant, CaseRow.provenance == "LIVE")).scalars().all()
    operators = {r.id: r for r in db.execute(select(OperatorCaseRow).where(OperatorCaseRow.tenant_id == tenant)).scalars()}
    resolved = sum(c.status == "resolved" or bool(operators.get(c.case_id) and operators[c.case_id].resolved) for c in cases)
    handoff = sum(c.escalated or bool(operators.get(c.case_id) and operators[c.case_id].human_owned) for c in cases)
    usage = db.execute(select(DailyUsageRow.requests).where(DailyUsageRow.tenant_id == tenant, DailyUsageRow.day == _day())).scalar_one_or_none() or 0
    limit = daily_request_cap()
    percentage = usage * 100 / limit
    return {"total_live_conversations": len(cases), "resolved_conversations": resolved,
        "human_handoff_conversations": handoff,
        "bot_handled_conversations": sum(not c.escalated and not (operators.get(c.case_id) and operators[c.case_id].human_owned) for c in cases),
        "needs_you": sum((c.escalated or bool(operators.get(c.case_id) and operators[c.case_id].human_owned)) and c.status != "resolved" and not (operators.get(c.case_id) and operators[c.case_id].resolved) for c in cases),
        "daily_usage": usage, "daily_limit": limit, "remaining": max(0, limit-usage),
        "percentage_consumed": percentage, "warning_state": "limit_reached" if percentage >= 100 else "warning" if percentage >= 80 else "normal",
        "usage_basis": "existing_daily_request_counter", "historical_usage_provenance": "unverified",
        "legacy_conversations_excluded": db.scalar(select(func.count()).select_from(CaseRow).where(CaseRow.tenant_id == tenant, CaseRow.provenance == "LEGACY")),
        "test_interactions": db.scalar(select(func.count()).select_from(InteractionRow).where(InteractionRow.tenant_id == tenant, InteractionRow.provenance == "TEST")),
        "setup": setup(db, tenant).model_dump(), "policy_coverage": {"status": "not_evaluated"}}

@router.post("/v1/knowledge/text", response_model=KnowledgeDocument)
def text_policy(body: TextPolicy, request: Request):
    principal = staff(request)
    from controlplane.knowledge import store_text
    try:
        return store_text(principal.tenant_id, body.title, body.category, body.text)
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@router.get("/v1/knowledge/capabilities", response_model=KnowledgeCapabilities)
def knowledge_capabilities(request: Request):
    staff(request)
    return {"pdf": True, "text": True, "store_import": False, "versions": True,
        "restore": True, "coverage": "not_evaluated", "replacement": "available"}


@router.post("/v1/desk/activation", response_model=ActivationResult)
def activation(body: ActivationInput, request: Request):
    principal = staff(request)
    with SessionLocal() as db:
        _, row = lock_config(db, principal.tenant_id)
        state = setup(db, principal.tenant_id)
        if body.enabled and not state.completed:
            raise HTTPException(409, "complete profile, knowledge, merchant Test acceptance and install or skip prerequisites")
        if row is None:
            raise HTTPException(409, "save a brand profile first")
        config = dict(row.config_json or {})
        config["policy_assistant_active"] = body.enabled
        row.config_json = config
        db.commit()
        return {"policy_assistant_active": body.enabled, "order_checks_enabled": False, "financial_actions_enabled": False}


@router.post("/v1/desk/order-check-requests", response_model=OrderCheckResult)
def request_order_checks(request: Request):
    principal = staff(request)
    from sqlalchemy.exc import IntegrityError
    import hashlib
    with SessionLocal() as db:
        pending = db.execute(select(IntakeRequestRow).where(IntakeRequestRow.tenant_id == principal.tenant_id,
            IntakeRequestRow.kind == "order_checks_pending")).scalars().first()
        if pending is None:
            pending = IntakeRequestRow(id=hashlib.sha256(("order-checks:" + principal.tenant_id).encode()).hexdigest(), tenant_id=principal.tenant_id, kind="order_checks_pending",
                note="Merchant requests read-only order checks; provider qualification and ops approval required")
            db.add(pending)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                pending = db.get(IntakeRequestRow, hashlib.sha256(("order-checks:" + principal.tenant_id).encode()).hexdigest())
                if pending is None or pending.tenant_id != principal.tenant_id:
                    raise HTTPException(409, "order-check request conflict")
        return {"id": pending.id, "status": pending.kind.removeprefix("order_checks_").upper(), "enabled": False,
            "blockers": ["PROVIDER_QUALIFICATION_REQUIRED", "OPS_APPROVAL_UNAVAILABLE"]}


@router.get("/v1/desk/order-check-requests", response_model=OrderCheckList)
def order_check_status(request: Request):
    principal = staff(request)
    with SessionLocal() as db:
        rows = db.execute(select(IntakeRequestRow).where(IntakeRequestRow.tenant_id == principal.tenant_id,
            IntakeRequestRow.kind.in_(["order_checks_pending", "order_checks_approved", "order_checks_declined", "order_checks_cancelled"])).order_by(IntakeRequestRow.created_at.desc())).scalars().all()
        return {"items": [{"id": r.id, "status": r.kind.removeprefix("order_checks_").upper(), "enabled": False} for r in rows]}


@router.put('/v1/desk/setup', response_model=SetupResult)
def save_setup(body: SetupProgressInput, request: Request):
    principal = staff(request)
    with SessionLocal() as db:
        _, row = lock_config(db, principal.tenant_id)
        if row is None:
            raise HTTPException(409, 'save a profile first')
        state = setup(db, principal.tenant_id)
        if body.accept_test:
            if not state.profile_saved or not state.policies_available:
                raise HTTPException(409, 'profile and knowledge required before Test acceptance')
            from controlplane.knowledge import knowledge_signature
            signature = knowledge_signature(db, principal.tenant_id)
            if not signature:
                raise HTTPException(409, "active knowledge required before Test acceptance")
            tested = db.scalar(select(InteractionRow.interaction_id).where(
                InteractionRow.tenant_id == principal.tenant_id,
                InteractionRow.provenance == "TEST",
                InteractionRow.metadata_json["merchant_test_knowledge_signature"].as_string() == signature,
            ).limit(1))
            existing = (row.config_json or {}).get("setup_progress") or {}
            already_accepted = existing.get("test_accepted") and existing.get("accepted_knowledge_signature") == signature
            if tested is None and not already_accepted:
                raise HTTPException(409, "complete a merchant Test conversation against the active knowledge before accepting")
        if body.skip_installation and not (state.profile_saved and state.policies_available and (state.test_accepted or body.accept_test)):
            raise HTTPException(409, "complete profile, knowledge and merchant Test acceptance before skipping installation")
        config = dict(row.config_json or {})
        progress = dict(config.get('setup_progress') or {})
        if body.accept_test:
            progress['accepted_knowledge_signature'] = signature
            progress['test_accepted'] = True
            progress['accepted_at'] = datetime.utcnow().isoformat() + 'Z'
            progress['accepted_by'] = principal.key_id
        if body.skip_installation:
            progress['installation_skipped'] = True
        config['setup_progress'] = progress
        row.config_json = config
        db.commit()
        return setup(db, principal.tenant_id)
