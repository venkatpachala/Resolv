"""The console pages from the v3 design: setup steps, test, install, inbox and the pause switch."""
from __future__ import annotations

from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, RedirectResponse

from controlplane.keys import set_killed, tenant_record
from controlplane.tenant_context import use_tenant
from resolv import config
from resolv.auth.limits import take_slot
from resolv.brand import profile, setup
from resolv.knowledge import fetch, store
from resolv.support import conversations
from resolv.web.common import body, render

router = APIRouter(prefix="/app")
ASKS_PER_HOUR = 60
QUESTIONS = {"returns": "How many days do I have to return an item?", "refunds": "How long does a refund take?",
             "shipping": "How long does delivery take?", "cancellation": "Can I cancel my order?",
             "exchange": "Can I exchange an item?", "contact": "How do I contact you?"}


def _tenant(request: Request) -> str:
    return request.state.owner.tenant_id  # never from the address or the form


def _script_url(request: Request) -> str:
    return f"{config.public_url(request)}/widget.js?tenant={_tenant(request)}"


def _snippet(request: Request) -> dict:
    url = _script_url(request)
    return {"script_url": url, "local": urlsplit(url).hostname in {"127.0.0.1", "localhost"}}


# ---- setup steps ------------------------------------------------------------------------------

def _policies_step(request: Request, **context):
    tenant = _tenant(request)
    from resolv.knowledge import sheet

    cover = setup.coverage(tenant)
    have = store.live_answers(tenant)
    missing = [r for r in sheet.RULES if r.must and r.key not in have]
    typed = {"link": profile.load(tenant)["website"].removeprefix("https://")}
    context.setdefault("tab", "paste")
    context.setdefault("reading", "")
    context.setdefault("problem", "")
    return render(request, "setup_policies.html", step=1, cover=cover, missing=missing, typed=typed,
                  pages=[p for p in store.policies(tenant) if p["kind"] == "page"], **context)


@router.get("/setup/policies")
def setup_policies(request: Request, tab: str = "paste", reading: str = ""):
    found = store.load_import(_tenant(request), reading) if reading else None
    return _policies_step(request, tab=tab if tab in {"paste", "link", "pdf"} else "paste",
                          reading=reading if found else "")


@router.get("/setup/policies/review/{import_id}")
def setup_review(request: Request, import_id: str):
    from resolv.web.knowledge_routes import review_context

    found = store.load_import(_tenant(request), import_id)
    if found is None or found["status"] == "done":
        return RedirectResponse("/app/setup/policies", status_code=303)
    if found["status"] == "failed":
        return _policies_step(request, problem=found["detail"])
    if found["status"] == "reading":
        return _policies_step(request, reading=import_id)
    return render(request, "setup_review.html", step=1, found=found, answers=None, open_keys=set(), **review_context(found))


def _chat_context(request: Request) -> dict:
    cover = setup.coverage(_tenant(request))
    asked = [QUESTIONS[c["topic"]] for c in cover if c["ok"]] or [QUESTIONS[t] for t in ("returns", "shipping", "cancellation")]
    return {"questions": asked[:3], "has_policies": bool(store.policies(_tenant(request)))}


@router.get("/setup/test")
def setup_test(request: Request):
    return render(request, "setup_test.html", step=2, tested=setup.load(_tenant(request))["tested"], **_chat_context(request))


@router.get("/setup/install")
def setup_install(request: Request):
    return render(request, "setup_install.html", step=3, **_snippet(request))


# ---- E1 test ----------------------------------------------------------------------------------

@router.get("/test")
def test_page(request: Request):
    return render(request, "test.html", section="test", **_chat_context(request))


