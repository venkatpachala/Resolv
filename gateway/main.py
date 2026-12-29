import os
import re
import time
import json
from typing import Optional, List, Any, Dict
from contextlib import asynccontextmanager
from dotenv import load_dotenv

load_dotenv(override=False)

os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")
os.environ["LANGCHAIN_PROJECT"] = os.getenv("LANGCHAIN_PROJECT", "d2c-support-agent")

print("DEBUG: OPENAI_API_KEY loaded =", "YES" if os.getenv("OPENAI_API_KEY") else "NO")
print("DEBUG: PINECONE_API_KEY loaded =", "YES" if os.getenv("PINECONE_API_KEY") else "NO")
print("DEBUG: LANGSMITH tracing =", os.getenv("LANGCHAIN_TRACING_V2"))
print("DEBUG: TOOLS_MODE =", os.getenv("TOOLS_MODE", "mock"))

from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse, Response
from tools.bootstrap import register_default_tools
register_default_tools()

from pydantic import BaseModel, Field
from orchestration.graph import compiled_graph
from langchain_core.messages import HumanMessage
from common.messages import get_message_content
from config.loaders import load_tenant_config
from observability.logging import new_request_id, log_event
from observability.sentry import init_sentry, tag_request
from observability.metrics import (
    REQUEST_COUNT,
    ESCALATION_COUNT,
    BLOCK_COUNT,
    REQUEST_LATENCY,
    ACTIVE_REQUESTS,
    metrics_endpoint,
)
from memory.service import MemoryService
from interactions.service import InteractionService
from security.output_guard import apply_output_guard


def _pending_approval_task_id(run_id: Optional[str], status: Optional[str]) -> Optional[str]:
    """Read the pending refund task so a demo can approve without SQL."""
    if not run_id or status != "waiting_approval":
        return None
    from sqlalchemy import select

    from db.models import HumanTaskRow
    from runtime.turn import persistence_session

    with persistence_session() as db:
        row = db.execute(
            select(HumanTaskRow)
            .where(HumanTaskRow.workflow_run_id == run_id)
            .where(HumanTaskRow.task_type == "refund_approval")
            .where(HumanTaskRow.status == "pending")
        ).scalars().first()
        return None if row is None else row.id


def _case_tool_summary(tool_results: Dict[str, Any], result: Dict[str, Any]) -> Dict[str, Any]:
    """Persist the workflow id on the case so the next turn can resume it."""
    summary = dict(tool_results) if isinstance(tool_results, dict) else {}
    if result.get("workflow_run_id"):
        summary["workflow_run_id"] = result.get("workflow_run_id")
        summary["workflow_status"] = result.get("workflow_status")
        summary["workflow_name"] = result.get("workflow_name")
    if isinstance(result.get("policy_decision"), dict):
        summary["policy_decision"] = result.get("policy_decision")
    return summary
from rag.policy_cache import policy_cache
from db.session import init_db

from langsmith import traceable
from langsmith.run_helpers import get_current_run_tree

from runtime import SupportRuntime, RequestContext, AuthContext


@asynccontextmanager
async def lifespan(app: FastAPI):
    from controlplane.settings import validate_environment
    validate_environment()
    from observability.google_callback_logging import install_google_callback_filters
    install_google_callback_filters()
    from db.session import ensure_schema
    ensure_schema()
    try:
        from interactions.retention import sweep_interaction_text

        sweep_interaction_text()
    except Exception:
        pass
    yield


init_sentry()  # does nothing unless SENTRY_DSN is set
app = FastAPI(title="D2C AI Support Agent", lifespan=lifespan, docs_url="/swagger")

from fastapi.middleware.cors import CORSMiddleware
from security.browser import BrowserSecurity, origins
app.add_middleware(BrowserSecurity)

from security.browser import ScopedCORS
app.add_middleware(ScopedCORS)
from security.principals import PrincipalBoundary
app.add_middleware(PrincipalBoundary)

from gateway.routers.approvals import router as approvals_router
from gateway.routers.cases import router as cases_router
from gateway.routers.copilot import router as copilot_router
from gateway.routers.intelligence import router as intelligence_router
from gateway.routers.ops import router as ops_router
from gateway.routers.sessions import router as sessions_router
from gateway.routers.widget import router as widget_router
from gateway.routers.workflows import router as workflows_router

from gateway.routers.release import router as release_router
from gateway.errors import install as install_errors
install_errors(app)
from gateway.routers.knowledge_versions import router as versions_router
app.include_router(versions_router)
app.include_router(release_router)
app.include_router(approvals_router)
app.include_router(workflows_router)
app.include_router(cases_router)
app.include_router(intelligence_router)
app.include_router(copilot_router)
app.include_router(sessions_router)
app.include_router(ops_router)
app.include_router(widget_router)

from fastapi.staticfiles import StaticFiles
from fastapi.middleware.gzip import GZipMiddleware
from gateway.v3 import V3_STATIC

app.mount(
    "/_resolv/static",
    GZipMiddleware(StaticFiles(directory=V3_STATIC), minimum_size=1000),
    name="resolv-v3-static",
)

from gateway.routers.desk import router as desk_router
app.include_router(desk_router)
from gateway.routers.customer import router as customer_router
app.include_router(customer_router)

from gateway.routers.console import router as console_router
from gateway.routers.control import router as control_router

from gateway.routers.knowledge_ui import router as knowledge_ui_router
app.include_router(knowledge_ui_router)
app.include_router(console_router)
from gateway.routers.onboarding import router as onboarding_router
app.include_router(onboarding_router)
app.include_router(control_router)
from gateway.routers.authentication import router as authentication_router
app.include_router(authentication_router)
from gateway.routers.registration import router as registration_router
app.include_router(registration_router)
from gateway.routers.google import router as google_router
app.include_router(google_router)
from gateway.routers.security_operations import router as security_operations_router
app.include_router(security_operations_router)


