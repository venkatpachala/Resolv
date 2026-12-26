"""The shopper widget: the script a shop adds, the chat window it frames, and its public settings.

These are registered before the legacy app, so they replace its test widget at the same addresses.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse

from resolv import config
from resolv.web.common import render
from resolv.widget import public_config

router = APIRouter(include_in_schema=False)
_LOADER = Path(__file__).resolve().parent / "static" / "js" / "widget-loader.js"


def _not_found() -> JSONResponse:
    return JSONResponse({"detail": "brand is unavailable"}, status_code=404)


@router.get("/widget.js")
def script():
    return FileResponse(_LOADER, media_type="application/javascript",
                        headers={"cache-control": "public, max-age=300"})


@router.get("/w/{tenant}/config")
def settings(tenant: str):
    found = public_config(tenant)
    if found is None:
        return _not_found()
    return JSONResponse(found.model_dump(mode="json"), headers={"cache-control": "no-store"})


@router.get("/w/{tenant}")
def window(request: Request, tenant: str):
    if public_config(tenant) is None:
        return _not_found()
    return render(request, "shopper_widget.html", tenant=tenant, owner=None)


@router.get("/_resolv/dev/store")
def sample_store(request: Request, tenant: str = ""):
    """A stand-in shop page for trying the widget on your own computer."""
    found = public_config(tenant)
    if config.env("APP_ENV").lower() == "production" or found is None:
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    return render(request, "dev_store.html", tenant=tenant, brand=found.display_name, owner=None)
