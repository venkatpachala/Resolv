"""Settings read from the environment each time, so tests can change them per test."""
from __future__ import annotations

import os

SESSION_COOKIE = "resolv_session"
STATE_COOKIE = "resolv_oauth"


def env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def public_url(request) -> str:
    """The address owners and providers reach us on (https behind Cloudflare). Falls back to the request."""
    return (env("PUBLIC_APP_URL") or str(request.base_url)).rstrip("/")


def cookie_secure(request) -> bool:
    return env("COOKIE_SECURE").lower() in {"1", "true", "yes"} or request.url.scheme == "https"


def google_configured() -> bool:
    return bool(env("GOOGLE_CLIENT_ID") and env("GOOGLE_CLIENT_SECRET"))


def shopify_configured() -> bool:
    return bool(env("SHOPIFY_API_KEY") and env("SHOPIFY_API_SECRET"))


def turnstile_site_key() -> str:
    return env("TURNSTILE_SITE_KEY")
