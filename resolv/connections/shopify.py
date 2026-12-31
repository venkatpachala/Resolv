"""Connect Shopify (Part 7) through a Resolv app made in the Shopify Dev Dashboard
(SHOPIFY_API_KEY / SHOPIFY_API_SECRET). The token is saved, sealed, by the legacy connection store."""
from __future__ import annotations

import hashlib
import hmac
import re
from urllib.parse import urlencode

import httpx

from resolv.config import env

SCOPES = "read_orders,read_customers"
API_VERSION = "2025-07"
_SHOP = re.compile(r"[a-z0-9][a-z0-9-]*\.myshopify\.com")


def clean_shop(value: str) -> str:
    shop = (value or "").strip().lower().removeprefix("https://").removeprefix("http://").rstrip("/")
    if not _SHOP.fullmatch(shop):
        raise ValueError("Enter your store's .myshopify.com address, like your-store.myshopify.com")
    return shop


def authorize_url(shop: str, *, redirect_uri: str, state: str) -> str:
    return f"https://{shop}/admin/oauth/authorize?" + urlencode(
        {"client_id": env("SHOPIFY_API_KEY"), "scope": SCOPES, "redirect_uri": redirect_uri, "state": state})


def hmac_ok(params: dict) -> bool:
    given = params.get("hmac", "")
    rest = {k: v for k, v in params.items() if k not in {"hmac", "signature"}}
    expected = hmac.new(env("SHOPIFY_API_SECRET").encode(), urlencode(sorted(rest.items())).encode(),
                        hashlib.sha256).hexdigest()
    return bool(given) and hmac.compare_digest(given, expected)


def exchange_code(shop: str, code: str) -> str:
    reply = httpx.post(f"https://{shop}/admin/oauth/access_token", timeout=10.0, json={
        "client_id": env("SHOPIFY_API_KEY"), "client_secret": env("SHOPIFY_API_SECRET"), "code": code})
    token = reply.json().get("access_token") if reply.status_code == 200 else None
    if not token:
        raise ValueError("Shopify did not complete the connection")
    return token


def check(shop: str, token: str) -> dict:
    """Read-only call: the shop's name. Used by "Test connection"."""
    try:
        reply = httpx.post(f"https://{shop}/admin/api/{API_VERSION}/graphql.json", timeout=10.0,
                           headers={"X-Shopify-Access-Token": token}, json={"query": "{ shop { name } }"})
        name = reply.json()["data"]["shop"]["name"]
        return {"ok": True, "detail": f"Connected to {name}"}
    except Exception:
        return {"ok": False, "detail": "Shopify did not answer. Reconnect the store."}
