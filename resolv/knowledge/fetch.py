"""Read a public web page the owner named, and nothing else: no private addresses, no odd ports, no huge pages.

The address is looked up once, checked, and that same address is then used for the connection, so a
site can't answer the check with one address and the request with another. Every redirect is checked again.
"""
from __future__ import annotations

import ipaddress
import socket
from typing import NamedTuple
from urllib.parse import urljoin, urlsplit

import httpx

MAX_BYTES = 3 * 1024 * 1024
MAX_REDIRECTS = 5
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; PolicyReader/1.0)", "Accept": "text/html,text/plain,application/pdf",
           "Accept-Language": "en", "Accept-Encoding": "gzip, deflate"}


class FetchError(ValueError):
    """The message is safe to show the owner."""


class Page(NamedTuple):
    url: str
    kind: str  # the content type
    data: bytes
    charset: str


def _public_address(host: str, port: int) -> str:
    try:
        found = {item[4][0] for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError):
        raise FetchError(f"We couldn't find {host}. Check the address.") from None
    addresses = [ipaddress.ip_address(a.split("%")[0]) for a in found]
    if not addresses or any(not a.is_global or a.is_multicast for a in addresses):
        raise FetchError("That address isn't a public website.")
    return str(sorted(addresses, key=lambda a: a.version)[0])


def get(url: str) -> Page:
    for _ in range(MAX_REDIRECTS + 1):
        parts = urlsplit(url)
        try:
            port = parts.port or (443 if parts.scheme == "https" else 80)
        except ValueError:
            raise FetchError("That isn't a web address.") from None
        host = (parts.hostname or "").lower()
        if parts.scheme not in {"http", "https"} or not host or parts.username or port not in {80, 443}:
            raise FetchError("That isn't a web address.")
        address = _public_address(host, port)
        target = f"{parts.scheme}://{f'[{address}]' if ':' in address else address}:{port}{parts.path or '/'}" + (
            f"?{parts.query}" if parts.query else "")
        try:
            with httpx.Client(timeout=httpx.Timeout(12.0, connect=6.0), trust_env=False) as client, client.stream(
                    "GET", target, headers={**HEADERS, "Host": host}, extensions={"sni_hostname": host}) as reply:
                if reply.is_redirect:
                    url = urljoin(url, reply.headers.get("location", ""))
                    continue
                if reply.status_code != 200:
                    raise FetchError(f"{host} answered {reply.status_code}.")
                data = b""
                for piece in reply.iter_bytes():
                    data += piece
                    if len(data) > MAX_BYTES:
                        raise FetchError("That page is too big to read.")
                kind = reply.headers.get("content-type", "").split(";")[0].strip().lower()
                return Page(url, kind, data, reply.charset_encoding or "utf-8")
        except httpx.HTTPError:
            raise FetchError(f"{host} didn't answer. Try again, or paste the text.") from None
    raise FetchError("That page keeps redirecting.")
