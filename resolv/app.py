"""The Resolv app: new owner pages first, then the legacy app for everything else.

The gate checks the Resolv session on every /app page, new or legacy. For legacy pages it hands the
legacy app a fresh legacy owner pass built from that session, so the browser never holds a legacy
cookie and logging out closes the legacy pages too.
"""
from __future__ import annotations

import time
from contextlib import asynccontextmanager
from urllib.parse import quote, urlsplit

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from gateway.main import app as legacy_app
from gateway.main import lifespan as legacy_lifespan
from identity.owner_session import COOKIE_NAME as LEGACY_COOKIE, issue_owner_token
from observability.logging import log_event, new_request_id
from resolv import config, inline_worker, metrics  # noqa: F401  (metrics registers auth_events_total)
from resolv.auth import sessions
from resolv.models import create_tables
from resolv.proxy import BehindProxy
from resolv.web import app_routes, auth_routes, knowledge_routes, pages_routes, widget_routes
from resolv.web.common import login_redirect, render, wants_json
from resolv.widget import public_config

STATIC = Path(__file__).resolve().parent / "web" / "static"


def check_schema() -> None:
    """Development creates the new tables. Production (and staging, which runs in production mode)
    never changes the schema at start-up: the app login can't, by design. It only checks."""
    from controlplane.settings import production
    from resolv.models import missing_schema

    if not production():
        create_tables()
        return
    missing = missing_schema()
    if missing:
        raise RuntimeError("database setup is not finished (" + ", ".join(missing) + "). "
                           "Run: uv run --env-file .env python scripts/supabase_setup.py")


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with legacy_lifespan(legacy_app):  # legacy start-up checks and schema
        check_schema()
        if config.env("RUN_WORKER_IN_WEB") == "1":  # hosts with no separate worker process
            inline_worker.start()
        try:
            yield
        finally:
            inline_worker.stop()


