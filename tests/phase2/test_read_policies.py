"""Collect, clean, extract, check: from a store address to one honest line per question."""
import socket

import pytest

from resolv.knowledge import check, clean, collect, extract, fetch
from resolv.knowledge.sheet import RULES, read_body, topic_body

REAL_GET = fetch.get


def test_a_store_address_is_enough_to_find_the_policy_pages(fake_site):
    found = {s["label"]: s for s in collect.from_link("shop.test")}
    assert set(found) == {"Refund policy", "Shipping policy", "Faqs"}
    assert "99 days" not in found["Refund policy"]["text"]  # scripts are not policy
    assert not any("products" in url or "other.test" in url for url in fake_site["asked"])


def test_a_direct_policy_link_works_and_a_dead_site_says_why(fake_site):
    assert "Refund policy" in {s["label"] for s in collect.from_link("https://shop.test/policies/refund-policy")}
    fake_site["pages"].clear()
    with pytest.raises(ValueError, match="answered 404"):
        collect.from_link("shop.test")


def test_headings_and_lists_survive_cleaning():
    text, title, _ = clean.html("<title>T</title><main><h2>Returns</h2><ul><li>Seven days</li><li>Unused</li></ul>"
                                + "<p>" + "x " * 60 + "</p></main>")
    assert "# Returns\n" in text and "- Seven days" in text and title == "T"


def test_a_rule_without_a_real_sentence_behind_it_is_dropped():
    found = extract.rules([{"label": "P", "text": "Orders arrive in 3 to 5 working days across India."}])
    assert [r["key"] for r in found] == ["shipping.time"]


def test_a_number_the_sentence_does_not_say_is_replaced_by_the_sentence(monkeypatch):
    monkeypatch.setattr(extract, "ask_model", lambda t: '{"rules":[{"key":"returns.window","value":"30 days","quote":"Return in 7 days."}]}')
    assert extract.rules([{"label": "P", "text": "Return in 7 days."}])[0]["value"] == "Return in 7 days."


@pytest.mark.parametrize("bad", ["", "not json", "[]", '{"rules": 5}', '{"rules": [7, {"key": "x"}]}'])
def test_a_bad_model_reply_finds_nothing(monkeypatch, bad):
    monkeypatch.setattr(extract, "ask_model", lambda t: bad)
    assert extract.rules([{"label": "P", "text": "Return in 7 days."}]) == []


def _found(*rows):
    return [{"key": k, "value": v, "quote": v, "source": s} for k, v, s in rows]


def test_disagreeing_pages_become_a_question_and_agreeing_ones_do_not():
    lines = {r["key"]: r for r in check.sheet(_found(("returns.window", "7 days", "A"), ("returns.window", "15 days", "B"),
                                                     ("refunds.time", "5 days", "A"), ("refunds.time", "Within 5 days", "B"),
                                                     ("exchange.allowed", "Yes", "A"), ("exchange.allowed", "No exchanges", "B")))}
    assert lines["returns.window"]["state"] == "conflict" and len(lines["returns.window"]["options"]) == 2
    assert lines["refunds.time"]["state"] == "found"
    assert lines["exchange.allowed"]["state"] == "conflict"
    assert lines["shipping.time"]["state"] == "missing" and len(lines) == len(RULES)


def test_topic_text_can_be_read_back():
    body = topic_body({"returns.window": "7 days", "returns.cost": "Free"}, "returns", "Diwali: 30 days.")
    assert read_body(body) == ({"returns.window": "7 days", "returns.cost": "Free"}, "Diwali: 30 days.")


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.5", "169.254.169.254", "192.168.1.1", "::1", "100.64.0.1", "0.0.0.0"])
def test_private_addresses_are_refused_before_any_connection(monkeypatch, address):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", (address, 443))])
    monkeypatch.setattr(fetch.httpx, "Client", lambda *a, **k: pytest.fail("connected"))
    with pytest.raises(fetch.FetchError, match="public website"):
        REAL_GET("https://sneaky.test/")


@pytest.mark.parametrize("url", ["file:///etc/passwd", "https://shop.test:8080/", "https://a:b@shop.test/", "ftp://shop.test/"])
def test_odd_addresses_are_refused(url):
    with pytest.raises(fetch.FetchError):
        REAL_GET(url)


def test_a_redirect_to_a_private_address_is_refused(monkeypatch):
    names = {"shop.test": "93.184.216.34", "inside.test": "10.0.0.1"}
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: [(0, 0, 0, "", (names[host], 443))])
    sent = []

    def answer(request):
        sent.append(request)
        return fetch.httpx.Response(302, headers={"location": "https://inside.test/"})
    real = fetch.httpx.Client
    monkeypatch.setattr(fetch.httpx, "Client", lambda **k: real(transport=fetch.httpx.MockTransport(answer)))
    with pytest.raises(fetch.FetchError, match="public website"):
        REAL_GET("https://shop.test/")
    assert len(sent) == 1 and sent[0].url.host == "93.184.216.34" and sent[0].headers["host"] == "shop.test"


def test_an_answer_its_own_sentence_does_not_support_is_left_for_the_owner(monkeypatch):
    text = "Cables are not covered under warranty. Orders arrive in 3 to 5 working days across India."
    monkeypatch.setattr(extract, "ask_model", lambda t: '{"rules":[{"key":"returns.excluded","value":"Cables","quote":'
                        '"Cables are not covered under warranty."},{"key":"shipping.time","value":"3 to 5 working days",'
                        '"quote":"Orders arrive in 3 to 5 working days across India."}]}')
    monkeypatch.setattr(extract, "ask_judge", lambda rows: '{"wrong": [0]}')
    assert [r["key"] for r in extract.rules([{"label": "P", "text": text}])] == ["shipping.time"]
    monkeypatch.setattr(extract, "ask_judge", lambda rows: "garbled")
    assert len(extract.rules([{"label": "P", "text": text}])) == 2


def test_the_same_email_worded_differently_is_not_a_conflict(monkeypatch):
    monkeypatch.setattr(extract, "ask_model", lambda t: '{"rules":[{"key":"contact.email","value":"The support email is a@b.test","quote":"%s"}]}' % t.strip())
    found = extract.rules([{"label": "A", "text": "Mail us: a@b.test."}, {"label": "B", "text": "Write to A@b.test today."}])
    assert next(r for r in check.sheet(found) if r["key"] == "contact.email")["state"] == "found"
