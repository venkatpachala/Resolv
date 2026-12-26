"""Find a store's policy pages from just its address, or read the one page the owner linked."""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List
from urllib.parse import urljoin, urlsplit

from resolv.brand.profile import clean_website
from resolv.knowledge import clean, fetch

SHOPIFY_PATHS = ["/policies/refund-policy", "/policies/shipping-policy", "/policies/contact-information", "/pages/contact"]
_WANTED = re.compile(r"refund|return|exchange|shipping|delivery|cancel|faq|help|contact|damag", re.I)
_UNWANTED = re.compile(r"/(products|collections|cart|account|blogs|search|checkout|cdn)(/|$)|login|\.(jpg|png|webp|svg)$", re.I)
MAX_PAGES = 9
MIN_TEXT = 60


def _site(host: str) -> str:
    return host.lower().removeprefix("www.")


def _read(url: str) -> dict:
    """{url, label, text, links}; a page that can't be used has an empty text and the reason in ``error``."""
    try:
        page = fetch.get(url)
        if page.kind == "application/pdf":
            text, title, links = clean.pdf(page.data), urlsplit(page.url).path.rsplit("/", 1)[-1], []
        elif page.kind in {"text/html", "application/xhtml+xml", "text/plain", ""}:
            markup = page.data.decode(page.charset, errors="replace")
            text, title, links = (clean.tidy(markup), "", []) if page.kind == "text/plain" else clean.html(markup)
        else:
            return {"url": url, "label": "", "text": "", "links": [], "error": "That link isn't a page we can read."}
    except (ValueError, LookupError) as exc:  # FetchError is a ValueError
        return {"url": url, "label": "", "text": "", "links": [], "error": str(exc)}
    path = urlsplit(page.url).path.rstrip("/")
    if path == "/password":
        return {"url": page.url, "label": "", "text": "", "links": [],
                "error": "This store is behind a password page. Turn that off in Shopify, or paste the text."}
    name = path.rsplit("/", 1)[-1].replace("-", " ").replace("_", " ").strip().capitalize()
    label = (name if path else "") or re.split(r"\s+[|–—-]\s+", title)[0].strip() or "Website"
    return {"url": page.url, "label": label[:120], "text": text, "links": links, "error": ""}


def from_link(address: str) -> List[Dict[str, str]]:
    """[{label, url, text}] for a store address or a policy link. Raises ValueError with words for the owner."""
    start = clean_website(address)
    if not start:
        raise ValueError("Enter your store address, like mybrand.com")
    first = _read(start)
    if first["error"] and not first["text"] and "password page" in first["error"]:
        raise ValueError(first["error"])
    specific = urlsplit(start).path not in {"", "/"}
    base = first["url"] if not first["error"] else start
    root = f"{urlsplit(base).scheme}://{urlsplit(base).netloc}"
    home = first if not specific else _read(root + "/")
    wanted = [root + path for path in SHOPIFY_PATHS]
    for href, words in first["links"] + home["links"]:
        try:
            link = urljoin(base, href).split("#")[0].split("?")[0]
            parts = urlsplit(link)
        except ValueError:
            continue
        if (parts.scheme in {"http", "https"} and _site(parts.netloc) == _site(urlsplit(root).netloc)
                and _WANTED.search(parts.path + " " + words) and not _UNWANTED.search(parts.path)):
            wanted.append(link)
    seen = {urlsplit(first["url"]).path.rstrip("/")} if specific and first["text"] else set()
    todo: List[str] = []
    for link in wanted:
        path = urlsplit(link).path.rstrip("/")
        if path and path not in seen:
            seen.add(path)
            todo.append(link)
    with ThreadPoolExecutor(max_workers=4) as pool:
        pages = ([first] if specific else []) + list(pool.map(_read, todo[:MAX_PAGES]))
    found, texts = [], set()
    for page in pages:
        if len(page["text"]) >= MIN_TEXT and page["text"] not in texts:
            texts.add(page["text"])
            found.append({"label": page["label"], "url": page["url"], "text": page["text"]})
    if found:
        return found
    if first["error"]:
        raise ValueError(first["error"])
    raise ValueError("We couldn't find policy pages on that site. Link the policy page itself, or paste the text.")