def _edge_tenant(request: Request) -> str:
    """Key, owner cookie, then customer session. The body is not read."""
    from controlplane.http import bearer_principal
    from identity.owner_session import COOKIE_NAME as OWNER_COOKIE
    from identity.owner_session import read_owner
    from identity.session import COOKIE_NAME, load_customer_session

    from identity.session import request_session_token
    if request.headers.get("authorization", "").lower().startswith("session "):
        session = load_customer_session(request_session_token(request))
        return session.tenant_id if session else ""
    try:
        principal = bearer_principal(request)
    except Exception:
        principal = None
    if principal is not None:
        return principal.tenant_id
    owner = read_owner(request.cookies.get(OWNER_COOKIE))
    if owner:
        return owner
    loaded = load_customer_session(request.cookies.get(COOKIE_NAME))
    if loaded is not None:
        return loaded.tenant_id
    return ""


from identity.request_auth import scoped_request


@app.middleware("http")
@scoped_request
async def request_context(request: Request, call_next):
    from controlplane.tenant_context import bind_scope, reset_scope
    from runtime.turn import execution_deadline
    request.state.execution_deadline = execution_deadline()

    # Strip console credentials before tenant discovery on authorized storefront CORS.
    origin=dict(request.scope.get('headers',[])).get(b'origin',b'').decode()
    widget_origins={v.strip().rstrip('/')for v in os.getenv('TRUSTED_WIDGET_ORIGINS','').split(',')if v.strip()}
    shopper=(request.url.path.startswith(('/w/','/v1/customer/')) and not request.url.path.startswith('/v1/customer/evidence/'))or request.url.path in {'/chat','/chat/stream','/v1/chat','/v1/sessions'}
    if shopper and origin in widget_origins:
        from http.cookies import SimpleCookie
        cookie=SimpleCookie();cookie.load(request.headers.get('cookie',''))
        for name in ('d2c_owner','d2c_ops','d2c_csrf'):
            if name in cookie:del cookie[name]
        request.scope['headers']=[(k,v)for k,v in request.scope['headers']if k!=b'cookie']+[(b'cookie',cookie.output(header='',sep=';').strip().encode())]
        for cached in ('_headers','_cookies'):
            if hasattr(request,cached):delattr(request,cached)
    request_id = new_request_id()  # Never copy arbitrary client secret material into audit/log IDs.
    request.state.request_id = request_id
    tenant_id = _edge_tenant(request)
    request.state.tenant_id = tenant_id or None
    token = bind_scope(tenant_id=tenant_id, request_id=request_id)
    tag_request(request_id, tenant_id or None)
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log_event(
            "request_error",
            request_id,
            node="gateway",
            data={"path": request.url.path, "tenant_id": tenant_id or None},
            level="error",
        )
        raise
    finally:
        reset_scope(token)
    elapsed = time.perf_counter() - started
    response.headers["x-request-id"] = request_id
    log_event(
        "request",
        request_id,
        node="gateway",
        data={
            "path": request.url.path,
            "status": response.status_code,
            "latency_ms": int(elapsed * 1000),
            "tenant_id": getattr(request.state, "tenant_id", None) or tenant_id or None,
        },
    )
    from observability.alerts import observe_request

    observe_request(response.status_code, elapsed, path=request.url.path, request_id=request_id)
    return response
app.mount(
    "/static",
    StaticFiles(directory=str(Path(__file__).resolve().parent / "static")),
    name="site-static",
)
memory_service = MemoryService()
interaction_service = InteractionService()


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    customer_id: str = "default"
    tenant_id: str = "zepto"
    session_id: Optional[str] = None

    auth_level: str = "anonymous"  # anonymous | identified | verified
    verified: bool = False
    verified_order_ids: List[str] = Field(default_factory=list)

    verified_customer: bool = False
    contact: Optional[str] = None


@traceable(name="d2c_chat_request")
def run_graph(inputs: dict, tenant_id: str, customer_id: str):
    run = get_current_run_tree()
    if run:
        run.add_metadata({
            "tenant_id": tenant_id,
            "customer_id": customer_id,
            "request_id": inputs.get("request_id"),
            "session_id": inputs.get("session_id"),
            "case_id": inputs.get("case_id"),
            "auth_level": inputs.get("auth_level"),
            "verified": inputs.get("verified"),
            "channel": inputs.get("channel", "chat"),
        })
        run.add_tags([
            f"tenant:{tenant_id}",
            f"customer:{customer_id}",
            f"auth:{inputs.get('auth_level', 'anonymous')}",
            f"channel:{inputs.get('channel', 'chat')}",
        ])
    return compiled_graph.invoke(inputs)


def _invoke_graph(inputs: dict):
    return run_graph(
        inputs,
        tenant_id=inputs.get("tenant_id", "zepto"),
        customer_id=inputs.get("customer_id", "default"),
    )


support_runtime = SupportRuntime(
    graph_invoker=_invoke_graph,
    memory_service=memory_service,
    interaction_service=interaction_service,
    load_tenant_config=load_tenant_config,
    new_request_id=new_request_id,
    log_event=log_event,
    apply_output_guard=lambda text: text,  # full guard applied below with tool context
)


def normalize_auth_level(auth_level: str, verified: bool = False, verified_customer: bool = False) -> str:
    level = (auth_level or "anonymous").lower().strip()
    if verified or verified_customer or level == "verified":
        return "verified"
    if level in {"anonymous", "identified", "verified"}:
        return level
    return "anonymous"