app = FastAPI(title="Resolv", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
from controlplane.settings import production as _production  # noqa: E402

if not _production():
    create_tables()  # also when imported without start-up (tests, scripts)


def _is_app_path(path: str) -> bool:
    return path == "/app" or path.startswith("/app/")


def _cross_site(request: Request) -> bool:
    origin = request.headers.get("origin")
    if not origin or request.method in {"GET", "HEAD", "OPTIONS"}:
        return False
    allowed = {urlsplit(str(request.base_url)).netloc, urlsplit(config.public_url(request)).netloc}
    return urlsplit(origin).netloc not in allowed


def _log_in_again(request: Request) -> RedirectResponse:
    """Back to the page the form was on (only one of ours), by way of log in."""
    page = urlsplit(request.headers.get("referer") or "")
    target = page.path if _is_app_path(page.path) else "/app"
    return RedirectResponse("/login?next=" + quote(target, safe=""), status_code=303)


def _owner_or_none(request: Request):
    try:
        return sessions.read(request.cookies.get(config.SESSION_COOKIE))
    except Exception:  # an error page must still render when the database is the thing that broke
        return None


def _is_missing_page(request: Request, response) -> bool:
    """A browser asking for a page that isn't there. API callers keep their JSON."""
    return (response.status_code == 404 and request.method == "GET" and not wants_json(request)
            and "text/html" in (request.headers.get("accept") or "")
            and response.headers.get("content-type", "").startswith("application/json")
            and not request.url.path.startswith(("/v1/", "/_resolv/static/")))


def _with_legacy_pass(request: Request, tenant_id: str) -> None:
    kept = [(k, v) for k, v in request.scope["headers"] if k != b"cookie"]
    cookies = [part.strip() for part in (request.headers.get("cookie") or "").split(";") if part.strip()]
    cookies = [c for c in cookies if not c.startswith(LEGACY_COOKIE + "=")]
    cookies.append(f"{LEGACY_COOKIE}={issue_owner_token(tenant_id)}")
    request.scope["headers"] = kept + [(b"cookie", "; ".join(cookies).encode())]


@app.middleware("http")
async def shopper_cookie(request: Request, call_next):
    """The chat sits in a frame on the shop's own site. In production its session cookie must say so,
    or the browser never sends it back and the shopper cannot carry on after a refresh."""
    response = await call_next(request)
    path = request.url.path
    if request.method == "POST" and path.startswith("/w/") and path.endswith("/session") and _production():
        response.raw_headers = [
            (name, _for_a_frame(value)) if name == b"set-cookie" and value.startswith(b"d2c_session=") else (name, value)
            for name, value in response.raw_headers]
    return response


def _for_a_frame(cookie: bytes) -> bytes:
    parts = [part.strip() for part in cookie.split(b";")]
    parts = [part for part in parts if part.split(b"=")[0].lower() not in {b"samesite", b"secure", b"partitioned"}]
    return b"; ".join(parts + [b"SameSite=None", b"Secure", b"Partitioned"])


@app.middleware("http")
async def gate(request: Request, call_next):
    started = time.perf_counter()
    request.state.request_id = request.headers.get("x-request-id") or new_request_id()
    request.state.owner = None
    if _cross_site(request):
        return JSONResponse({"detail": "cross-site request refused"}, status_code=403)
    if _is_app_path(request.url.path):
        owner = sessions.read(request.cookies.get(config.SESSION_COOKIE))
        if owner is None:
            if request.method == "GET" and not wants_json(request):
                return login_redirect(request)
            if not wants_json(request) and "text/html" in (request.headers.get("accept") or ""):
                return _log_in_again(request)  # a form sent after the session ended
            return JSONResponse({"detail": "Sign in again"}, status_code=401)
        request.state.owner = owner
        _with_legacy_pass(request, owner.tenant_id)
    response = await call_next(request)
    if _is_missing_page(request, response):
        if request.state.owner is None:
            request.state.owner = _owner_or_none(request)
        return render(request, "error.html", status_code=404, code=404)
    if _is_app_path(request.url.path) or request.url.path in {"/login", "/signup"}:
        # Back after logging in or out asks us again, so it never shows a stale or private page
        response.headers.setdefault("cache-control", "no-store")
    if _is_app_path(request.url.path) or request.url.path in {"/login", "/signup", "/logout"}:
        log_event("request", request.state.request_id, node="resolv",
                  data={"path": request.url.path, "status": response.status_code,
                        "latency_ms": int((time.perf_counter() - started) * 1000),
                        "tenant_id": request.state.owner.tenant_id if request.state.owner else None})
    return response


@app.exception_handler(500)
async def server_error(request: Request, exc: Exception):
    if wants_json(request):
        return JSONResponse({"detail": "Something went wrong. Try again."}, status_code=500)
    if getattr(request.state, "owner", None) is None:
        request.state.owner = _owner_or_none(request)
    return render(request, "error.html", status_code=500, code=500, notified=bool(config.env("SENTRY_DSN")))


def dev_error():
    """Local testing only: fail on purpose so the 500 page can be seen."""
    if config.env("APP_ENV").lower() == "production":
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    raise RuntimeError("Test error from the dev-only route")


app.add_api_route("/_resolv/dev/error", dev_error, include_in_schema=False)
app.add_api_route("/app/_dev/error", dev_error, include_in_schema=False)


app.mount("/_resolv/static", GZipMiddleware(StaticFiles(directory=str(STATIC)), minimum_size=1000), name="resolv-static")
app.include_router(auth_routes.router)
app.include_router(app_routes.router)
app.include_router(knowledge_routes.router)
app.include_router(pages_routes.router)
app.include_router(widget_routes.router)


@app.get("/", include_in_schema=False)
def landing(request: Request):
    """The public front page (v3 design). A copy of docs/product-design/v3/screens/landing.
    A logged-in owner also gets a Console button. With LANDING_WIDGET_TENANT set to a brand's id,
    that brand's chat widget is shown on the page."""
    signed_in = _owner_or_none(request) is not None
    widget = config.env("LANDING_WIDGET_TENANT")
    if widget and public_config(widget) is None:  # also keeps anything else out of the page
        widget = ""
    if not signed_in and not widget:
        return FileResponse(STATIC / "landing.html")
    page = (STATIC / "landing.html").read_text(encoding="utf-8")
    if signed_in:
        # Console becomes the clear button and "Log in" goes away. "Start free" stays, so another
        # account can be made (/signup asks first).
        page = page.replace('<a class="login" href="/app">Console</a>\n      <a class="login" href="/login">Log in</a>',
                            '<a class="pill pill-console" href="/app" data-console>Console</a>', 1)
        page = page.replace('<a href="/app">Console</a><a href="/login">Log in</a>', '<a href="/app" data-console>Console</a>', 1)
        page = page.replace("</body>", '<script src="/_resolv/static/js/console.js"></script>\n</body>', 1)
    if widget:
        page = page.replace("</body>", f'<script src="/widget.js?tenant={widget}" async></script>\n</body>', 1)
    return HTMLResponse(page, headers={"cache-control": "no-store"} if signed_in else None)


@app.get("/pricing", include_in_schema=False)
def pricing():
    """The old price page is retired. Pricing lives on the landing page."""
    return RedirectResponse("/#pricing", status_code=302)


@app.head("/health", include_in_schema=False)
async def health_head():  # uptime monitors send HEAD; GET /health (below, legacy) also checks the database
    return Response()

app.mount("/", legacy_app)  # everything the new app doesn't define: widget, API, older pages
app.add_middleware(BehindProxy)  # added last, so it runs first: every check below sees the visitor
