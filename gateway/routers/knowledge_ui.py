"""V3 presentation over canonical, tenant-scoped knowledge services."""
from contextlib import asynccontextmanager

from fastapi import APIRouter, HTTPException, Request
from fastapi.routing import APIRoute
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from controlplane import knowledge, knowledge_review
from controlplane.knowledge_versions import VersionConflict, restore, deactivate
from controlplane.shared_limits import allow
from gateway import owner_ui
from gateway.routers.onboarding import _account, _tenant, _read, next_path

class KnowledgeRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()
        async def handle(request):
            try:
                return await handler(request)
            except HTTPException as exc:
                if exc.status_code != 409 or "application/json" in request.headers.get("accept", ""):
                    raise
                form = await request.form()
                submitted = form.get("body", "")
                return owner_ui.render(request, "knowledge_conflict.html", status_code=409,
                    shell=_account(request), section="knowledge", problem=str(exc.detail),
                    submitted=submitted if isinstance(submitted, str) else "")
        return handle


router = APIRouter(tags=["merchant-knowledge"], route_class=KnowledgeRoute)


def _render(request, template, *, status=200, **values):
    return owner_ui.render(request, template, status_code=status, shell=_account(request), section="knowledge", **values)


def _go(path):
    return RedirectResponse(path, status_code=303, headers={"cache-control": "no-store"})


