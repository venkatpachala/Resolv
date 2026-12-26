"""Shared web helpers: templates, JSON-or-HTML replies, the session cookie, safe return-to."""
from __future__ import annotations

from pathlib import Path
from typing import Optional
from urllib.parse import quote, urlsplit

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from observability.logging import log_event
from resolv import config
from resolv.auth import sessions

templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))
HOME = "/app"


def _assets_version() -> str:
    """Changes whenever a stylesheet or script does, so browsers never mix an old one with a new page."""
    files = (Path(__file__).resolve().parent / "static").rglob("*.*")
    return format(int(max(f.stat().st_mtime for f in files if f.suffix in {".css", ".js"})), "x")


templates.env.globals["assets"] = _assets_version()


def wants_json(request: Request) -> bool:
    kind = (request.headers.get("content-type") or "").lower()
    accept = (request.headers.get("accept") or "").lower()
    return "application/json" in kind or "application/json" in accept


async def body(request: Request) -> dict:
    if "application/json" in (request.headers.get("content-type") or "").lower():
        try:
            data = await request.json()
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}
    form = await request.form()
    return {key: str(value) for key, value in form.items()}


def render(request: Request, template: str, status_code: int = 200, **context) -> HTMLResponse:
    context.setdefault("owner", getattr(request.state, "owner", None))
    context.setdefault("turnstile_site_key", config.turnstile_site_key())
    context.setdefault("google_on", config.google_configured())
    if context["owner"] is not None:
        from resolv.web.shell import shell

        context.setdefault("shell", shell(context["owner"]))
    return templates.TemplateResponse(request, template, {"request": request, **context}, status_code=status_code)


def reply(request: Request, *, status: int, detail: str, template: str = "", **context):
    """An error the owner can act on: JSON for the web app, the page again (values kept) for a form."""
    if wants_json(request) or not template:
        return JSONResponse({"detail": detail, **{k: v for k, v in context.items() if k == "fields"}}, status_code=status)
    return render(request, template, status_code=status, error=detail, **context)


def safe_next(value: Optional[str]) -> str:
    """Only a path inside the owner app; anything else (other sites, //host, \\host, schemes) goes home."""
    value = (value or "").strip()
    if not value.startswith("/") or value.startswith("//") or "\\" in value or "\n" in value or "\r" in value:
        return HOME
    parts = urlsplit(value)
    if parts.scheme or parts.netloc:
        return HOME
    if parts.path != HOME and not parts.path.startswith(HOME + "/"):
        return HOME
    return value


def login_redirect(request: Request) -> RedirectResponse:
    target = request.url.path + (("?" + request.url.query) if request.url.query else "")
    return RedirectResponse("/login?next=" + quote(target, safe=""), status_code=303)


def set_session(response, request: Request, token: str):
    response.set_cookie(config.SESSION_COOKIE, token, httponly=True, samesite="lax", path="/",
                        secure=config.cookie_secure(request), max_age=sessions.TTL_SECONDS)
    return response


def clear_session(response):
    response.delete_cookie(config.SESSION_COOKIE, path="/")
    response.delete_cookie("d2c_owner", path="/")  # an old cookie from the legacy console, if any
    return response


def auth_event(request: Request, kind: str, outcome: str, **data) -> None:
    """One sign-in event: a log line (follow it with the request id) and the auth_events_total counter."""
    from resolv.metrics import count

    log_event("auth_event", getattr(request.state, "request_id", ""), node="auth",
              data={"kind": kind, "outcome": outcome, **data})
    count(kind, outcome)
