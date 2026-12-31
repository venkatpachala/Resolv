"""Phase 2 (policies) tests. No test here calls a real model or a real website."""
import json

import pytest

from resolv.knowledge import extract, fetch, store
from tests.phase1.conftest import _fresh_auth_limits, client, owner, signed_in  # noqa: F401

REFUND = """<html><head><title>Refund policy | Shop</title></head><body><nav><a href="/policies/shipping-policy">Shipping</a>
<a href="/pages/faqs">FAQs</a><a href="/products/shoe-return">Shoe</a><a href="https://other.test/refund">x</a></nav>
<script>var a="Returns within 99 days";</script><main><h1>Refund policy</h1>
<p>You can return any item within 7 days of delivery.</p><p>Items must be unused with tags.</p>
<h2>Refunds</h2><p>Refunds reach your account in five to 7 working days.</p></main></body></html>"""
FAQ = """<main><h1>FAQs</h1><p>We accept returns within 15 days.</p><p>Our leather is waxed by hand in Kanpur.</p></main>"""
SHIPPING = """<main><h1>Shipping policy</h1><p>Orders arrive in 3 to 5 working days across India.</p></main>"""
FACTS = [
    ("returns.window", "7 days from delivery", "You can return any item within 7 days of delivery."),
    ("returns.window", "15 days", "We accept returns within 15 days."),
    ("refunds.time", "5 to 7 working days", "Refunds reach your account in five to 7 working days."),
    ("shipping.time", "3 to 5 working days", "Orders arrive in 3 to 5 working days across India."),
]


@pytest.fixture(autouse=True)
def fake_model(monkeypatch):
    """Answers like the real one would, plus one invented rule that must never get through."""
    def ask(text):
        rows = [{"key": k, "value": v, "quote": q} for k, v, q in FACTS if q in text]
        return json.dumps({"rules": rows + [{"key": "cancellation.window", "value": "24 hours", "quote": "Cancel within 24 hours."}]})
    monkeypatch.setattr(extract, "ask_model", ask)
    monkeypatch.setattr(extract, "ask_judge", lambda rows: '{"wrong": []}')


@pytest.fixture(autouse=True)
def fake_site(monkeypatch):
    pages = {"/policies/refund-policy": REFUND, "/policies/shipping-policy": SHIPPING, "/pages/faqs": FAQ,
             "/": "<body><footer><a href='/pages/faqs'>FAQs</a></footer><h1>Shop</h1></body>"}
    asked = []

    def get(url):
        path = "/" + url.split("//", 1)[1].partition("/")[2]
        asked.append(url)
        if path not in pages:
            raise fetch.FetchError("shop.test answered 404.")
        return fetch.Page(url, "text/html", pages[path].encode(), "utf-8")
    monkeypatch.setattr(fetch, "get", get)
    return {"pages": pages, "asked": asked}


@pytest.fixture(autouse=True)
def run_now(monkeypatch):
    monkeypatch.setattr(store, "run_in_background", store.run_import)


@pytest.fixture
def add(signed_in):
    """Start an import and return the review page's address."""
    def _add(**form):
        files = form.pop("files", None)
        reply = signed_in.post("/app/knowledge/import", data=form, files=files, follow_redirects=False)
        assert reply.status_code == 303, reply.text
        return reply.headers["location"]
    return _add