def _call(fn):
    try:
        return fn()
    except LookupError:
        raise HTTPException(404, "Policy or import not found") from None
    except VersionConflict as exc:
        raise HTTPException(409, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except RuntimeError:
        raise HTTPException(422, "Policy processing failed; existing published knowledge is unchanged") from None


async def _form(request):
    length = request.headers.get("content-length", "")
    if not length.isdigit() or int(length) > knowledge.MAX_PDF_BYTES + 65536:
        raise HTTPException(413, "A bounded upload of at most 8 MB is required")
    if request.headers.get("content-type", "").split(";", 1)[0] not in {"application/x-www-form-urlencoded", "multipart/form-data"}:
        raise HTTPException(415, "Expected a native form")
    from security.browser import knowledge_form_part_limit
    content_type = request.headers.get("content-type", "").split(";", 1)[0]
    return await request.form(max_files=1, max_fields=20, max_part_size=knowledge_form_part_limit(content_type))


@asynccontextmanager
async def _opened_form(request):
    form = await _form(request)
    try:
        yield form
    finally:
        await form.close()


def _value(form, name, default=""):
    values = form.getlist(name)
    if len(values) > 1 or (values and not isinstance(values[0], str)):
        raise HTTPException(422, "Invalid form field")
    return values[0] if values else default


def _revision(form):
    raw = _value(form, "expected_revision")
    if not raw.isascii() or not raw.isdigit() or not 1 <= len(raw) <= 10 or int(raw) < 1:
        raise HTTPException(409, "Reload the policy before saving")
    return int(raw)


def _add(request, tenant, *, tab="paste", setup=False, problem="", status=200):
    profile, state = _read(tenant)
    return _render(request, "setup_policies.html" if setup else "knowledge_add.html", status=status,
                   tab=tab, step=1 if setup else -1, setup=state, typed={"link": profile.get("website_url", "")},
                   has_policies=state.policies_available, problem=problem)


@router.get("/app/knowledge", response_class=HTMLResponse)
def listing(request: Request, view: str = "policies"):
    tenant = _tenant(request)
    policies = knowledge_review.inventory(tenant)
    return _render(request, "knowledge.html", policies=policies,
                   view=view if view in {"policies", "coverage", "unanswered"} else "policies",
                   coverage=knowledge_review.coverage(tenant))


@router.get("/app/knowledge/add", response_class=HTMLResponse)
def add(request: Request, tab: str = "paste"):
    return _add(request, _tenant(request), tab=tab if tab in {"paste", "pdf", "link"} else "paste")


@router.get("/app/setup/policies", response_class=HTMLResponse)
def setup_policies(request: Request, tab: str = "paste"):
    tenant = _tenant(request)
    _, state = _read(tenant)
    if not state.profile_saved:
        return _go(next_path(state))
    return _add(request, tenant, tab=tab if tab in {"paste", "pdf", "link"} else "paste", setup=True)


@router.post("/app/knowledge/import", response_class=HTMLResponse)
async def start(request: Request):
    tenant = _tenant(request)
    form = await _form(request)
    kind = _value(form, "kind", "paste")
    setup = _value(form, "flow") == "setup"
    if not allow("knowledge-import:" + tenant, 20, 3600):
        raise HTTPException(429, "Import limit reached; retry later")
    try:
        title = _value(form, "name", "Policy").strip() or "Policy"
        category = _value(form, "category", "other")
        if category not in {"returns", "refunds", "shipping", "cancellation", "exchange", "other"}:
            raise ValueError("Invalid policy category")
        document_id = _value(form, "document_id") or None
        revision = _revision(form) if document_id else None
        if kind == "paste":
            text = _value(form, "text") or "\n\n".join(
                key.title() + "\n" + _value(form, "text_" + key) for key in
                ("returns", "shipping", "cancellation", "exchange", "contact", "other") if _value(form, "text_" + key).strip())
            result = await run_in_threadpool(lambda: knowledge.store_text(tenant, title, category, text,
                draft=True, document_id=document_id, expected_revision=revision))
        elif kind == "pdf":
            upload = form.get("file")
            if upload is None or isinstance(upload, str):
                raise ValueError("Choose a PDF")
            data = await upload.read(knowledge.MAX_PDF_BYTES + 1)
            result = await run_in_threadpool(lambda: knowledge.store_pdf(tenant, upload.filename or "policy.pdf", data,
                draft=True, document_id=document_id, expected_revision=revision))
        elif kind == "link" and not document_id:
            from controlplane.knowledge_fetch import fetch
            url, text = await run_in_threadpool(fetch, _value(form, "link"))
            result = await run_in_threadpool(lambda: knowledge.store_text(tenant, title, category, text, draft=True, source_url=url))
        else:
            raise ValueError("Choose text, PDF or a public policy page")
    except VersionConflict as exc:
        raise HTTPException(409, str(exc)) from None
    except LookupError:
        raise HTTPException(404, "Policy not found") from None
    except (ValueError, RuntimeError) as exc:
        # Never reflect parser/driver errors or fetched HTML into an error page.
        problem = str(exc) if isinstance(exc, ValueError) else "PDF processing failed; upload a readable text PDF"
        return _add(request, tenant, tab=kind if kind in {"paste", "pdf", "link"} else "paste", setup=setup, problem=problem, status=422)
    finally:
        await form.close()
    return _go("/app/knowledge/review/" + result["id"] + ("?flow=setup" if setup else ""))


@router.get("/app/knowledge/import/{identity}")
def import_status(identity: str, request: Request):
    result = _call(lambda: knowledge_review.review(_tenant(request), identity))
    return JSONResponse({key: result[key] for key in ("id", "status", "document_id", "sha256")}, headers={"cache-control": "no-store"})


@router.get("/app/knowledge/review/{identity}", response_class=HTMLResponse)
def review(identity: str, request: Request, flow: str = ""):
    tenant = _tenant(request)
    result = _call(lambda: knowledge_review.review(tenant, identity))
    return _render(request, "setup_review.html" if flow == "setup" else "knowledge_review.html",
                   draft=result, step=1, flow="setup" if flow == "setup" else "")


@router.post("/app/knowledge/review/{identity}/confirm")
async def confirm(identity: str, request: Request):
    tenant = _tenant(request)
    async with _opened_form(request) as form:
        revision = _revision(form)
        result = await run_in_threadpool(lambda: _call(lambda: knowledge_review.confirm(tenant, identity, revision)))
        flow = _value(form, "flow")
    return _go("/app/setup/policies" if flow == "setup" else "/app/knowledge/policy/" + result["document_id"])


@router.post("/app/knowledge/review/{identity}/cancel")
async def cancel(identity: str, request: Request):
    tenant = _tenant(request)
    async with _opened_form(request) as form:
        await run_in_threadpool(lambda: _call(lambda: knowledge_review.cancel(tenant, identity)))
        flow = _value(form, "flow")
    return _go("/app/setup/policies" if flow == "setup" else "/app/knowledge")


@router.get("/app/knowledge/policy/{identity}", response_class=HTMLResponse)
def policy(identity: str, request: Request, history: bool = False):
    result = _call(lambda: knowledge_review.policy(_tenant(request), identity))
    return _render(request, "knowledge_policy.html", policy=result, body=result["body"], history=history)


@router.post("/app/knowledge/policy/{identity}")
async def edit(identity: str, request: Request):
    tenant = _tenant(request)
    async with _opened_form(request) as form:
        revision, body = _revision(form), _value(form, "body")
        current = await run_in_threadpool(lambda: _call(lambda: knowledge_review.policy(tenant, identity)))
        result = await run_in_threadpool(lambda: _call(lambda: knowledge.store_text(tenant, current["title"], current["category"], body,
            document_id=identity, expected_revision=revision, draft=True)))
    return _go("/app/knowledge/review/" + result["id"])


@router.post("/app/knowledge/policy/{identity}/delete")
async def remove(identity: str, request: Request):
    tenant = _tenant(request)
    async with _opened_form(request) as form:
        revision = _revision(form)
        await run_in_threadpool(lambda: _call(lambda: deactivate(tenant, identity, revision)))
    return _go("/app/knowledge/policy/" + identity + "?history=1")


@router.post("/app/knowledge/policy/{identity}/restore/{version_id}")
async def undo(identity: str, version_id: str, request: Request):
    tenant = _tenant(request)
    async with _opened_form(request) as form:
        revision = _revision(form)
        await run_in_threadpool(lambda: _call(lambda: restore(tenant, identity, version_id, revision)))
    return _go("/app/knowledge/policy/" + identity + "?history=1")


@router.get("/v1/desk/knowledge/coverage")
def coverage(request: Request):
    from gateway.routers.desk import staff
    principal = staff(request)
    return JSONResponse(knowledge_review.coverage(principal.tenant_id), headers={"cache-control": "no-store"})
