"""The owner's path: add, check, confirm, then the bot finds it; edit, restore, delete; other brands see nothing."""
import re
import uuid

import pytest

from controlplane.tenant_context import use_tenant
from rag.managed import TenantRetriever
from resolv.config import SESSION_COOKIE
from resolv.knowledge import extract, store


def ask(tenant, question):
    with use_tenant(tenant):
        docs = TenantRetriever().retrieve(question, final_k=10, metadata_filter={"tenant_id": tenant})
    return "\n".join(d.page_content for d in docs)


@pytest.fixture
def live(add, signed_in, owner):
    review = add(kind="link", link="shop.test")
    assert signed_in.post(review, data={"pick:returns.window": "0", "refunds.time": "5 to 7 working days",
                                        "shipping.time": "3 to 5 working days"}, follow_redirects=False).status_code == 303
    return review


def _id(client, title):
    return re.search(rf"<b>{title}</b>.*?/policy/(pol_\w+)", client.get("/app/knowledge").text, re.S).group(1)


def test_a_new_brand_lands_on_the_add_page_with_its_website_filled_in(signed_in):
    signed_in.post("/app/brand", data={"name": "Shop", "website": "shop.test", "support_email": "care@shop.test"})
    page = signed_in.get("/app/knowledge").text
    assert "Read my policies" in page and 'value="shop.test"' in page


def test_nothing_reaches_the_bot_before_the_owner_confirms(add, signed_in, owner):
    review = add(kind="link", link="shop.test")
    page = signed_in.get(review).text
    assert "Your pages give different answers" in page and "within 7 days of delivery" in page
    assert "24 hours" not in page  # the invented rule
    assert ask(owner["tenant_id"], "return days") == ""
    assert '"done": true' not in page


def test_a_conflict_must_be_settled_first(add, signed_in, owner):
    review = add(kind="link", link="shop.test")
    reply = signed_in.post(review, data={"refunds.time": "9 days"})
    assert reply.status_code == 400 and "Answer the marked question" in reply.text and "9 days" in reply.text
    assert ask(owner["tenant_id"], "return days") == ""


def test_confirmed_rules_are_what_the_bot_finds_and_the_overruled_sentence_is_gone(live, signed_in, owner):
    answer = ask(owner["tenant_id"], "How many days to return an item?")
    assert "7 days from delivery" in answer and "15 days" not in answer
    assert "Kanpur" in ask(owner["tenant_id"], "is the leather waxed")  # the rest of the page still helps
    page = signed_in.get("/app/knowledge?notice=live").text
    assert "Your rules are live" in page and "Coverage: 3 of 7" in page
    assert any(s["key"] == "policies" and s["done"] for s in __import__("resolv.brand.profile", fromlist=["x"]).checklist(owner["tenant_id"]))
    assert signed_in.post(live, data={"returns.window": "99 days"}, follow_redirects=False).headers["location"] == "/app/knowledge"
    assert "99 days" not in ask(owner["tenant_id"], "return days")  # an old review page can't publish twice


def test_edit_restore_delete_and_undo(live, signed_in, owner):
    tenant, policy = owner["tenant_id"], _id(signed_in, "Returns")
    url = f"/app/knowledge/policy/{policy}"
    body = store.policy(tenant, policy)["body"].replace("7 days from delivery", "10 days from delivery")
    assert signed_in.post(url, data={"body": body}, follow_redirects=False).status_code == 303
    answer = ask(tenant, "How many days to return an item?")
    assert "10 days" in answer and "7 days of delivery" not in answer  # the store page's old sentence went too
    assert signed_in.post(url, data={"body": "  "}).status_code == 400
    signed_in.post(f"{url}/restore/1")
    assert "7 days from delivery" in ask(tenant, "days to return an item") and store.policy(tenant, policy)["version"] == 3
    gone = signed_in.post(f"{url}/delete")
    assert "Undo" in gone.text and "7 days from delivery" not in ask(tenant, "days to return an item")
    signed_in.post(f"{url}/restore/3")
    assert "7 days from delivery" in ask(tenant, "days to return an item")


def test_a_second_import_keeps_the_answers_already_given(live, add, signed_in):
    text = signed_in.get(add(kind="paste", text="We accept returns within 15 days. Please write to us for anything else.")).text
    assert "What the bot uses now" in text and "Your pages give different answers" in text


def test_paste_and_pdf_and_their_errors(add, signed_in):
    from tests.api.test_widget_and_knowledge_ui import text_pdf
    assert signed_in.get(add(kind="paste", text="Orders arrive in 3 to 5 working days across India.")).status_code == 200
    review = add(kind="pdf", files={"file": ("ship.pdf", text_pdf("Orders arrive in 3 to 5 working days across India."), "application/pdf")})
    assert 'value="3 to 5 working days"' in signed_in.get(review).text
    post = lambda **k: signed_in.post("/app/knowledge/import", **k)  # noqa: E731
    assert "isn&#39;t a PDF" in post(data={"kind": "pdf"}, files={"file": ("a.pdf", b"hello", "application/pdf")}).text
    assert "no searchable text" in post(data={"kind": "pdf"}, files={"file": ("a.pdf", text_pdf(""), "application/pdf")}).text
    assert post(data={"kind": "paste", "text": "hi"}).status_code == 400
    assert post(data={"kind": "link", "link": "not a site"}).status_code == 400


def test_a_model_that_is_down_is_said_plainly(add, signed_in, monkeypatch):
    monkeypatch.setattr(extract, "ask_model", lambda t: (_ for _ in ()).throw(RuntimeError("secret detail")))
    page = signed_in.get(add(kind="link", link="shop.test")).text
    assert "pick out the rules just now" in page and "secret detail" not in page


def test_page_text_is_shown_as_text_never_as_markup(add, signed_in, monkeypatch):
    evil = "<script>alert(1)</script> return in 7 days"
    monkeypatch.setattr(extract, "_checked", lambda r, t: [{"key": "returns.window", "value": evil, "quote": evil}])
    assert "<script>alert(1)" not in signed_in.get(add(kind="paste", text="x" * 60)).text


def test_another_brand_sees_and_changes_nothing(live, signed_in, client, owner):
    policy = _id(signed_in, "Returns")
    client.cookies.clear()
    made = client.post("/signup", data={"email": f"p2-{uuid.uuid4().hex[:8]}@brand.test", "password": owner["password"],
                                        "brand": "Other"}, follow_redirects=False)
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE, made.cookies.get(SESSION_COOKIE))
    url = f"/app/knowledge/policy/{policy}"
    assert client.get(url).status_code == client.get(live).status_code == client.post(live).status_code == 404
    assert client.post(url, data={"body": "hacked"}).status_code == client.post(f"{url}/delete").status_code == 404
    assert client.post(f"{url}/restore/1").status_code == 404
    assert client.get(live.replace("review", "import")).status_code == 404
    assert "Undo" not in client.get(f"/app/knowledge?undo={policy}").text
    assert "7 days from delivery" in ask(owner["tenant_id"], "days to return an item")


def test_signed_out_visitors_are_sent_to_log_in(client):
    assert client.get("/app/knowledge/add", follow_redirects=False).status_code == 303
