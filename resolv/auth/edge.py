"""Cloudflare edge (Part 3): the real client address and the Turnstile bot check.

Behind Cloudflare the browser's address arrives in ``CF-Connecting-IP``. It is believed only when
the request itself comes from a proxy listed in ``TRUSTED_PROXY_IPS`` (addresses or CIDR ranges,
comma separated); otherwise the peer address is used. ``X-Forwarded-For`` is never trusted.
"""
from __future__ import annotations

import ipaddress

import httpx

from resolv.config import env

SITEVERIFY = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def _trusted(peer: str) -> bool:
    for item in (part.strip() for part in env("TRUSTED_PROXY_IPS").split(",")):
        if not item:
            continue
        if item == peer:
            return True
        try:
            if ipaddress.ip_address(peer) in ipaddress.ip_network(item, strict=False):
                return True
        except ValueError:
            continue
    return False


def client_ip(request) -> str:
    peer = request.client.host if request.client else "unknown"
    if _trusted(peer):
        forwarded = (request.headers.get("cf-connecting-ip") or "").strip()
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            pass
    return peer


def turnstile_on() -> bool:
    return bool(env("TURNSTILE_SECRET_KEY"))


def verify(token: str, ip: str) -> bool:
    """Ask Cloudflare whether the widget's token is genuine. Any failure counts as no."""
    if not token:
        return False
    try:
        reply = httpx.post(SITEVERIFY, timeout=8.0, data={
            "secret": env("TURNSTILE_SECRET_KEY"), "response": token, "remoteip": ip})
        return bool(reply.json().get("success"))
    except Exception:
        return False


def turnstile_passes(form_token: str, ip: str) -> bool:
    if not turnstile_on():
        return True
    from resolv.auth import edge  # looked up at call time so tests can replace verify

    return bool(form_token) and edge.verify(form_token, ip)