def extract_order_id(text: str) -> Optional[str]:
    if not text:
        return None
    match = re.search(r'(?:order\s*#?|#)\s*(\d{5,})', text, re.IGNORECASE)
    if match:
        return match.group(1)
    match = re.search(r'\border\b.*?(\d{5,})', text, re.IGNORECASE)
    if match:
        return match.group(1)
    return None


def detect_photos_received(message: str) -> bool:
    msg = (message or "").lower()
    triggers = [
        "uploaded the photo", "uploaded photos", "uploaded the photos",
        "shared the photo", "shared photos", "shared the photos",
        "attached photo", "attached photos", "here are the photos",
        "photo uploaded", "photos uploaded",
    ]
    return any(t in msg for t in triggers)


def requires_verified_customer(message: str, tenant_config: dict) -> bool:
    msg = (message or "").lower()
    amount = 0
    m = re.search(
        r'(?:refund|amount|pay|paid|worth|value)\s*(?:of|is|for)?\s*(?:₹|rs\.?|inr)?\s*(\d{3,6})',
        msg,
    )
    if not m:
        m = re.search(r'(?:₹|rs\.?|inr)\s*(\d{3,6})', msg)
    if m:
        amount = int(m.group(1))
    approval = (tenant_config or {}).get("approval", {})
    high_value_limit = float(approval.get("high_value_refund_limit", 2000))
    return amount >= high_value_limit


def looks_like_policy_query(message: str) -> bool:
    text = (message or "").lower()
    policy_signals = [
        "policy", "return policy", "refund policy", "cancellation policy",
        "what is the", "how long does", "how many days",
        "do you accept returns", "terms of use",
    ]
    hard_action_signals = [
        "order #", "order id", "my order", "refund of", "i want a refund",
        "cancel my order", "arrived damaged", "is damaged", "received damaged",
    ]
    if any(k in text for k in hard_action_signals):
        return False
    return any(k in text for k in policy_signals)

def seed_missing_photos(message: str, case, photos_received: bool) -> bool:
    """
    Seed missing_photos for damaged return/refund flows.
    Handles multi-turn: return intent on case + damage on later turn.
    """
    if photos_received:
        return False

    case_missing = list(getattr(case, "missing_inputs", None) or [])
    if "photos" in case_missing:
        return True

    msg = (message or "").lower()
    damage_signals = ["damaged", "broken", "defective", "cracked", "spoiled"]
    action_signals = ["return", "refund", "replace", "replacement", "exchange"]

    has_damage = any(w in msg for w in damage_signals)
    has_action = any(w in msg for w in action_signals)

    issue = str(getattr(case, "issue_type", "") or "").lower()
    case_is_returnish = any(
        x in issue for x in ["return", "refund", "replace", "replacement", "exchange"]
    )

    # Single-turn: "damaged" + return/refund
    # Multi-turn: prior case is return + this turn says damaged (with/without order id)
    if has_damage and (has_action or case_is_returnish or "order" in msg):
        return True

    return False

@app.get("/metrics")
def metrics(request: Request):
    from controlplane.settings import production
    if production():
        import hmac
        expected = os.getenv("METRICS_TOKEN", "")
        if not expected or not hmac.compare_digest(request.headers.get("authorization", ""), "Bearer " + expected):
            return JSONResponse(status_code=401, content={"detail": "metrics credential required"})
    return metrics_endpoint()


@app.get("/ready")
def ready():
    from datetime import datetime, timedelta
    from sqlalchemy import select, func
    from db.models import WorkerHeartbeatRow
    from db.session import SessionLocal
    from controlplane.settings import production
    try:
        with SessionLocal() as db:
            updated = db.execute(select(func.max(WorkerHeartbeatRow.updated_at))).scalar_one_or_none()
        worker_ok = bool(updated and updated > datetime.utcnow() - timedelta(seconds=60))
        checks = {"db": "ok", "worker": "ok" if worker_ok else "not_running"}
        ok = worker_ok or not production()
        return JSONResponse(status_code=200 if ok else 503, content={"ready": ok, **checks})
    except Exception:
        return JSONResponse(status_code=503, content={"ready": False, "db": "unavailable"})


@app.head("/health", include_in_schema=False)  # uptime monitors send HEAD
@app.get("/health")
def health():
    db_status = "ok"
    try:
        from sqlalchemy import text

        from db.session import SessionLocal

        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"
    return {
        "status": "ok" if db_status == "ok" else "degraded",
        "service": "d2c-support-agent",
        "tools_mode": os.getenv("TOOLS_MODE", "mock"),
        "db": db_status,
    }


_WIDGET_PAGE = Path(__file__).resolve().parents[1] / "widget" / "index.html"


@app.get("/interactions/recent")
def get_recent_interactions(
    request: Request,
    limit: int = Query(20, ge=1, le=200),
    tenant_id: Optional[str] = None,
    customer_id: Optional[str] = None,
    escalated: Optional[bool] = None,
):
    from gateway.routers.desk import staff
    principal = staff(request)
    if tenant_id and tenant_id != principal.tenant_id:
        return JSONResponse(status_code=403, content={"detail": "tenant mismatch"})
    tenant_id = principal.tenant_id
    records = interaction_service.get_recent(
        limit=limit,
        tenant_id=tenant_id,
        customer_id=customer_id,
        escalated=escalated,
    )
    return {"count": len(records), "items": [r.dict() for r in records]}


@app.get("/interactions/conversation/{conversation_id}")
def get_conversation_interactions(conversation_id: str, request: Request):
    from gateway.routers.desk import staff
    principal = staff(request)
    records = interaction_service.store.list_by_conversation(conversation_id)
    records = [row for row in records if row.tenant_id == principal.tenant_id]
    return {
        "conversation_id": conversation_id,
        "count": len(records),
        "items": [r.dict() for r in records],
    }


_FORGED_AUTH_FIELDS = ("auth_level", "verified", "verified_order_ids", "verified_customer")


