"""Phase 2 owner pages: add policies (B2), check the rules found, and the Knowledge page (D1 to D4).

The old PDF page's own actions (/app/knowledge/<snapshot>/delete and so on) still work underneath.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, RedirectResponse

from resolv.auth.limits import take_slot
from resolv.brand import profile, setup
from resolv.support import conversations
from resolv.knowledge import clean, sheet, store
from resolv.web.common import render, reply, wants_json

router = APIRouter(prefix="/app/knowledge")
IMPORTS_PER_HOUR = 20
PASTE_MAX = 150_000


def _tenant(request: Request) -> str:
    return request.state.owner.tenant_id  # never from the address or the form


def _missing(request: Request):
    return reply(request, status=404, detail="We couldn't find that policy.", template="error.html", code=404)


def _go(location: str) -> RedirectResponse:
    return RedirectResponse(location, status_code=303)


def _add_page(request: Request, status: int = 200, tab: str = "link", error: str = "", **typed):
    if error and wants_json(request):
        return JSONResponse({"detail": error}, status_code=status)
    tenant = _tenant(request)
    typed.setdefault("link", profile.load(tenant)["website"].removeprefix("https://"))
    return render(request, "knowledge_add.html", status_code=status, section="knowledge", tab=tab, problem=error,
                  has_policies=bool(store.policies(tenant)), typed=typed)


@router.get("")
def knowledge(request: Request, notice: str = "", undo: str = "", view: str = "policies"):
    tenant = _tenant(request)
    live, older = store.policies(tenant), store.older_uploads(tenant)
    if not live and not older and not undo and view == "policies":
        return _add_page(request)
    deleted = store.policy(tenant, undo) if undo else None
    return render(request, "knowledge.html", section="knowledge", policies=live, older=older, notice=notice,
                  deleted=deleted, view=view if view in {"policies", "coverage", "unanswered"} else "policies",
                  cover=setup.coverage(tenant), rules=sheet.RULES, topics=sheet.TOPICS,
                  website=profile.load(tenant)["website"].removeprefix("https://"),
                  questions=conversations.unanswered(tenant, setup.load(tenant)["dismissed"]))


@router.get("/add")
def add(request: Request, tab: str = "link"):
    return _add_page(request, tab=tab if tab in {"link", "paste", "pdf"} else "link")


def _refuse(request: Request, flow: str, status: int, tab: str, error: str, **typed):
    if flow and not wants_json(request):
        from resolv.web.pages_routes import _policies_step

        return _policies_step(request, tab=tab, problem=error, status_code=status)
    return _add_page(request, status, tab, error, **typed)


@router.post("/import")
async def start(request: Request):
    tenant = _tenant(request)
    form = await request.form()
    kind = str(form.get("kind") or "link")
    flow = "setup" if form.get("flow") == "setup" else ""
    boxes = [(name, clean.tidy(str(form.get(f"text_{name}") or "")))
             for name in ("returns", "shipping", "cancellation", "exchange", "contact", "other")]
    link, text, sources = str(form.get("link") or "").strip(), str(form.get("text") or ""), []
    if kind == "paste":
        text = clean.tidy(text)
        sources = [{"label": "Pasted policy" if name == "other" else f"Pasted {name} policy", "url": "", "text": words}
                   for name, words in boxes if words] + ([{"label": " ".join(str(form.get("name") or "").split())[:80] or "Pasted policy", "url": "", "text": text}] if text else [])
        total = sum(len(source["text"]) for source in sources)
        if total < 40:
            return _refuse(request, flow, 400, "paste", "Paste a little more: at least a sentence or two of your policy.", text=text)
        if total > PASTE_MAX:
            return _refuse(request, flow, 400, "paste", "That's too much text for one go. Paste one policy at a time.")
    elif kind == "pdf":
        upload = form.get("file")
        if upload is None or isinstance(upload, str) or not upload.filename:
            return _refuse(request, flow, 400, "pdf", "Choose a PDF first.")
        data = await upload.read(clean.PDF_MAX_BYTES + 1)
        try:
            words = await run_in_threadpool(clean.pdf, data)
        except ValueError as exc:
            return _refuse(request, flow, 400, "pdf", str(exc))
        sources = [{"label": upload.filename[-120:], "url": "", "text": words}]
    elif not profile.clean_website(link):
        return _refuse(request, flow, 400, "link", "Enter your store address, like mybrand.com", link=link)
    if not take_slot("policy-import", tenant, IMPORTS_PER_HOUR, 3600):
        return _refuse(request, flow, 429, kind, "That's a lot of imports. Wait an hour, then try again.")
    import_id = store.start_import(tenant, link="" if sources else link, sources=sources)
    if wants_json(request):
        return JSONResponse({"ok": True, "import": import_id})
    return _go(f"/app/setup/policies?reading={import_id}" if flow else f"/app/knowledge/review/{import_id}")


def review_context(found: dict) -> dict:
    topics = []
    for topic, title in sheet.TOPICS.items():
        rules = [line for line in found["rules"] if line["topic"] == topic]
        topics.append({"title": title, "rules": [r for r in rules if r["must"] or r["state"] != "missing"],
                       "more": [r for r in rules if not r["must"] and r["state"] == "missing"]})
    ask = [line for line in found["rules"] if line["state"] == "conflict" or (line["must"] and line["state"] == "missing")]
    return {"topics": topics, "ask": ask,
            "counts": {"found": sum(r["state"] == "found" for r in found["rules"]), "ask": len(ask)}}


def _review_page(request: Request, found: dict, status: int = 200, answers: dict | None = None, open_keys=(), flow: str = ""):
    page = {"found": found, "answers": answers, "open_keys": set(open_keys), **review_context(found)}
    if flow:
        return render(request, "setup_review.html", status_code=status, step=1, **page)
    return render(request, "knowledge_review.html", status_code=status, section="knowledge", **page)


@router.get("/import/{import_id}")
def import_status(request: Request, import_id: str):
    found = store.load_import(_tenant(request), import_id)
    if found is None:
        return JSONResponse({"detail": "not found"}, status_code=404)
    return JSONResponse({"status": found["status"], "detail": found["detail"]})


@router.get("/review/{import_id}")
def review(request: Request, import_id: str):
    found = store.load_import(_tenant(request), import_id)
    if found is None:
        return _missing(request)
    if found["status"] == "done":
        return _go("/app/knowledge")
    if found["status"] == "failed":
        return _add_page(request, error=found["detail"])
    if found["status"] == "reading":
        return render(request, "knowledge_reading.html", section="knowledge", import_id=import_id)
    return _review_page(request, found)


@router.post("/review/{import_id}")
async def confirm(request: Request, import_id: str):
    tenant = _tenant(request)
    found = store.load_import(tenant, import_id)
    if found is None:
        return _missing(request)
    if found["status"] == "done":
        return _go("/app/knowledge")
    if found["status"] != "ready":
        return _go(f"/app/knowledge/review/{import_id}")
    form = await request.form()
    flow = "setup" if form.get("flow") == "setup" else ""
    answers = {}
    for line in found["rules"]:
        typed, picked = str(form.get(line["key"]) or "").strip(), str(form.get("pick:" + line["key"]) or "")
        if not typed and picked.isdigit() and int(picked) < len(line["options"]):
            typed = line["options"][int(picked)]["value"]
        answers[line["key"]] = typed
    undecided = [line["key"] for line in found["rules"] if line["state"] == "conflict" and not answers[line["key"]]]
    if undecided:
        return _review_page(request, found, 400, answers, undecided, flow)
    if not any(answers.values()):
        return _review_page(request, found, 400, answers, [line["key"] for line in found["rules"] if line["must"]], flow)
    await run_in_threadpool(store.confirm, tenant, import_id, answers)
    if not flow:
        return _go("/app/knowledge?notice=live")
    return _go("/app/setup/policies?tab=link" if any(source.get("url") for source in found["sources"]) else "/app/setup/policies")


@router.post("/answers")
async def save_answers(request: Request):
    tenant, form = _tenant(request), await request.form()
    await run_in_threadpool(store.answer, tenant, {key: str(value) for key, value in form.items() if key in sheet.BY_KEY})
    target = str(form.get("next") or "")
    return _go(target if target.startswith("/app/") else "/app/knowledge")


@router.post("/note")
async def save_note(request: Request):
    form = await request.form()
    try:
        await run_in_threadpool(store.add_note, _tenant(request), str(form.get("topic")), str(form.get("question") or ""),
                                str(form.get("answer") or ""))
    except ValueError as exc:
        return reply(request, status=400, detail=str(exc), template="error.html")
    setup_dismiss(_tenant(request), str(form.get("question") or ""))
    return _go("/app/knowledge?view=unanswered&notice=answered")


def setup_dismiss(tenant: str, question: str) -> None:
    seen = json.loads(setup.load(tenant)["dismissed"])
    setup.save(tenant, dismissed=json.dumps((seen + [question.lower()])[-500:]))


@router.post("/dismiss")
async def dismiss(request: Request):
    setup_dismiss(_tenant(request), str((await request.form()).get("question") or ""))
    return _go("/app/knowledge?view=unanswered&notice=dismissed")


@router.get("/policy/{policy_id}")
def policy_page(request: Request, policy_id: str, notice: str = "", history: str = ""):
    found = store.policy(_tenant(request), policy_id)
    if found is None:
        return _missing(request)
    return render(request, "knowledge_policy.html", section="knowledge", policy=found, notice=notice, body=found["body"], history=bool(history))


@router.post("/policy/{policy_id}")
async def policy_save(request: Request, policy_id: str):
    tenant, body = _tenant(request), str((await request.form()).get("body") or "")
    found = store.policy(tenant, policy_id)
    if found is None:
        return _missing(request)
    try:
        await run_in_threadpool(store.edit, tenant, policy_id, body)
    except ValueError as exc:
        return render(request, "knowledge_policy.html", status_code=400, section="knowledge", policy=found, body=body,
                      problem=str(exc))
    return _go(f"/app/knowledge/policy/{policy_id}?notice=saved")


@router.post("/policy/{policy_id}/restore/{number}")
def policy_restore(request: Request, policy_id: str, number: int):
    try:
        store.restore(_tenant(request), policy_id, number)
    except LookupError:
        return _missing(request)
    return _go(f"/app/knowledge/policy/{policy_id}?notice=restored")


@router.post("/policy/{policy_id}/delete")
def policy_delete(request: Request, policy_id: str):
    try:
        store.remove(_tenant(request), policy_id)
    except LookupError:
        return _missing(request)
    return _go(f"/app/knowledge?undo={policy_id}")