@router.post("/test/ask")
async def ask(request: Request):
    tenant = _tenant(request)
    question = str((await body(request)).get("question") or "").strip()[:500]
    if not question:
        return JSONResponse({"detail": "Type a question first."}, status_code=400)
    if not take_slot("test-chat", tenant, ASKS_PER_HOUR, 3600):
        return JSONResponse({"detail": "That's a lot of test questions. Wait an hour."}, status_code=429)
    from controlplane.turns import run_product_chat
    from identity.session import create_customer_session
    from rag.managed import TenantRetriever

    try:
        with use_tenant(tenant):
            session = create_customer_session(tenant, conversations.TEST_CUSTOMER)
            turn = await run_product_chat(request, tenant_id=tenant, customer_ref=conversations.TEST_CUSTOMER,
                                          message=question, session_cookie=session.id, force_mock=True)
            found = await run_in_threadpool(TenantRetriever().retrieve, question, final_k=3,
                                            metadata_filter={"tenant_id": tenant})
    except Exception as exc:
        from observability.logging import get_logger

        get_logger("resolv.test").error("test question failed: %s", type(exc).__name__)
        return JSONResponse({"detail": "The test bot didn't respond."}, status_code=502)
    setup.save(tenant, tested=True)
    passages = [{"source": d.metadata.get("source", ""), "text": d.page_content[:500]} for d in found]
    return JSONResponse({"answer": turn.get("response") or "No answer.", "passages": passages})


# ---- E2 install -------------------------------------------------------------------------------

@router.get("/install")
def install_page(request: Request):
    tenant = _tenant(request)
    return render(request, "install.html", section="install", installed=setup.load(tenant)["installed"],
                  colour=profile.load(tenant)["colour"], **_snippet(request))


def _find_widget(website: str, tenant: str) -> tuple[bool, str]:
    try:
        page = fetch.get(website)
    except ValueError as exc:
        return False, str(exc)
    found = f"widget.js?tenant={tenant}" in page.data.decode(page.charset, errors="replace")
    return found, "" if found else "Check: snippet saved · theme published · browser cache cleared"


@router.post("/install/check")
async def install_check(request: Request):
    tenant = _tenant(request)
    website = profile.load(tenant)["website"]
    if not website:
        return JSONResponse({"found": False, "title": "Add your website first.", "detail": "Settings › Brand & widget"})
    if not take_slot("install-check", tenant, 30, 3600):
        return JSONResponse({"found": False, "title": "Too many checks.", "detail": "Wait an hour, then try again."})
    found, detail = await run_in_threadpool(_find_widget, website, tenant)
    if found:
        setup.save(tenant, installed=True)
    host = urlsplit(website).netloc
    return JSONResponse({"found": found, "detail": detail or website,
                         "title": f"Detected on {host}" if found else f"We didn't find the widget on {host}."})


# ---- C2 to C5 inbox ---------------------------------------------------------------------------

@router.get("/inbox")
def inbox(request: Request, tab: str = "needs", case: str = "", q: str = "", notice: str = "", undo: str = ""):
    tenant = _tenant(request)
    found = conversations.cases(tenant)
    chosen = next((c for c in found if c["id"] == case), None)
    if chosen:
        tab = chosen["bucket"]
    tab = tab if tab in {"needs", "bot", "resolved"} else "needs"
    term = q.strip().lower()
    rows = [c for c in found if (term in f"{c['who']} {c['order']} {c['title']}".lower() if term else c["bucket"] == tab)]
    chosen = chosen or (rows[0] if rows else None)
    return render(request, "inbox.html", section="inbox", tab=tab, q=q, rows=rows, case=chosen,
                  thread=conversations.messages(tenant, chosen["id"]) if chosen else [],
                  counts={"needs": sum(c["bucket"] == "needs" for c in found)}, notice=notice, undo=undo)


@router.post("/inbox/{case_id}/{action}")
def inbox_action(request: Request, case_id: str, action: str):
    if action not in {"resolve", "reopen"} or not conversations.set_resolved(_tenant(request), case_id, action == "resolve"):
        return render(request, "error.html", status_code=404, code=404)
    notice = f"resolved&undo={case_id}" if action == "resolve" else f"reopened&case={case_id}"
    return RedirectResponse(f"/app/inbox?notice={notice}", status_code=303)


# ---- G1 pause ---------------------------------------------------------------------------------

@router.post("/bot/{action}")
def bot_switch(request: Request, action: str):
    tenant = _tenant(request)
    record = tenant_record(tenant)
    if action in {"pause", "resume"} and not (record and record.purge_requested_at):
        with use_tenant(tenant):
            set_killed(tenant, action == "pause")
    return RedirectResponse("/app", status_code=303)