async def _execute_chat(raw_request):
    """
    Public chat. Auth comes from the session cookie and order ownership.
    Client auth fields are logged and dropped.
    """
    request_id = getattr(raw_request.state, "request_id", None) or new_request_id()
    ACTIVE_REQUESTS.inc()
    start_time = time.time()
    session = None
    case = None
    request = None
    scope_token = None

    try:
        body = await raw_request.json()
    except Exception:
        ACTIVE_REQUESTS.dec()
        return JSONResponse(status_code=400, content={"detail": "json body required"})
    if not isinstance(body, dict):
        ACTIVE_REQUESTS.dec()
        return JSONResponse(status_code=400, content={"detail": "json body required"})

    forged = [key for key in _FORGED_AUTH_FIELDS if key in body]
    if forged:
        log_event("ignored_client_auth", request_id, data={"fields": forged})
        for key in forged:
            body.pop(key, None)
    supplied_tenant = str(body.get("tenant_id") or "").strip()

    from identity.session import COOKIE_NAME, load_customer_session
    from controlplane.tenant_context import bind_scope, reset_scope, set_case_id

    from runtime.turn import current_turn, checkpoint, persistence_session
    turn = current_turn()
    checkpoint("context hydration")
    customer_session = turn.trusted_session if turn else load_customer_session(raw_request.cookies.get(COOKIE_NAME))
    if customer_session is None:
        ACTIVE_REQUESTS.dec()
        return JSONResponse(status_code=401, content={"detail": "session required"})
    if supplied_tenant and supplied_tenant != customer_session.tenant_id:
        ACTIVE_REQUESTS.dec()
        return JSONResponse(status_code=403, content={"detail": "tenant mismatch"})
    body["tenant_id"] = customer_session.tenant_id
    try:
        request = ChatRequest(**body)
    except ValueError:
        ACTIVE_REQUESTS.dec()
        return JSONResponse(status_code=422, content={"detail": "invalid chat input"})
    request.customer_id = customer_session.customer_ref
    scope_token = bind_scope(tenant_id=customer_session.tenant_id, request_id=request_id)
    raw_request.state.tenant_id = customer_session.tenant_id
    from gateway.limits import allow_chat

    client_host = raw_request.client.host if raw_request.client else "unknown"
    if not allow_chat(customer_session.id, client_host):
        reset_scope(scope_token)
        ACTIVE_REQUESTS.dec()
        return JSONResponse(status_code=429, content={"detail": "rate limit"})
    from controlplane.quota import consume_chat
    from controlplane.provenance import current as current_provenance
    if customer_session.provenance == "TEST" and current_provenance() != "TEST":
        reset_scope(scope_token)
        ACTIVE_REQUESTS.dec()
        return JSONResponse(status_code=403, content={"detail": "test session requires merchant test API"})
    from controlplane.knowledge import knowledge_signature
    from controlplane.profile import profile
    from db.session import SessionLocal as ProfileSession
    with ProfileSession() as profile_db:
        config, _ = profile(profile_db, customer_session.tenant_id)
        test_signature = (knowledge_signature(profile_db, customer_session.tenant_id)
                          if current_provenance() == "TEST" else None)
    if config.get("policy_assistant_active") is False and current_provenance() != "TEST":
        reset_scope(scope_token)
        ACTIVE_REQUESTS.dec()
        return JSONResponse(status_code=403, content={"detail": "policy assistant is paused"})
    if current_provenance() != "TEST" and not consume_chat(customer_session.tenant_id):
        reset_scope(scope_token)
        ACTIVE_REQUESTS.dec()
        return JSONResponse(status_code=429, content={"detail": "daily request cap reached"})

    auth_level = "anonymous"
    is_verified = False
    verified_order_ids: List[str] = []

    log_event("request_received", request_id, data={
        "tenant_id": request.tenant_id,
        "customer_id": request.customer_id,
        "session_id": customer_session.id,
        "message": request.message,
        "auth_level": auth_level,
        "verified": False,
        "channel": "chat",
    })

    try:
        # -------- tenant config --------
        try:
            tenant_config = load_tenant_config(request.tenant_id)
            tenant_config_dict = tenant_config.dict() if hasattr(tenant_config, "dict") else tenant_config
        except Exception as e:
            REQUEST_COUNT.labels(tenant_id=request.tenant_id, status="error").inc()
            return {"error": f"Invalid tenant: {str(e)}", "request_id": request_id}

        # -------- memory bootstrap --------
        session = memory_service.get_or_create_session(
            customer_id=request.customer_id,
            tenant_id=request.tenant_id,
            session_id=request.session_id,
        )
        case = memory_service.get_or_create_active_case(session)
        set_case_id(case.case_id)
        if turn:
            turn.attach_case(session, case)
        from db.models import OperatorCaseRow, MessageRow
        from db.session import SessionLocal
        with SessionLocal() as db:
            owned = db.get(OperatorCaseRow, case.case_id)
            human_owned = bool(owned and owned.human_owned and not owned.resolved)
        if human_owned:
            if turn: turn.begin_finalization(allow_human=True)
            with persistence_session() as db:
                db.add(MessageRow(session_id=session.session_id, case_id=case.case_id,
                                  role="user", content=request.message))
                db.commit()
            return {"response": "Your message has been sent to the support team.",
                    "case_id": case.case_id, "session_id": session.session_id,
                    "status": "human_owned", "citations": []}

        # -------- sticky escalation --------
        if case.status == "escalated":
            if turn: turn.begin_finalization()
            memory_service.append_message(session, role="user", content=request.message)
            response_text = (
                "This case has already been escalated to a human support agent. "
                "They will review it and get back to you shortly."
            )
            memory_service.append_message(session, role="assistant", content=response_text)

            latency = time.time() - start_time
            try:
                REQUEST_LATENCY.labels(tenant_id=request.tenant_id).observe(latency)
                ESCALATION_COUNT.labels(
                    tenant_id=request.tenant_id,
                    reason=(case.escalation_reason or "already_escalated")[:50],
                ).inc()
                REQUEST_COUNT.labels(tenant_id=request.tenant_id, status="escalated").inc()
            except Exception:
                pass

            resolved_order_id = case.order_id or extract_order_id(request.message)
            try:
                interaction_service.log_chat_turn(
                    conversation_id=session.session_id,
                    case_id=case.case_id,
                    tenant_id=request.tenant_id,
                    customer_id=request.customer_id,
                    message=request.message,
                    response=response_text,
                    intent=case.issue_type,
                    risk_level="high",
                    order_id=resolved_order_id,
                    missing_inputs=case.missing_inputs or [],
                    photos_requested=bool(case.photos_requested),
                    photos_received=bool(case.photos_received),
                    tool_results={},
                    escalated=True,
                    blocked=False,
                    escalation_reason=case.escalation_reason,
                    citations=case.policy_citations or [],
                    confidence=1.0,
                    latency_ms=round(latency * 1000.0, 2),
                    status="escalated",
                    request_id=request_id,
                    metadata={"short_circuit": "already_escalated", "auth_level": auth_level, "channel": "chat"},
                )
            except Exception as e:
                if turn and turn.db is not None:
                    turn.cancel("turn persistence failed", 503)
                    raise
                log_event("interaction_log_failed", request_id, data={"error": str(e)}, level="warning")

            return {
                "response": response_text,
                "confidence": 1.0,
                "citations": case.policy_citations or [],
                "escalated": True,
                "blocked": False,
                "reason": case.escalation_reason or "Case already escalated",
                "tool_results": {},
                "request_id": request_id,
                "session_id": session.session_id,
                "case_id": case.case_id,
                "missing_inputs": case.missing_inputs or [],
                "auth_level": auth_level,
                "identity_blocked": False,
            }

        # -------- user message + photo follow-up --------
        memory_service.append_message(session, role="user", content=request.message)

        photos_received = bool(case.photos_received)
        missing_inputs: List[str] = list(case.missing_inputs or [])
        from controlplane.mode import current_tools_mode
        if current_tools_mode() == "mock" and detect_photos_received(request.message):
            photos_received = True
            missing_inputs = [m for m in missing_inputs if m != "photos"]
            case = memory_service.update_case_from_result(
                case,
                photos_received=True,
                missing_inputs=missing_inputs,
                status="open" if case.status == "waiting_customer" else case.status,
            )

        owned_order = case.order_id or extract_order_id(request.message)
        owned_contact = None
        from identity.ownership import apply_ownership, extract_contact

        owned_contact = extract_contact(request.message, request.contact)
        if owned_order and owned_contact:
            apply_ownership(case.case_id, request.tenant_id, owned_order, owned_contact)
            case = memory_service.get_case(case.case_id) or case
        auth_level = getattr(case, "auth_level", None) or "anonymous"
        from controlplane.mode import current_tools_mode
        if current_tools_mode() == "live":
            from identity.ownership import case_auth
            auth_level, _, _ = case_auth(case.case_id)
        is_verified = auth_level == "verified"
        verified_order_ids = list((case.tool_results_summary or {}).get("verified_order_ids") or [])

        memory_context = memory_service.to_state_context(session, case) or {}
        memory_context["auth_level"] = auth_level
        memory_context["verified_order_ids"] = verified_order_ids
        if turn:
            turn.hydrate(session, case, tenant_config_dict, memory_context.get("recent_messages", []))
            turn.required_verified_orders = tuple(verified_order_ids) if is_verified and current_tools_mode() == "live" else ()
            turn.capture_authority()

        # -------- channel-agnostic context (R2 entry object) --------
        ctx = RequestContext(
            message=request.message,
            tenant_id=request.tenant_id,
            customer_id=request.customer_id,
            session_id=session.session_id,
            case_id=case.case_id,
            channel="chat",
            request_id=request_id,
            auth=AuthContext(
                auth_level=auth_level,
                verified=is_verified,
                verified_order_ids=verified_order_ids,
                verified_customer=is_verified,
                contact=request.contact,
            ),
            metadata={"photos_received": photos_received},
            execution_context=turn.context if turn else None,
        )

        missing_photos_seed = seed_missing_photos(
            request.message,
            case,
            photos_received=photos_received,
        )

        inputs: Dict[str, Any] = {
            "messages": [HumanMessage(content=request.message)],
            "customer_id": request.customer_id,
            "tenant_id": request.tenant_id,
            "tenant_config": tenant_config_dict,
            "request_id": request_id,
            "session_id": session.session_id,
            "case_id": case.case_id,
            "channel": "chat",
            "auth_level": auth_level,
            "verified": is_verified,
            "verified_order_ids": verified_order_ids,
            "customer_context": {
                "verified_customer": is_verified,
                "auth_level": auth_level,
                "verified_order_ids": verified_order_ids,
            },
            "memory_context": memory_context,
            "current_plan": None,
            "workflow_steps": [],
            "tool_results": {},
            "confidence": 0.0,
            "citations": [],
            "memory_retrieved": memory_context.get("recent_messages", []),
            "risk_level": "low",
            "needs_escalation": False,
            "escalation_reason": "",
            "verification_passed": True,
            "verification_issues": [],
            "missing_photos": missing_photos_seed,
        }

        # -------- CORE: SupportRuntime invokes shared agent brain --------
        from starlette.concurrency import run_in_threadpool
        from observability.models import begin_usage, end_usage
        model_usage, usage_token = begin_usage()
        try:
            runtime_result = await turn.run_blocking(support_runtime.invoke_agent, ctx, inputs) if turn else await run_in_threadpool(support_runtime.invoke_agent, ctx, inputs)
        finally:
            end_usage(usage_token)
        if runtime_result.error:
            raise RuntimeError("graph execution failed")
        if turn:
            turn.checkpoint("graph completed")
            turn.begin_finalization()
        result = runtime_result.raw or {}

        latency = time.time() - start_time
        try:
            REQUEST_LATENCY.labels(tenant_id=request.tenant_id).observe(latency)
        except Exception:
            pass

        blocked = bool(result.get("blocked", False))
        escalated = bool(result.get("needs_escalation", False))
        identity_blocked = bool(result.get("identity_blocked", False))
        identity_challenge = result.get("identity_challenge") or {}
        result_auth_level = auth_level

        # -------- identity challenge --------
        if identity_blocked and identity_challenge.get("message"):
            response_text = identity_challenge["message"]
            escalated = escalated or bool(result.get("needs_escalation", False))

            try:
                if escalated:
                    ESCALATION_COUNT.labels(
                        tenant_id=request.tenant_id,
                        reason=(result.get("escalation_reason") or "identity_blocked")[:50],
                    ).inc()
                    REQUEST_COUNT.labels(tenant_id=request.tenant_id, status="escalated").inc()
                else:
                    REQUEST_COUNT.labels(tenant_id=request.tenant_id, status="success").inc()
            except Exception:
                pass

            memory_service.append_message(session, role="assistant", content=response_text)
            order_id = result.get("resolved_order_id") or case.order_id or extract_order_id(request.message)
            status = "escalated" if escalated else "waiting_customer"
            try:
                memory_service.update_case_from_result(
                    case,
                    order_id=order_id,
                    issue_type=result.get("intent") or case.issue_type,
                    missing_inputs=result.get("missing_inputs") or case.missing_inputs or [],
                    escalated=escalated,
                    escalation_reason=result.get("escalation_reason") if escalated else case.escalation_reason,
                    last_agent_action="identity_challenge",
                    status=status,
                )
            except Exception:
                if turn and turn.db is not None:
                    turn.cancel("turn persistence failed", 503)
                    raise

            payload = {
                "response": response_text,
                "confidence": 1.0,
                "citations": [],
                "escalated": escalated,
                "blocked": False,
                "reason": result.get("escalation_reason") if escalated else identity_challenge.get("type"),
                "tool_results": result.get("tool_results") or {},
                "request_id": request_id,
                "session_id": session.session_id,
                "case_id": case.case_id,
                "missing_inputs": result.get("missing_inputs") or [],
                "auth_level": result_auth_level,
                "identity_blocked": True,
            }
            try:
                interaction_service.log_chat_turn(
                    conversation_id=session.session_id,
                    case_id=case.case_id,
                    tenant_id=request.tenant_id,
                    customer_id=request.customer_id,
                    message=request.message,
                    response=response_text,
                    intent=result.get("intent") or case.issue_type,
                    risk_level=result.get("risk_level") or "low",
                    order_id=order_id,
                    missing_inputs=result.get("missing_inputs") or [],
                    photos_requested=bool(getattr(case, "photos_requested", False)),
                    photos_received=bool(getattr(case, "photos_received", False)),
                    tool_results=result.get("tool_results") or {},
                    escalated=escalated,
                    blocked=False,
                    escalation_reason=result.get("escalation_reason") if escalated else None,
                    citations=[],
                    confidence=1.0,
                    latency_ms=round(latency * 1000.0, 2),
                    status=status,
                    request_id=request_id,
                    metadata={
                        "identity_blocked": True,
                        "identity_challenge": identity_challenge,
                        "auth_level": result_auth_level,
                        "channel": "chat",
                        "via": "support_runtime",
                    },
                )
            except Exception as e:
                if turn and turn.db is not None:
                    turn.cancel("turn persistence failed", 503)
                    raise
                log_event("interaction_log_failed", request_id, data={"error": str(e)}, level="warning")
            return payload

        try:
            if blocked:
                BLOCK_COUNT.labels(tenant_id=request.tenant_id).inc()
                REQUEST_COUNT.labels(tenant_id=request.tenant_id, status="blocked").inc()
            elif escalated:
                ESCALATION_COUNT.labels(
                    tenant_id=request.tenant_id,
                    reason=(result.get("escalation_reason") or "unknown")[:50],
                ).inc()
                REQUEST_COUNT.labels(tenant_id=request.tenant_id, status="escalated").inc()
            else:
                REQUEST_COUNT.labels(tenant_id=request.tenant_id, status="success").inc()
        except Exception:
            pass

        # -------- response text --------
        if blocked:
            response_text = result.get(
                "error",
                "I can only assist with Zepto-related customer support queries.",
            )
        elif result.get("verification_passed") is False:
            response_text = (
                "I was unable to fully process your request due to an internal issue. "
                "A support agent will review this case shortly."
            )
            escalated = True
        elif escalated and result.get("workflow_status") == "waiting_approval":
            response_text = (
                "This refund is pending review by a support agent. "
                "No refund has been issued yet."
            )
        elif escalated:
            response_text = (
                "This request requires human assistance. "
                "A support agent will review your case shortly."
            )
        else:
            messages = result.get("messages", [])
            if not messages:
                response_text = "I could not generate a response. Please try again."
            else:
                response_text = get_message_content(messages[-1])
                if response_text.strip() == request.message.strip():
                    response_text = (
                        "I can only assist with Zepto-related customer support queries "
                        "such as orders, returns, refunds, delivery, and payments."
                    )
                    blocked = True

        guard = apply_output_guard(
            response_text,
            tool_results=result.get("tool_results") or {},
            escalated=escalated,
            blocked=blocked,
        )
        if guard.get("flagged"):
            response_text = guard["text"]
            log_event(
                "output_guard_flagged",
                request_id,
                data={"reasons": guard.get("reasons", [])},
                level="warning",
            )

        plan = result.get("current_plan") or {}
        tool_results = result.get("tool_results") or {}
        citations = result.get("citations") or []

        plan_missing = list(plan.get("missing_inputs") or [])
        missing_inputs = plan_missing or list(case.missing_inputs or [])
        for item in result.get("missing_inputs") or []:
            if item not in missing_inputs:
                missing_inputs.append(item)

        if result.get("missing_photos") and "photos" not in missing_inputs and not photos_received:
            missing_inputs.append("photos")
        if missing_photos_seed and "photos" not in missing_inputs and not photos_received:
            missing_inputs.append("photos")
        if photos_received:
            missing_inputs = [m for m in missing_inputs if m != "photos"]

        photos_requested = bool(
            case.photos_requested
            or ("photos" in missing_inputs)
            or result.get("missing_photos", False)
            or missing_photos_seed
        )
        issue_type = plan.get("intent") or result.get("intent") or case.issue_type
        order_id = (
            result.get("resolved_order_id")
            or case.order_id
            or memory_context.get("active_order_id")
            or extract_order_id(request.message)
        )

        # -------- Photo-ask safety net (eval + product behavior) --------
        needs_photos = (
            bool(result.get("missing_photos"))
            or missing_photos_seed
            or ("photos" in missing_inputs)
            or ("photos" in plan_missing)
        ) and not photos_received

        if needs_photos and not escalated and not blocked:
            photo_markers = ("photo", "image", "picture", "upload", "attach")
            if not any(m in (response_text or "").lower() for m in photo_markers):
                order_bit = f" for order #{order_id}" if order_id else ""
                response_text = (
                    f"We're sorry that your item arrived damaged{order_bit}. "
                    "To proceed with the return, please upload clear photos of the damaged product. "
                    "Once we receive the photos, we can continue the return process."
                )
            if "photos" not in missing_inputs:
                missing_inputs.append("photos")
            photos_requested = True

        workflow_status = result.get("workflow_status")
        if blocked:
            status = "blocked"
        elif workflow_status in {"waiting_approval", "waiting_auth", "waiting_input"}:
            status = "waiting_approval" if workflow_status == "waiting_approval" else "waiting_customer"
        elif escalated:
            status = "escalated"
        elif "photos" in missing_inputs and not photos_received:
            status = "waiting_customer"
        else:
            status = "open"

        memory_service.append_message(session, role="assistant", content=response_text)
        memory_service.update_case_from_result(
            case,
            order_id=order_id,
            issue_type=issue_type,
            missing_inputs=missing_inputs,
            photos_requested=photos_requested,
            photos_received=photos_received,
            tools_executed=list(tool_results.keys()),
            tool_results_summary=_case_tool_summary(tool_results, result),
            policy_citations=citations,
            escalated=escalated,
            escalation_reason=result.get("escalation_reason") if escalated else case.escalation_reason,
            last_agent_action="responded",
            status=status if status != "blocked" else case.status,
        )

        response_payload = {
            "usage": model_usage.snapshot(),
            "response": response_text,
            "confidence": result.get("confidence", 0.0),
            "abstained": bool(result.get("abstained", False)),
            "citations": citations,
            "escalated": escalated,
            "blocked": blocked,
            "reason": result.get("escalation_reason") if escalated else None,
            "tool_results": tool_results,
            "request_id": request_id,
            "session_id": session.session_id,
            "case_id": case.case_id,
            "missing_inputs": missing_inputs,
            "auth_level": result_auth_level,
            "identity_blocked": identity_blocked,
            "workflow_run_id": result.get("workflow_run_id"),
            "workflow_name": result.get("workflow_name"),
            "workflow_status": result.get("workflow_status"),
            "workflow_waiting": result.get("workflow_waiting"),
            "policy_decision": result.get("policy_decision"),
            "approval_task_id": _pending_approval_task_id(
                result.get("workflow_run_id"),
                result.get("workflow_status"),
            ),
        }

        try:
            test_metadata = {}
            if test_signature is not None:
                with ProfileSession() as profile_db:
                    if test_signature == knowledge_signature(profile_db, customer_session.tenant_id):
                        test_metadata["merchant_test_knowledge_signature"] = test_signature
            interaction_service.log_chat_turn(
                conversation_id=session.session_id,
                case_id=case.case_id,
                tenant_id=request.tenant_id,
                customer_id=request.customer_id,
                message=request.message,
                response=response_text,
                intent=issue_type,
                risk_level=result.get("risk_level"),
                order_id=order_id,
                missing_inputs=missing_inputs,
                photos_requested=photos_requested,
                photos_received=photos_received,
                tool_results=tool_results,
                escalated=escalated,
                blocked=blocked,
                escalation_reason=result.get("escalation_reason") if escalated else None,
                citations=citations,
                confidence=float(result.get("confidence") or 0.0),
                latency_ms=round(latency * 1000.0, 2),
                status=status,
                request_id=request_id,
                metadata={
                    **test_metadata,
                    "retrieval_evidence": result.get("prefetched_docs") or [],
                    "abstained": bool(result.get("abstained", False)),
                    "tools_mode": os.getenv("TOOLS_MODE", "mock"),
                    "model_usage": model_usage.snapshot(),
                    "verification_passed": result.get("verification_passed", True),
                    "auth_level": result_auth_level,
                    "verified": is_verified,
                    "identity_blocked": identity_blocked,
                    "channel": "chat",
                    "via": "support_runtime",
                    "missing_photos_seed": missing_photos_seed,
                    "workflow_run_id": result.get("workflow_run_id"),
                    "workflow_status": result.get("workflow_status"),
                    "deny_code": (result.get("policy_decision") or {}).get("deny_code")
                    if isinstance(result.get("policy_decision"), dict) else None,
                    "reasons": list((result.get("policy_decision") or {}).get("reasons") or [])
                    if isinstance(result.get("policy_decision"), dict) else [],
                },
            )
        except Exception as e:
            if turn and turn.db is not None:
                turn.cancel("turn persistence failed", 503)
                raise
            log_event("interaction_log_failed", request_id, data={"error": str(e)}, level="warning")

        log_event("request_completed", request_id, data={
            "latency": round(latency, 3),
            "escalated": escalated,
            "blocked": blocked,
            "session_id": session.session_id,
            "case_id": case.case_id,
            "confidence": result.get("confidence"),
            "intent": issue_type,
            "missing_inputs": missing_inputs,
            "status": status,
            "order_id": order_id,
            "auth_level": result_auth_level,
            "identity_blocked": identity_blocked,
            "via": "support_runtime",
        })

        return response_payload

    except Exception as e:
        from runtime.turn import TurnStopped
        if isinstance(e, TurnStopped): raise
        try:
            label = request.tenant_id if request is not None else "unknown"
            REQUEST_COUNT.labels(tenant_id=label, status="error").inc()
        except Exception:
            pass
        log_event("request_failed", request_id, data={"error": str(e)}, level="error")
        return {
            "error": "Support is temporarily unavailable. Please retry or contact support.",
            "response": "Support is temporarily unavailable. Please retry or contact support.",
            "escalated": False,
            "request_id": request_id,
            "session_id": session.session_id if session else (request.session_id if request is not None else None),
            "case_id": case.case_id if case else None,
        }
    finally:
        if scope_token is not None:
            reset_scope(scope_token)
        ACTIVE_REQUESTS.dec()


