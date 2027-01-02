"""Owner console and the public site. Server-rendered. One CSS file."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from controlplane.connections import list_cards, probe_connection, save_connection
from controlplane.keys import (
    ensure_tenant,
    issue_key,
    list_keys,
    rotate_key,
    set_killed,
    set_live_enabled,
    take_unrevealed,
    tenant_record,
)
from controlplane.purge import queue_purge, run_purge
from controlplane.knowledge import (
    delete_snapshot,
    list_documents,
    reingest_snapshot,
    store_pdf,
    uploads_allowed,
    use_sample_pack,
)
from controlplane.ratelimit import signup_allowed
from controlplane.sandbox import STEPS, judge
from controlplane.turns import run_product_chat
from controlplane.webhooks import get_endpoint, save_endpoint
from db.models import CaseRow, HumanTaskRow, IntakeRequestRow
from db.session import SessionLocal
from identity.accounts import tenant_for_credentials, valid_email
from identity.owner_session import COOKIE_NAME, issue_owner_token, read_owner
from identity.session import create_customer_session
from interactions.intelligence import IntelligenceError, case_timeline
from sqlalchemy import select
from workflows.approvals import ApprovalError, approve_task, list_tasks, reject_task
from gateway.v3 import V3_STATIC
from gateway import owner_ui
from gateway.routers.registration import SignupInput, SignupPendingResponse, signup_result
from gateway.routers.authentication import body_contract
from identity.registration import RegistrationError, begin_registration, valid_registration_email
from starlette.concurrency import run_in_threadpool

router = APIRouter(tags=["console"])
_TEMPLATES = Jinja2Templates(directory=str(Path(__file__).resolve().parents[1] / "templates"))


def _owner(request: Request) -> str | None:
    return read_owner(request.cookies.get(COOKIE_NAME))


def _require(request: Request) -> str:
    tenant = _owner(request)
    if not tenant:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    ensure_tenant(tenant)
    return tenant


def _render(request: Request, template: str, status_code: int = 200, **context) -> HTMLResponse:
    from security.browser import csrf
    token = request.cookies.get(COOKIE_NAME)
    context.setdefault("csrf_proof", csrf(token) if token else "")
    context.setdefault("error", request.query_params.get("error"))
    context.setdefault("section", "")
    response = _TEMPLATES.TemplateResponse(
        request,
        template,
        {"request": request, **context},
        status_code=status_code,
    )
    # Native forms need the browser to send this origin. No referrer goes to other origins.
    response.headers["referrer-policy"] = "same-origin"
    if token:
        response.headers["cache-control"] = "no-store"
    return response


def _wants_json(request: Request) -> bool:
    content_type = (request.headers.get("content-type") or "").lower()
    accept = (request.headers.get("accept") or "").lower()
    return "application/json" in content_type or "application/json" in accept


def _json_or_redirect(request: Request, payload: dict, location: str, status_code: int = 200):
    if _wants_json(request):
        return JSONResponse(payload, status_code=status_code)
    code = 303 if status_code < 400 else 303
    return RedirectResponse(location, status_code=code)


def _require_owner_secret() -> None:
    if not (os.getenv("OPS_SESSION_SECRET") or os.getenv("OPS_PASSWORD")):
        raise HTTPException(503, "Owner sign-in is not configured. Configure OPS_SESSION_SECRET and restart the API.")


def _owner_cookie(response, tenant_id: str, request: Request, password=None):
    from identity.security_sessions import revoke
    if read_owner(request.cookies.get(COOKIE_NAME))==tenant_id:
        revoke(request.cookies.get(COOKIE_NAME),"owner")
    return owner_ui.set_owner_cookie(response, issue_owner_token(tenant_id, password=password), request)


def _welcome(response, event: str):
    from controlplane.settings import cookie_secure
    # Presentation marker only. Authentication is exclusively the opaque owner cookie.
    response.set_cookie("resolv_welcome", event, max_age=15, secure=cookie_secure(), samesite="lax")
    return response


def _client_ip(request: Request) -> str:
    if request.client is None:
        return "unknown"
    return request.client.host or "unknown"


@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    landing = V3_STATIC / "landing.html"
    if not _owner(request):
        return FileResponse(landing, media_type="text/html")
    page = landing.read_text(encoding="utf-8")
    page = page.replace('<a class="login" href="/app">Console</a>\n      <a class="login" href="/login">Log in</a>',
                        '<a class="pill pill-console" href="/app" data-console>Console</a>', 1)
    page = page.replace('<a href="/app">Console</a><a href="/login">Log in</a>', '<a href="/app" data-console>Console</a>', 1)
    page = page.replace("</body>", '<script src="/_resolv/static/js/console.js" defer></script>\n</body>', 1)
    return HTMLResponse(page, headers={"cache-control": "no-store"})


@router.get("/enter", include_in_schema=False)
def legacy_entry():
    return RedirectResponse("/login", status_code=302)


@router.get("/docs", response_class=HTMLResponse)
def docs(request: Request):
    return _render(request, "docs.html")


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request, next: str = "", expired: bool = False):
    target = owner_ui.safe_return(next)
    if _owner(request):
        return RedirectResponse(target, status_code=303)
    if expired:
        return owner_ui.render(request, "expired.html", back=owner_ui.login_location(target))
    return owner_ui.render(request, "login.html", next=target, returning=bool(next),
                           google_error=request.query_params.get("google") == "unavailable")


@router.post("/login")
async def login_submit(request: Request):
    _require_owner_secret()
    from controlplane.shared_limits import allow
    from identity.passwords import authenticate_attempt, lockout_remaining

    values, form = await owner_ui.credentials(request)
    email, password = values.get("email", "").strip(), values.get("password", "")
    target = owner_ui.safe_return(values.get("next", ""))
    if not allow("owner-login-ip:" + _client_ip(request), 30, 60):
        status, message, lock_seconds = 429, "Please try again later", 0
    elif not password or len(password) > 256 or not valid_email(email):
        status, message, lock_seconds = 422, "Enter a valid email and password", 0
    else:
        tenant = authenticate_attempt("owner", email, password, tenant_for_credentials)
        if tenant:
            response = RedirectResponse(target, status_code=303) if form else JSONResponse({"ok": True, "tenant_id": tenant})
            response.headers["cache-control"] = "no-store"
            try:
                response = _owner_cookie(response, tenant, request, password=password)
                return _welcome(response, "signin") if form else response
            except HTTPException as exc:
                if exc.status_code != 401:
                    raise
                status, message, lock_seconds = 401, "Invalid email or password", 0
        else:
            lock_seconds = lockout_remaining("owner", email)
            status = 401
            message = "Too many attempts. Try again when the timer ends." if lock_seconds else "Invalid email or password"

    if form:
        response = owner_ui.render(request, "login.html", status_code=status, error=message,
                                   email=email[:256], next=target, lock_seconds=lock_seconds)
    else:
        response = JSONResponse({"detail": "invalid credentials" if status == 401 else message}, status_code=status)
    if lock_seconds:
        response.headers["Retry-After"] = str(lock_seconds)
    return response


@router.get("/signup", response_class=HTMLResponse)
def signup_form(request: Request):
    if account := owner_ui.account_context(request):
        return owner_ui.render(request, "already.html", email=account["email"], console=owner_ui.CONSOLE_HOME)
    return owner_ui.render(request, "signup.html")


@router.post("/signup", status_code=202, response_model=SignupPendingResponse, openapi_extra=body_contract(SignupInput),
             responses={303: {"description": "Continue to email verification."}, 429: {"description": "Signup limit."},
                        503: {"description": "Verification is unavailable."}})
async def signup_submit(request: Request):
    _require_owner_secret()
    allowed, reason = signup_allowed(_client_ip(request))
    form = owner_ui.has_form_body(request)
    if not allowed:
        return owner_ui.render(request, "signup.html", status_code=429, error=reason) if form else JSONResponse({"detail": reason}, status_code=429)
    values, form = await owner_ui.credentials(request)
    email, password, brand = values.get("email", "").strip(), values.get("password", ""), values.get("brand", "").strip()
    fields = {}
    if not valid_registration_email(email):
        fields["email"] = "Enter a valid email"
    if not 8 <= len(password) <= 256:
        fields["password"] = "Use 8 to 256 characters"
    if (form and "brand" in values and not brand) or len(brand) > 128:
        fields["brand"] = "Enter a brand name of up to 128 characters"
    if fields:
        if form:
            return owner_ui.render(request, "signup.html", status_code=422, email=email[:254], brand=brand[:128], fields=fields)
        return JSONResponse({"detail": next(iter(fields.values()))}, status_code=422)
    try:
        token = await run_in_threadpool(begin_registration, email, password, brand, _client_ip(request))
    except RegistrationError as exc:
        if form:
            return owner_ui.render(request, "signup.html", status_code=exc.status, email=email, brand=brand, error=str(exc))
        return JSONResponse({"detail": str(exc)}, status_code=exc.status, headers={"cache-control": "no-store"})
    return signup_result(request, token, form)


@router.post("/logout")
async def logout(request: Request):
    from identity.security_sessions import revoke
    revoke(request.cookies.get(COOKIE_NAME), "owner")
    target = "/"
    if owner_ui.has_form_body(request):
        next_page = (await request.form()).get("next")
        target = {"/signup": "/signup", "/login": "/login?signed_out=1"}.get(next_page, "/")
    response = RedirectResponse(target, status_code=303, headers={"cache-control": "no-store"})
    response.delete_cookie(COOKIE_NAME, path="/")
    response.delete_cookie("d2c_csrf", path="/")
    return response


@router.get("/app", response_class=RedirectResponse, status_code=303)
def app_home(request: Request):
    _require(request)
    from gateway.routers.onboarding import merchant_entry
    return merchant_entry(request)


@router.get("/app/inbox", response_class=HTMLResponse)
def inbox(request: Request):
    """The page is filled by the desk API, which takes the tenant from the owner session."""
    _require(request)
    account = owner_ui.account_context(request)
    if account is None:
        return RedirectResponse(owner_ui.login_location("/app/inbox", expired=True), status_code=303)
    return owner_ui.render(request, "inbox.html", section="inbox", shell=account)


@router.get("/app/cases/{case_id}", response_class=HTMLResponse)
def case_page(request: Request, case_id: str):
    tenant = _require(request)
    try:
        timeline = case_timeline(case_id, tenant)
    except IntelligenceError:
        return _render(
            request,
            "case.html",
            section="inbox",
            case_id=case_id,
            items=[],
            error="Case not found",
            workflow_status=None,
            order_id=None,
            auth_level="—",
            missing_inputs="",
            run_id=None,
            task_id=None,
        )
    with SessionLocal() as db:
        case = db.get(CaseRow, case_id)
        task = db.execute(
            select(HumanTaskRow)
            .where(HumanTaskRow.case_id == case_id)
            .where(HumanTaskRow.tenant_id == tenant)
            .where(HumanTaskRow.status == "pending")
        ).scalars().first()
        task_id = None if task is None else task.id
    run_id = None
    for item in timeline["items"]:
        if item.get("kind") == "workflow":
            run_id = item.get("ref")
    status = None if case is None else case.status
    workflow_status = status
    for item in reversed(timeline["items"]):
        data = item.get("data") or {}
        if item.get("kind") == "workflow" and data.get("status"):
            workflow_status = data["status"]
            break
    missing = ""
    if case is not None:
        missing = ", ".join(str(item) for item in (case.missing_inputs or []))
    return _render(
        request,
        "case.html",
        section="inbox",
        case_id=case_id,
        items=timeline["items"],
        workflow_status=workflow_status,
        order_id=None if case is None else case.order_id,
        auth_level=None if case is None else case.auth_level,
        missing_inputs=missing,
        run_id=run_id,
        task_id=task_id,
    )


@router.get("/app/approvals", response_class=HTMLResponse)
def approvals_page(request: Request):
    tenant = _require(request)
    return _render(
        request,
        "approvals.html",
        section="approvals",
        approvals=list_tasks(tenant_id=tenant, status="pending"),
        notice=request.query_params.get("notice"),
    )


def _decide(request: Request, task_id: str, kind: str, note: str | None):
    tenant = _require(request)
    try:
        if kind == "approve":
            approve_task(task_id, tenant_id=tenant, actor_id="owner", note=note)
            notice = "Approved"
        else:
            if not (note or "").strip():
                return RedirectResponse("/app/approvals?error=Reject+note+is+required", status_code=303)
            reject_task(task_id, tenant_id=tenant, actor_id="owner", note=note.strip())
            notice = "Rejected"
    except ApprovalError as exc:
        notice = exc.detail
    return RedirectResponse(f"/app/approvals?notice={notice.replace(' ', '+')}", status_code=303)


@router.post("/app/approvals/{task_id}/approve")
def approve_from_app(request: Request, task_id: str):
    return _decide(request, task_id, "approve", None)


@router.post("/app/approvals/{task_id}/reject")
def reject_from_app(request: Request, task_id: str, note: str = Form("")):
    return _decide(request, task_id, "reject", note)


def _console(request: Request, tenant: str, template: str, section: str, **context) -> HTMLResponse:
    """A page in the console shell, with the same setup state and store badge as Home."""
    from controlplane.profile import setup as setup_state
    from controlplane.tenant_context import use_tenant
    from gateway.routers.onboarding import _account, stored_profile

    with use_tenant(tenant), SessionLocal() as db:
        state = setup_state(db, tenant)
        progress = stored_profile(db, tenant)[0].get("setup_progress") or {}
    shell = _account(request)
    if shell["state"] != "paused":
        shell["state"] = "live" if state.policy_active else "unavailable"
        shell["state_label"] = "Policy assistant enabled" if state.policy_active else "Not active"
    context.setdefault("error", request.query_params.get("error"))
    return owner_ui.render(
        request, template, shell=shell, section=section, setup=state,
        test_outdated=bool(progress.get("test_accepted")) and not state.test_accepted,
        **context,
    )


@router.get("/app/sandbox", response_class=HTMLResponse)
def sandbox_page(request: Request):
    tenant = _require(request)
    row = tenant_record(tenant)
    return _console(request, tenant, "test.html", "test",
                    passed=bool(row and row.sandbox_passed_at), steps=None)


async def _owner_turn(request: Request, tenant: str, message: str) -> dict:
    from controlplane.provenance import test_conversation
    with test_conversation():
        session = create_customer_session(tenant, "sandbox")
    return await run_product_chat(
        request,
        tenant_id=tenant,
        customer_ref="sandbox",
        test_mode=True,
        message=message,
        session_cookie=session.id,
        force_mock=True,
    )


@router.post("/app/sandbox/send", response_class=HTMLResponse)
async def sandbox_send(request: Request, message: str = Form(...)):
    tenant = _require(request)
    turn = await _owner_turn(request, tenant, message)
    row = tenant_record(tenant)
    return _render(
        request,
        "sandbox.html",
        section="sandbox",
        passed=bool(row and row.sandbox_passed_at),
        turn={"message": message, "response": turn.get("response") or turn.get("error") or ""},
        steps=None,
        citations=", ".join(str(item) for item in (turn.get("citations") or [])),
        workflow_status=turn.get("workflow_status") or "",
        missing=", ".join(str(item) for item in (turn.get("missing_inputs") or [])),
        tools=_tool_names(turn),
    )


@router.post("/app/sandbox/run", response_class=HTMLResponse)
async def sandbox_script(request: Request):
    tenant = _require(request)
    turns = []
    for step in STEPS:
        turns.append(await _owner_turn(request, tenant, step["message"]))
    report = judge(turns)
    if report["passed"]:
        from controlplane.keys import mark_sandbox_passed

        mark_sandbox_passed(tenant)
    row = tenant_record(tenant)
    return _console(
        request, tenant, "test.html", "test",
        passed=bool(row and row.sandbox_passed_at),
        steps=report["steps"],
        error=None if report["passed"] else "Sandbox did not pass",
    )


def _tool_names(turn: dict) -> list[str]:
    names: list[str] = []
    raw = turn.get("tools_used") or turn.get("tool_calls") or []
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, str) and item:
                names.append(item)
            elif isinstance(item, dict):
                label = item.get("name") or item.get("tool") or ""
                if label:
                    names.append(str(label))
    status = turn.get("workflow_status") or ""
    if status:
        names.append(f"workflow refund → {status}")
    return names


@router.post("/app/sandbox/voice")
async def sandbox_voice(request: Request):
    """Voice is another client of the same chat turn. The browser sends the transcript."""
    tenant = _require(request)
    body = await request.json()
    message = str(body.get("message") or "").strip()
    if not message:
        return JSONResponse({"detail": "message is required"}, status_code=400)
    turn = await _owner_turn(request, tenant, message)
    return JSONResponse(
        {
            "message": message,
            "response": turn.get("response") or turn.get("error") or "",
            "workflow_status": turn.get("workflow_status") or "",
            "citations": turn.get("citations") or [],
            "missing_inputs": turn.get("missing_inputs") or [],
            "case_id": turn.get("case_id") or "",
            "tools": _tool_names(turn),
        }
    )


@router.get("/app/knowledge/legacy", response_class=HTMLResponse)
def knowledge_page(request: Request):
    tenant = _require(request)
    return _render(
        request,
        "knowledge.html",
        section="knowledge",
        documents=list_documents(tenant),
        uploads_open=uploads_allowed(tenant),
        tenant=tenant,
    )


@router.post("/app/knowledge/upload", response_class=HTMLResponse)
async def knowledge_upload(request: Request, file: UploadFile = File(...)):
    tenant = _require(request)
    from controlplane.knowledge import MAX_PDF_BYTES
    data = await file.read(MAX_PDF_BYTES + 1)
    error = None
    try:
        store_pdf(tenant, file.filename or "upload.pdf", data)
    except Exception as exc:
        error = str(exc)
    return _render(
        request,
        "knowledge.html",
        section="knowledge",
        documents=list_documents(tenant),
        uploads_open=uploads_allowed(tenant),
        tenant=tenant,
        error=error,
    )


@router.post("/app/knowledge/{snapshot_id}/delete")
def knowledge_delete(request: Request, snapshot_id: str):
    tenant = _require(request)
    try:
        delete_snapshot(tenant, snapshot_id)
    except Exception as exc:
        return RedirectResponse(f"/app/knowledge?error={str(exc)[:180]}", status_code=303)
    return RedirectResponse("/app/knowledge", status_code=303)


@router.post("/app/knowledge/{snapshot_id}/reingest")
def knowledge_reingest(request: Request, snapshot_id: str):
    tenant = _require(request)
    try:
        reingest_snapshot(tenant, snapshot_id)
    except Exception as exc:
        return RedirectResponse(f"/app/knowledge?error={str(exc)[:180]}", status_code=303)
    return RedirectResponse("/app/knowledge", status_code=303)


@router.post("/app/knowledge/sample")
def knowledge_sample(request: Request):
    tenant = _require(request)
    try:
        use_sample_pack(tenant)
    except Exception as exc:
        return RedirectResponse(f"/app/knowledge?error={str(exc)[:180]}", status_code=303)
    return RedirectResponse("/app/knowledge", status_code=303)


@router.get("/app/connections", response_class=HTMLResponse)
def connections_page(request: Request):
    from controlplane.tenant_context import use_tenant
    from gateway.routers.onboarding import _read
    from gateway.routers.release import order_check_status

    tenant = _require(request)
    row = tenant_record(tenant)
    with use_tenant(tenant):
        requests = order_check_status(request)["items"]
    return _console(
        request, tenant, "connections.html", "connections",
        cards=list_cards(
            tenant,
            sandbox_passed=bool(row and row.sandbox_passed_at),
            live_enabled=bool(row and row.live_enabled_at),
        ),
        check=request.query_params.get("check"),
        support_email=_read(tenant)[0].get("support_email"),
        order_request=requests[0] if requests else None,
    )


@router.post("/app/connections/{provider}")
def connections_save(
    request: Request,
    provider: str,
    shop_domain: str = Form(""),
    token: str = Form(""),
):
    tenant = _require(request)
    try:
        save_connection(tenant, provider, shop_domain=shop_domain, token=token)
    except ValueError as exc:
        return _json_or_redirect(request, {"detail": str(exc)}, f"/app/connections?error={exc}", 400)
    return _json_or_redirect(request, {"ok": True, "provider": provider, "tenant_id": tenant}, "/app/connections")


@router.post("/app/connections/{provider}/test")
def connections_test(request: Request, provider: str):
    tenant = _require(request)
    result = probe_connection(tenant, provider)
    detail = result["detail"].replace(" ", "+")
    return _json_or_redirect(request, result, f"/app/connections?check={detail}")


def _key_context(request: Request, tenant: str) -> dict:
    row = tenant_record(tenant)
    keys = list_keys(tenant)
    test = next((item for item in keys if item["role"] == "widget" and item["mode"] == "test" and not item["revoked_at"]), None)
    live = next((item for item in keys if item["role"] == "widget" and item["mode"] == "live" and not item["revoked_at"]), None)
    supervisor = next((item for item in keys if item["role"] == "supervisor" and item["mode"] == "test" and not item["revoked_at"]), None)
    hook = get_endpoint(tenant) or {}
    origin = str(request.base_url).rstrip("/")
    return {
        "script_url": f"{origin}/widget.js?tenant={tenant}",
        "local": request.url.hostname in {"127.0.0.1", "localhost", "testserver"},
        "sandbox_passed": bool(row and row.sandbox_passed_at),
        "live_enabled": bool(row and row.live_enabled_at),
        "killed": bool(row and row.killed_at),
        "test_prefix": None if test is None else test["prefix"],
        "live_prefix": None if live is None else live["prefix"],
        "supervisor_prefix": None if supervisor is None else supervisor["prefix"],
        "test_secret": take_unrevealed(tenant, role="widget", mode="test"),
        "supervisor_secret": take_unrevealed(tenant, role="supervisor", mode="test"),
        "live_secret": take_unrevealed(tenant, role="widget", mode="live"),
        "webhook_url": hook.get("url") or "",
        "last_status": hook.get("last_status"),
        "last_error": hook.get("last_error"),
    }


@router.get("/app/install", response_class=HTMLResponse)
def install_page(request: Request):
    tenant = _require(request)
    return _console(request, tenant, "install.html", "install", **_key_context(request, tenant))


@router.post("/app/install/test-key")
def install_test_key(request: Request):
    tenant = _require(request)
    _row, secret = issue_key(tenant, role="widget", mode="test")
    return _json_or_redirect(
        request,
        {"ok": True, "tenant_id": tenant, "widget_key": secret},
        "/app/install",
    )


@router.post("/app/install/rotate-test-key")
def install_rotate_test_key(request: Request):
    tenant = _require(request)
    _row, secret = rotate_key(tenant, role="widget", mode="test")
    return _json_or_redirect(
        request,
        {"ok": True, "tenant_id": tenant, "widget_key": secret},
        "/app/install",
    )


@router.post("/app/install/purge")
def install_purge(request: Request, ops_password: str = Form("")):
    _require(request)
    raise HTTPException(403,"Use authorized operations lifecycle")


@router.post("/app/install/live-key")
def install_live_key(request: Request):
    tenant = _require(request)
    row = tenant_record(tenant)
    if row is None or row.sandbox_passed_at is None:
        return _json_or_redirect(
            request,
            {"detail": "Available after sandbox pass"},
            "/app/install?error=Available+after+sandbox+pass",
            403,
        )
    _issued, secret = issue_key(tenant, role="widget", mode="live")
    return _json_or_redirect(request, {"ok": True, "tenant_id": tenant, "live_key": secret}, "/app/install")


@router.post("/app/install/webhook")
def install_webhook(request: Request, url: str = Form(...)):
    tenant = _require(request)
    try:
        saved = save_endpoint(tenant, url)
    except ValueError as exc:
        return _json_or_redirect(request, {"detail": str(exc)}, f"/app/install?error={exc}", 400)
    return _json_or_redirect(request, {"ok": True, "webhook": saved}, "/app/install")


@router.post("/app/install/kill")
def install_kill(request: Request):
    tenant = _require(request)
    row = tenant_record(tenant)
    killed = not bool(row and row.killed_at)
    set_killed(tenant, killed,actor_id=__import__("identity.security_sessions",fromlist=["lookup"]).lookup(request.cookies.get("d2c_owner"),"owner")["actor_id"])
    return _json_or_redirect(request, {"ok": True, "killed": killed, "tenant_id": tenant}, "/app/install")


@router.post("/app/install/live")
def install_live(request: Request, ops_password: str = Form("")):
    _require(request)
    raise HTTPException(403,"Use authorized operations lifecycle")


def _save_intake(kind: str, email: str, note: str, tenant_id: str | None = None) -> None:
    with SessionLocal() as db:
        db.add(
            IntakeRequestRow(
                id=str(uuid.uuid4()),
                kind=kind,
                email=(email or "").strip().lower()[:256],
                tenant_id=tenant_id,
                note=(note or "").strip()[:2000],
            )
        )
        db.commit()


@router.get("/privacy", response_class=HTMLResponse)
def privacy_page(request: Request):
    return _render(request, "privacy.html")


@router.post("/privacy/delete")
def privacy_delete(request: Request, email: str = Form(...), note: str = Form("")):
    tenant = _owner(request)
    _save_intake("deletion", email, note, tenant)
    if tenant:
        queue_purge(tenant, email, note)
    return _render(request, "privacy.html", error="Deletion request received. A person will process it. Stripe is not called.")


@router.get("/terms", response_class=HTMLResponse)
def terms_page(request: Request):
    return _render(request, "terms.html")


@router.get("/pricing", include_in_schema=False)
def pricing_page():
    return RedirectResponse("/#pricing", status_code=302)


@router.get("/status", response_class=HTMLResponse)
def status_page(request: Request):
    return _render(request, "status.html")


@router.get("/support", response_class=HTMLResponse)
def support_page(request: Request):
    return _render(request, "support.html")


@router.post("/support")
def support_submit(request: Request, email: str = Form(...), note: str = Form(...)):
    _save_intake("stuck_case", email, note, _owner(request))
    return _render(request, "support.html", error="Received. This does not retry a payment.")


@router.get("/w/{tenant}", response_class=HTMLResponse)
def widget_page(request: Request, tenant: str):
    from controlplane.keys import tenant_record
    if tenant_record(tenant) is None:
        raise HTTPException(404, "brand is unavailable")
    return owner_ui.render(request, "shopper_widget.html", tenant=tenant, verify=_can_verify(tenant))


def _can_verify(tenant: str) -> bool:
    """Whether the chat offers order verification: the same gates POST /v1/customer/verification applies."""
    from controlplane.keys import tenant_tools_live
    from controlplane.settings import production
    return not production() and bool(os.getenv("SMTP_HOST")) and tenant_tools_live(tenant, key_mode="live")
