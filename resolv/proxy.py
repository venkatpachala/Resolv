"""Behind a hosting proxy (Render, Cloudflare) every request arrives from the proxy's address. With
CLIENT_IP_HEADER set, take the visitor's address from that header, so rate limits and lockouts count
people and not the proxy. Set it only where the proxy always overwrites the header."""
from __future__ import annotations

import ipaddress

from resolv.config import env


class BehindProxy:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        header = env("CLIENT_IP_HEADER").lower()
        if header and scope["type"] in {"http", "websocket"}:
            headers = dict(scope["headers"])
            try:
                address = str(ipaddress.ip_address(headers.get(header.encode(), b"").decode().strip()))
                scope["client"] = (address, 0)
            except (ValueError, UnicodeDecodeError):
                pass
            if headers.get(b"x-forwarded-proto") == b"https":
                scope["scheme"] = "wss" if scope["type"] == "websocket" else "https"
        await self.app(scope, receive, send)