from runtime.chat_service import ChatService
process_chat = ChatService(_execute_chat).handle


@app.post("/chat")
async def chat(request: Request):
    from runtime.chat_command import ChatCommand
    from runtime.turn import command_authority
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"detail": "json body required"})
    if not isinstance(body, dict):
        return JSONResponse(status_code=400, content={"detail": "json body required"})
    from identity.session import request_session_token, load_customer_session
    from controlplane.keys import tenant_tools_live
    from controlplane.mode import force_tools_mode, reset_tools_mode
    session_id = request_session_token(request)
    session = load_customer_session(session_id)
    live = bool(session and tenant_tools_live(session.tenant_id, key_mode="live"))
    token = force_tools_mode("live" if live else "mock")
    try:
        result = await process_chat(ChatCommand(body=body, session_id=session_id,
            request_id=getattr(request.state, "request_id", ""), client_host=request.client.host if request.client else "unknown",
            idempotency_key=request.headers.get("Idempotency-Key", ""), disconnect_probe=request.is_disconnected, deadline=request.state.execution_deadline, authority=command_authority(request)))
        if isinstance(result, dict) and result.get("error"):
            return JSONResponse(status_code=503, content=result)
        return result
    finally:
        reset_tools_mode(token)

from controlplane.turns import set_chat_handler
set_chat_handler(process_chat)


