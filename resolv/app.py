"""The Resolv app: new owner pages first, then the legacy app for everything else.

The gate checks the Resolv session on every /app page, new or legacy. For legacy pages it hands the
legacy app a fresh legacy owner pass built from that session, so the browser never holds a legacy
cookie and logging out closes the legacy pages too.
"""
from __future__ import annotations

import time
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from gateway.main import app as legacy_app
from gateway.main import lifespan as legacy_lifespan
from identity.owner_session import COOKIE_NAME as LEGACY_COOKIE, issue_owner_token
from observability.logging import log_event, new_request_id
from resolv import config, metrics  # noqa: F401  (registers auth_events_total, so /metrics shows it from start)
from resolv.auth import sessions
from resolv.models import create_tables
from resolv.web import app_routes, auth_routes
from resolv.web.common import login_redirect, render, wants_json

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
        yield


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


def _with_legacy_pass(request: Request, tenant_id: str) -> None:
    kept = [(k, v) for k, v in request.scope["headers"] if k != b"cookie"]
    cookies = [part.strip() for part in (request.headers.get("cookie") or "").split(";") if part.strip()]
    cookies = [c for c in cookies if not c.startswith(LEGACY_COOKIE + "=")]
    cookies.append(f"{LEGACY_COOKIE}={issue_owner_token(tenant_id)}")
    request.scope["headers"] = kept + [(b"cookie", "; ".join(cookies).encode())]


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
            return JSONResponse({"detail": "Sign in again"}, status_code=401)
        request.state.owner = owner
        _with_legacy_pass(request, owner.tenant_id)
    response = await call_next(request)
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
    return render(request, "error.html", status_code=500, error="Something went wrong on our side. Try again.")


app.mount("/_resolv/static", StaticFiles(directory=str(STATIC)), name="resolv-static")
app.include_router(auth_routes.router)
app.include_router(app_routes.router)
app.mount("/", legacy_app)  # everything the new app doesn't define: widget, API, older pages
