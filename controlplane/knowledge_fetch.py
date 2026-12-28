"""One public HTTPS policy page. DNS results are validated and pinned per hop.

No cookies, credentials, proxies, JavaScript execution, crawling or embeddings.
"""
import http.client
import ipaddress
import socket
import ssl
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from threading import BoundedSemaphore, Timer
from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin, urlunsplit

MAX_BYTES = 1024 * 1024
MAX_SECONDS = 12
_DNS = ThreadPoolExecutor(max_workers=4, thread_name_prefix="policy-dns")
_DNS_SLOTS = BoundedSemaphore(4)

def _resolve(host, timeout):
    if not _DNS_SLOTS.acquire(blocking=False):
        raise ValueError("Policy resolver is busy; retry later")
    def resolve():
        try:
            return socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        finally:
            _DNS_SLOTS.release()
    try:
        return _DNS.submit(resolve).result(timeout=max(0.1, timeout))
    except FutureTimeout:
        raise ValueError("Policy host resolution timed out") from None


def target(url, timeout=MAX_SECONDS):
    if not isinstance(url, str) or len(url) > 2048 or any(ord(c) < 33 or ord(c) == 127 for c in url):
        raise ValueError("Invalid policy URL")
    parsed = urlsplit(url if "://" in url else "https://" + url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None or parsed.password is not None:
        raise ValueError("Use a public HTTPS policy URL without credentials")
    if parsed.port not in {None, 443} or parsed.fragment:
        raise ValueError("Only HTTPS port 443 without a fragment is supported")
    host = parsed.hostname.encode("idna").decode("ascii")
    if host.endswith("."):
        host = host[:-1]
    try:
        addresses = _resolve(host, timeout)
    except OSError:
        raise ValueError("Policy host could not be resolved") from None
    def public(value):
        ip = ipaddress.ip_address(value)
        translations = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"))
        return (ip.is_global and not ip.is_multicast and not ip.is_reserved
                and not getattr(ip, "ipv4_mapped", None) and not getattr(ip, "sixtofour", None)
                and not getattr(ip, "teredo", None)
                and not any(ip.version == network.version and ip in network for network in translations))
    if not addresses or any(not public(item[4][0]) for item in addresses):
        raise ValueError("Private, reserved and local policy hosts are blocked")
    netloc = "[" + host + "]" if ":" in host else host
    return urlunsplit(("https", netloc, parsed.path or "/", parsed.query, "")), host, addresses[0]


_IGNORED = {"script", "style", "noscript", "iframe", "svg", "template", "nav", "header", "footer", "aside", "form", "button", "select"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip = []

    def handle_starttag(self, tag, attrs):
        if tag in _IGNORED:
            self.skip.append(tag)
        if not self.skip and tag in {"p", "div", "br", "li", "h1", "h2", "h3", "section"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.skip:
            while self.skip and self.skip.pop() != tag:
                pass

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def _request(host, address, path, deadline):
    family, socktype, proto, _, sockaddr = address
    connection = http.client.HTTPSConnection(host, timeout=max(0.1, deadline-time.monotonic()), context=ssl.create_default_context())
    raw = socket.socket(family, socktype, proto)
    sockets = [raw]
    response = None
    def abort():
        try:
            sockets[0].shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        sockets[0].close()
    timer = Timer(max(0.1, deadline-time.monotonic()), abort)
    timer.daemon = True
    timer.start()
    try:
        raw.settimeout(max(0.1, deadline-time.monotonic()))
        raw.connect(sockaddr)  # Pinned validated address; TLS still checks original host/SNI.
        raw.settimeout(max(0.1, deadline-time.monotonic()))
        transport = connection._context.wrap_socket(raw, server_hostname=host)
        sockets[0] = transport
        connection.sock = transport
        transport.settimeout(max(0.1, deadline-time.monotonic()))
        connection.request("GET", path, headers={"Accept": "text/html,text/plain", "Accept-Encoding": "identity", "User-Agent": "Resolv-Policy-Import/1"})
        transport.settimeout(max(0.1, deadline-time.monotonic()))
        response = connection.getresponse()
        headers = {key.lower(): value for key, value in response.getheaders()}
        if response.status in {301, 302, 303, 307, 308}:
            return response.status, headers, b""
        if response.status != 200:
            raise ValueError("Policy page did not return HTTP 200")
        if headers.get("content-encoding", "identity").lower() not in {"", "identity"}:
            raise ValueError("Compressed policy responses are unsupported")
        declared = headers.get("content-length")
        if declared is not None and (not declared.isascii() or not declared.isdigit()):
            raise ValueError("Policy page has an invalid response length")
        expected = int(declared) if declared is not None else None
        if expected is not None and expected > MAX_BYTES:
            raise ValueError("Policy page exceeds 1 MB")
        body = bytearray()
        while len(body) <= MAX_BYTES:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ValueError("Policy import exceeded its time limit")
            transport.settimeout(remaining)
            part = response.read1(min(16384, MAX_BYTES + 1 - len(body)))
            if not part:
                break
            body.extend(part)
        if len(body) > MAX_BYTES:
            raise ValueError("Policy page exceeds 1 MB")
        if expected is not None and len(body) != expected:
            raise ValueError("Policy page response was incomplete")
        return response.status, headers, bytes(body)
    finally:
        timer.cancel()
        if response is not None:
            response.close()
        connection.close()
        sockets[0].close()
        raw.close()


def fetch(url):
    deadline = time.monotonic() + MAX_SECONDS
    try:
        for hop in range(4):
            url, host, address = target(url, deadline-time.monotonic())
            if time.monotonic() >= deadline:
                raise ValueError("Policy import exceeded its time limit")
            parsed = urlsplit(url)
            status, headers, body = _request(host, address, parsed.path + ("?" + parsed.query if parsed.query else ""), deadline)
            if status in {301, 302, 303, 307, 308}:
                if hop == 3 or not headers.get("location"):
                    raise ValueError("Policy redirect limit exceeded")
                url = urljoin(url, headers["location"])
                continue
            content_type = headers.get("content-type", "").split(";", 1)[0].lower()
            if content_type not in {"text/html", "text/plain"}:
                raise ValueError("Only HTML or plain-text policy pages are supported")
            text = body.decode("utf-8-sig")
            if content_type == "text/html":
                parser = _Text()
                parser.feed(text)
                text = "".join(parser.parts)
            text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
            if not text or len(text) > 100000:
                raise ValueError("Policy page needs 1–100000 characters of readable text")
            return url, text
    except (OSError, http.client.HTTPException, UnicodeError, OverflowError):
        raise ValueError("Policy page could not be fetched safely") from None