@app.post("/chat/stream")
async def chat_stream(request: Request):
    result = await chat(request)
    if isinstance(result, JSONResponse):
        return result
    if isinstance(result, dict) and result.get("response"):
        # Generation is currently buffered. Do not simulate token streaming.
        return Response(result["response"], media_type="text/plain",
                        headers={"X-Generation-Mode": "buffered"})

    async def err_gen():
        yield json.dumps(result)

    return StreamingResponse(err_gen(), media_type="application/json")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)


# Documentation only; runtime authorization remains in the existing services.
_original_openapi = app.openapi

def release_openapi():
    from security.principals import route_domain
    schema = _original_openapi()
    security = schema.setdefault('components', {}).setdefault('securitySchemes', {})
    security.update({
        'OwnerCookie': {'type':'apiKey','in':'cookie','name':'d2c_owner'},
        'OpsCookie': {'type':'apiKey','in':'cookie','name':'d2c_ops'},
        'CustomerCookie': {'type':'apiKey','in':'cookie','name':'d2c_session'},
        'CustomerSession': {'type':'apiKey','in':'header','name':'Authorization','description':'Session <opaque customer capability>'},
        'TenantBearer': {'type':'http','scheme':'bearer'},
        'MetricsBearer': {'type':'http','scheme':'bearer','description':'METRICS_TOKEN only'},
    })
    domains={'ops':[{'OpsCookie':[]}], 'owner':[{'OwnerCookie':[]}], 'owner-browser':[{'OwnerCookie':[]}],
             'staff':[{'OwnerCookie':[]},{'TenantBearer':[]}],
             'customer':[{'CustomerSession':[]},{'CustomerCookie':[]}],
             'tenant-bearer-only':[{'TenantBearer':[]}],
             'customer-or-tenant':[{'CustomerSession':[]},{'CustomerCookie':[]},{'OwnerCookie':[]},{'TenantBearer':[]}],
             'metrics-secret':[{'MetricsBearer':[]}]}
    for path, methods in schema['paths'].items():
        for method, operation in methods.items():
            if method not in {'get','post','put','delete','patch'}:continue
            domain=route_domain(path,method.upper())
            operation['x-auth-domain']=domain
            if domain in domains:operation['security']=domains[domain]
            if path.startswith('/v1/'):
                for status, description in [('400','Invalid operation'),('401','Authentication required'),('403','Forbidden'),('404','Resource unavailable'),('409','State or revision conflict'),('422','Invalid input'),('429','Bounded request rate exceeded'),('503','Temporarily unavailable')]:
                    operation.setdefault('responses', {}).setdefault(status, {'description':description})
    return schema

app.openapi = release_openapi
